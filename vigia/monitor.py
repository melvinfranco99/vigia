"""Toma muestras periódicas de los procesos: CPU, memoria y uso de tarjeta gráfica."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass, field

import psutil

from vigia.catalog import Description, describe, translate_terms
from vigia.desktop import DesktopIndex
from vigia.devices import GPU, detect_gpus

MY_UID = os.getuid()
MY_PID = os.getpid()
NCPU = psutil.cpu_count(logical=True) or 1


@dataclass
class ProcInfo:
    pid: int
    ppid: int
    name: str
    exe: str
    cmdline: list[str]
    username: str
    uid: int
    status: str
    nice: int
    threads: int
    create_time: float
    cpu_raw: float          # % de un núcleo (puede superar 100)
    cpu: float              # % del total del equipo (0-100)
    mem: int
    mem_pct: float
    kernel_thread: bool
    cgroup: str
    desc: Description
    gpu_pct: dict[str, float] = field(default_factory=dict)   # pci -> %
    gpu_mem: int = 0
    gpu_open: set[str] = field(default_factory=set)           # pci de las gráficas abiertas
    locked: bool = False
    lock_reason: str = ""

    @property
    def is_miner(self) -> bool:
        return self.desc.miner is not None

    @property
    def gpu_total(self) -> float:
        return min(100.0, sum(self.gpu_pct.values()))

    def terms(self):
        return translate_terms(self.cmdline)


@dataclass
class Group:
    key: str
    root: ProcInfo
    procs: list[ProcInfo]

    @property
    def pids(self) -> list[int]:
        return [p.pid for p in self.procs]

    @property
    def cpu(self) -> float:
        return sum(p.cpu for p in self.procs)

    @property
    def cpu_raw(self) -> float:
        return sum(p.cpu_raw for p in self.procs)

    @property
    def mem(self) -> int:
        return sum(p.mem for p in self.procs)

    @property
    def gpu_pct(self) -> dict[str, float]:
        out: dict[str, float] = {}
        for p in self.procs:
            for k, v in p.gpu_pct.items():
                out[k] = min(100.0, out.get(k, 0.0) + v)
        return out

    @property
    def gpu_total(self) -> float:
        return min(100.0, sum(self.gpu_pct.values()))

    @property
    def gpu_open(self) -> set[str]:
        s: set[str] = set()
        for p in self.procs:
            s |= p.gpu_open
        return s

    @property
    def gpu_mem(self) -> int:
        return sum(p.gpu_mem for p in self.procs)

    @property
    def is_miner(self) -> bool:
        return any(p.is_miner for p in self.procs)

    @property
    def desc(self) -> Description:
        for p in self.procs:
            if p.is_miner:
                return p.desc
        return self.root.desc

    @property
    def locked(self) -> bool:
        return self.root.locked

    @property
    def lock_reason(self) -> str:
        return self.root.lock_reason


@dataclass
class Snapshot:
    time: float
    procs: dict[int, ProcInfo]
    groups: list[Group]
    cpu_total: float
    cpu_per_core: list[float]
    mem_used: int
    mem_total: int
    gpu_busy: dict[str, float | None]
    gpus: list[GPU]
    miners: list[ProcInfo]


_INTERP = re.compile(r"^(python[\d.]*|perl[\d.]*|node|ruby[\d.]*|bash|sh|dash|zsh|fish|java|php[\d.]*|lua[\d.]*)$")
_PROTECTED_CGROUP = re.compile(r"^/(system\.slice|init\.scope)")


class Sampler:
    """Recoge datos del sistema. Se ejecuta en un hilo aparte."""

    def __init__(self) -> None:
        self.gpus = detect_gpus()
        self.desktop = DesktopIndex()
        self._desc_cache: dict[tuple[int, float], Description] = {}
        self._drm_prev: dict[tuple[str, str, str], tuple[int, float]] = {}
        self._self_tree: set[int] = set()
        self._nvidia = next((g for g in self.gpus if g.vendor == "NVIDIA"), None)
        self._has_nvsmi = shutil.which("nvidia-smi") is not None
        psutil.cpu_percent(None)
        for p in psutil.process_iter():
            try:
                p.cpu_percent(None)
            except psutil.Error:
                pass

    # ------------------------------------------------------------------ GPU
    def _scan_gpu_fds(self, pid: int, now: float) -> tuple[dict[str, float], set[str], bool]:
        usage: dict[str, float] = {}
        opened: set[str] = set()
        nvidia = False
        fd_dir = f"/proc/{pid}/fd"
        try:
            fds = os.listdir(fd_dir)
        except OSError:
            return usage, opened, nvidia
        seen_clients: set[tuple[str, str]] = set()
        for fd in fds:
            try:
                target = os.readlink(f"{fd_dir}/{fd}")
            except OSError:
                continue
            if target.startswith("/dev/nvidia") and target[11:12].isdigit():
                nvidia = True
                continue
            if not target.startswith("/dev/dri/"):
                continue
            try:
                with open(f"/proc/{pid}/fdinfo/{fd}") as fh:
                    info = fh.read()
            except OSError:
                continue
            pdev = client = ""
            engines: dict[str, int] = {}
            for line in info.splitlines():
                if line.startswith("drm-pdev:"):
                    pdev = line.split(":", 1)[1].strip()
                elif line.startswith("drm-client-id:"):
                    client = line.split(":", 1)[1].strip()
                elif line.startswith("drm-engine-") and not line.startswith("drm-engine-capacity"):
                    k, _, v = line.partition(":")
                    try:
                        engines[k[11:]] = int(v.strip().split()[0])
                    except (ValueError, IndexError):
                        pass
            if not pdev:
                continue
            opened.add(pdev)
            if (pdev, client) in seen_clients or not client:
                continue
            seen_clients.add((pdev, client))
            best = 0.0
            for eng, ns in engines.items():
                key = (pdev, client, eng)
                prev = self._drm_prev.get(key)
                self._drm_prev[key] = (ns, now)
                if prev and now > prev[1]:
                    pct = (ns - prev[0]) / ((now - prev[1]) * 1e9) * 100
                    best = max(best, pct)
            if best > 0:
                usage[pdev] = min(100.0, usage.get(pdev, 0.0) + best)
        return usage, opened, nvidia

    def _nvidia_stats(self) -> tuple[dict[int, float], dict[int, int]]:
        sm: dict[int, float] = {}
        mem: dict[int, int] = {}
        if not (self._nvidia and self._has_nvsmi and self._nvidia.runtime_active()):
            return sm, mem
        try:
            out = subprocess.run(["nvidia-smi", "pmon", "-c", "1", "-s", "um"],
                                 capture_output=True, text=True, timeout=4).stdout
            for line in out.splitlines():
                if line.startswith("#"):
                    continue
                cols = line.split()
                if len(cols) >= 5 and cols[1].isdigit():
                    pid = int(cols[1])
                    try:
                        sm[pid] = float(cols[3])
                    except ValueError:
                        sm[pid] = 0.0
                    if len(cols) > 9 and cols[9].isdigit():
                        mem[pid] = int(cols[9]) * 1024 * 1024
            out = subprocess.run(["nvidia-smi", "--query-compute-apps=pid,used_memory",
                                  "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=3).stdout
            for line in out.splitlines():
                a, _, b = line.partition(",")
                if a.strip().isdigit():
                    pid = int(a.strip())
                    sm.setdefault(pid, 0.0)
                    try:
                        mem[pid] = int(float(b.strip())) * 1024 * 1024
                    except ValueError:
                        pass
        except Exception:
            pass
        return sm, mem

    # ------------------------------------------------------------- procesos
    def _self_ancestors(self) -> set[int]:
        s = {MY_PID}
        try:
            p = psutil.Process(MY_PID)
            for a in p.parents():
                s.add(a.pid)
        except psutil.Error:
            pass
        return s

    def _lock(self, p: ProcInfo, ancestors: set[int]) -> None:
        reason = ""
        if p.kernel_thread:
            reason = "Es una tarea interna del núcleo de Linux; tocarla podría bloquear el equipo."
        elif p.pid == 1:
            reason = "Es el proceso inicial del sistema: si se detuviera, el ordenador se apagaría."
        elif p.pid in ancestors:
            reason = "Es Vigía o el programa desde el que se abrió Vigía."
        elif MY_UID != 0 and p.uid != MY_UID:
            who = "del administrador (root)" if p.uid == 0 else f"del usuario «{p.username}»"
            reason = f"Pertenece a una cuenta {who}. Por seguridad solo puedes cambiar tus propios programas."
        elif p.desc.protected:
            reason = "Es un componente esencial del sistema o del escritorio; cambiarlo podría dejar el equipo inestable."
        elif _PROTECTED_CGROUP.match(p.cgroup):
            reason = "Es un servicio del sistema gestionado por systemd."
        if p.is_miner and p.uid == MY_UID and p.pid not in ancestors:
            reason = ""  # un minero propio siempre se puede gestionar
        p.locked = bool(reason)
        p.lock_reason = reason

    def sample(self) -> Snapshot:
        now = time.monotonic()
        ancestors = self._self_ancestors()
        nv_sm, nv_mem = self._nvidia_stats()
        vm = psutil.virtual_memory()
        procs: dict[int, ProcInfo] = {}
        attrs = ["pid", "ppid", "name", "exe", "cmdline", "username", "uids", "status", "nice",
                 "num_threads", "create_time", "memory_info", "cpu_percent"]
        alive_keys = set()
        for proc in psutil.process_iter(attrs, ad_value=None):
            info = proc.info
            pid = info["pid"]
            if pid == 0:
                continue
            cmdline = info["cmdline"] or []
            ppid = info["ppid"] or 0
            kthread = (ppid == 2 or pid == 2) and not cmdline
            create = info["create_time"] or 0.0
            key = (pid, create)
            alive_keys.add(key)
            name = info["name"] or "?"
            exe = info["exe"] or ""
            desc = self._desc_cache.get(key)
            if desc is None:
                desc = describe(name, exe, cmdline, kernel_thread=kthread, desktop_lookup=self.desktop.lookup)
                self._desc_cache[key] = desc
            uids = info["uids"]
            uid = uids.real if uids else -1
            cg = ""
            try:
                with open(f"/proc/{pid}/cgroup") as fh:
                    cg = fh.read().strip().rsplit(":", 1)[-1]
            except OSError:
                pass
            raw = info["cpu_percent"] or 0.0
            mi = info["memory_info"]
            p = ProcInfo(pid, ppid, name, exe, cmdline, info["username"] or str(uid), uid,
                         info["status"] or "", info["nice"] if info["nice"] is not None else 0,
                         info["num_threads"] or 0, create, raw, raw / NCPU,
                         mi.rss if mi else 0, (mi.rss / vm.total * 100) if mi else 0.0,
                         kthread, cg, desc)
            if not kthread:
                usage, opened, nv = self._scan_gpu_fds(pid, now)
                p.gpu_pct.update(usage)
                p.gpu_open |= opened
                if (nv or pid in nv_sm) and self._nvidia:
                    p.gpu_open.add(self._nvidia.pci)
                    if pid in nv_sm:
                        p.gpu_pct[self._nvidia.pci] = nv_sm[pid]
                    p.gpu_mem = nv_mem.get(pid, 0)
            self._lock(p, ancestors)
            procs[pid] = p
        # limpiar cachés
        self._desc_cache = {k: v for k, v in self._desc_cache.items() if k in alive_keys}
        if len(self._drm_prev) > 5000:
            self._drm_prev.clear()
        groups = self._group(procs)
        cpu_total = psutil.cpu_percent(None)
        per_core = psutil.cpu_percent(None, percpu=True)
        gpu_busy = {g.pci: g.busy_percent() for g in self.gpus}
        # Si la gráfica no informa de su uso total, se estima con la suma por proceso.
        for g in self.gpus:
            if gpu_busy[g.pci] is None:
                total = sum(p.gpu_pct.get(g.pci, 0.0) for p in procs.values())
                gpu_busy[g.pci] = min(100.0, total) if (g.vendor != "NVIDIA" or g.runtime_active()) else 0.0
        miners = [p for p in procs.values() if p.is_miner]
        return Snapshot(time.time(), procs, groups, cpu_total, per_core, vm.total - vm.available,
                        vm.total, gpu_busy, self.gpus, miners)

    @staticmethod
    def _group(procs: dict[int, ProcInfo]) -> list[Group]:
        def same_app(child: ProcInfo, parent: ProcInfo) -> bool:
            if parent.kernel_thread or parent.pid <= 1:
                return False
            if child.is_miner != parent.is_miner:
                return False
            if child.exe and child.exe == parent.exe:
                # Un intérprete (python, node, bash…) puede ejecutar programas distintos.
                if _INTERP.match(os.path.basename(child.exe)):
                    return child.desc.friendly == parent.desc.friendly and child.cmdline[1:2] == parent.cmdline[1:2]
                return True
            return (child.desc.friendly == parent.desc.friendly and child.desc.category == parent.desc.category
                    and child.desc.source not in ("desconocido",))

        root_of: dict[int, int] = {}

        def find_root(pid: int) -> int:
            if pid in root_of:
                return root_of[pid]
            chain = []
            cur = procs[pid]
            while True:
                chain.append(cur.pid)
                parent = procs.get(cur.ppid)
                if parent is None or parent.pid in chain or not same_app(cur, parent):
                    break
                if parent.pid in root_of:
                    r = root_of[parent.pid]
                    for c in chain:
                        root_of[c] = r
                    return r
                cur = parent
            for c in chain:
                root_of[c] = cur.pid
            return cur.pid

        buckets: dict[str, list[ProcInfo]] = {}
        for pid, p in procs.items():
            if p.kernel_thread:
                key = "kernel"
            else:
                key = f"app:{find_root(pid)}"
            buckets.setdefault(key, []).append(p)
        groups: list[Group] = []
        for key, members in buckets.items():
            if key == "kernel":
                root = min(members, key=lambda q: q.pid)
            else:
                root = procs[int(key.split(":")[1])]
            members.sort(key=lambda q: q.pid)
            groups.append(Group(key, root, members))
        return groups
