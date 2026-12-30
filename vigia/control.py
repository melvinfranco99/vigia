"""Acciones sobre procesos: límite de CPU, prioridad, pausa y cambio CPU ↔ GPU.

* El límite de CPU se aplica con un regulador por ciclos de trabajo (SIGSTOP/SIGCONT),
  el mismo principio que usa la herramienta ``cpulimit``. Funciona sin permisos de
  administrador para los procesos del propio usuario.
* La prioridad usa el valor «nice» del planificador de Linux.
* Un proceso en marcha no puede trasladarse en caliente del procesador a la tarjeta
  gráfica: Vigía lo reinicia con la configuración adecuada (variables de PRIME
  render offload, DRI_PRIME, renderizado por software, CUDA_VISIBLE_DEVICES o los
  parámetros propios de cada minero).
"""

from __future__ import annotations

import atexit
import os
import shutil
import signal
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

import psutil

from vigia.devices import GPU, lavapipe_icd
from vigia.monitor import NCPU, Group

STATE_DIR = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / "vigia"

PRIORITIES = [
    ("Muy baja", 19), ("Baja", 10), ("Normal", 0), ("Alta", -5), ("Muy alta", -10),
]


def priority_label(nice: int) -> str:
    best = min(PRIORITIES, key=lambda p: abs(p[1] - nice))
    return best[0]


# --------------------------------------------------------------------------- #
# Regulador de CPU
# --------------------------------------------------------------------------- #

@dataclass
class Limit:
    key: str
    label: str
    pids: set[int]
    percent: float             # % del total del equipo (1-100)
    rate: float = 1.0          # fracción del ciclo en que se deja trabajar
    last_cpu: float = 0.0
    measured: float = 0.0      # uso medido (% del equipo)
    procs: dict[int, psutil.Process] = field(default_factory=dict)


class Throttler(threading.Thread):
    PERIOD = 0.1

    def __init__(self) -> None:
        super().__init__(daemon=True, name="vigia-throttler")
        self._limits: dict[str, Limit] = {}
        self._paused: set[int] = set()
        self._lock = threading.Lock()
        self._stop = threading.Event()
        atexit.register(self.release_all)

    # API pública ---------------------------------------------------------
    def set_limit(self, key: str, label: str, pids: list[int], percent: float) -> None:
        with self._lock:
            if percent >= 100:
                old = self._limits.pop(key, None)
                if old:
                    self._cont(old.pids)
                return
            lim = self._limits.get(key)
            if lim is None:
                lim = Limit(key, label, set(pids), percent)
                lim.last_cpu = self._cpu_time(lim)
                self._limits[key] = lim
            else:
                lim.percent = percent
                lim.label = label
                self._update_pids(lim, pids)

    def update_pids(self, key: str, pids: list[int]) -> None:
        with self._lock:
            lim = self._limits.get(key)
            if lim:
                self._update_pids(lim, pids)

    def remove(self, key: str) -> None:
        self.set_limit(key, "", [], 100)

    def limits(self) -> dict[str, Limit]:
        with self._lock:
            return dict(self._limits)

    def limit_of(self, key: str) -> float | None:
        lim = self._limits.get(key)
        return lim.percent if lim else None

    def pause(self, pids: list[int]) -> list[str]:
        errors = []
        with self._lock:
            for pid in pids:
                try:
                    os.kill(pid, signal.SIGSTOP)
                    self._paused.add(pid)
                except ProcessLookupError:
                    pass
                except PermissionError:
                    errors.append(str(pid))
        return errors

    def resume(self, pids: list[int]) -> None:
        with self._lock:
            for pid in pids:
                self._paused.discard(pid)
            self._cont(pids)

    def is_paused(self, pid: int) -> bool:
        return pid in self._paused

    def release_all(self) -> None:
        with self._lock:
            for lim in self._limits.values():
                self._cont(lim.pids)
            self._limits.clear()
            self._cont(self._paused)
            self._paused.clear()

    def stop(self) -> None:
        self._stop.set()
        self.release_all()

    # Funcionamiento interno ---------------------------------------------
    def _update_pids(self, lim: Limit, pids: list[int]) -> None:
        new = set(pids)
        removed = lim.pids - new
        self._cont(removed)
        lim.pids = new
        for pid in removed:
            lim.procs.pop(pid, None)

    def _cont(self, pids) -> None:
        for pid in list(pids):
            if pid in self._paused:
                continue
            try:
                os.kill(pid, signal.SIGCONT)
            except OSError:
                pass

    def _stop_pids(self, pids) -> None:
        for pid in list(pids):
            try:
                os.kill(pid, signal.SIGSTOP)
            except ProcessLookupError:
                pass
            except PermissionError:
                pass

    def _cpu_time(self, lim: Limit) -> float:
        total = 0.0
        for pid in list(lim.pids):
            p = lim.procs.get(pid)
            if p is None:
                try:
                    p = psutil.Process(pid)
                    lim.procs[pid] = p
                except psutil.Error:
                    lim.pids.discard(pid)
                    continue
            try:
                t = p.cpu_times()
                total += t.user + t.system
            except psutil.Error:
                lim.pids.discard(pid)
                lim.procs.pop(pid, None)
        return total

    def run(self) -> None:
        last = time.monotonic()
        while not self._stop.is_set():
            with self._lock:
                limits = list(self._limits.values())
            if not limits:
                time.sleep(0.25)
                last = time.monotonic()
                continue
            start = time.monotonic()
            with self._lock:
                for lim in limits:
                    self._cont(lim.pids)
            schedule = sorted(((lim.rate * self.PERIOD, lim) for lim in limits if lim.rate < 0.999),
                              key=lambda x: x[0])
            for offset, lim in schedule:
                delay = start + offset - time.monotonic()
                if delay > 0:
                    time.sleep(delay)
                with self._lock:
                    if lim.key in self._limits:
                        self._stop_pids(lim.pids)
            rest = start + self.PERIOD - time.monotonic()
            if rest > 0:
                time.sleep(rest)
            now = time.monotonic()
            dt = max(1e-3, now - last)
            last = now
            with self._lock:
                for lim in limits:
                    cpu = self._cpu_time(lim)
                    used = max(0.0, cpu - lim.last_cpu) / (dt * NCPU)  # fracción del equipo
                    lim.last_cpu = cpu
                    lim.measured = 0.8 * lim.measured + 0.2 * used * 100
                    target = lim.percent / 100
                    if used > 1e-4:
                        wanted = lim.rate * target / used
                    else:
                        wanted = lim.rate * 1.5 + 0.02
                    lim.rate = max(0.02, min(1.0, 0.6 * lim.rate + 0.4 * wanted))
        self.release_all()


# --------------------------------------------------------------------------- #
# Prioridad
# --------------------------------------------------------------------------- #

def set_priority(pids: list[int], nice: int) -> tuple[bool, str]:
    """Cambia la prioridad. Subirla (nice < actual) requiere permisos de administrador."""
    need_root = []
    for pid in pids:
        try:
            psutil.Process(pid).nice(nice)
        except psutil.AccessDenied:
            need_root.append(pid)
        except psutil.NoSuchProcess:
            pass
    if not need_root:
        return True, ""
    if not shutil.which("pkexec"):
        return False, "Hace falta permiso de administrador y no se encontró «pkexec» (polkit)."
    cmd = ["pkexec", "renice", "-n", str(nice), "-p", *map(str, need_root)]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        return False, "No se concedió el permiso de administrador o la operación falló."
    return True, "Prioridad aplicada con permisos de administrador."


# --------------------------------------------------------------------------- #
# Finalizar
# --------------------------------------------------------------------------- #

def terminate(pids: list[int], timeout: float = 5.0) -> list[int]:
    procs = []
    for pid in pids:
        try:
            p = psutil.Process(pid)
            os.kill(pid, signal.SIGCONT)
            p.terminate()
            procs.append(p)
        except (psutil.Error, OSError):
            pass
    _, alive = psutil.wait_procs(procs, timeout=timeout)
    for p in alive:
        try:
            p.kill()
        except psutil.Error:
            pass
    _, alive = psutil.wait_procs(alive, timeout=2)
    return [p.pid for p in alive]


def terminate_as_root(pids: list[int]) -> bool:
    if not shutil.which("pkexec"):
        return False
    res = subprocess.run(["pkexec", "kill", "-TERM", *map(str, pids)], capture_output=True)
    return res.returncode == 0


# --------------------------------------------------------------------------- #
# Cambio de dispositivo (CPU ↔ GPU)
# --------------------------------------------------------------------------- #

TARGETS = {"cpu": "Procesador (CPU)", "igpu": "Gráfica integrada", "dgpu": "Gráfica dedicada"}

_GPU_ENV = ["__NV_PRIME_RENDER_OFFLOAD", "__NV_PRIME_RENDER_OFFLOAD_PROVIDER", "__GLX_VENDOR_LIBRARY_NAME",
            "__VK_LAYER_NV_optimus", "DRI_PRIME", "LIBGL_ALWAYS_SOFTWARE", "GALLIUM_DRIVER",
            "VK_ICD_FILENAMES", "VK_DRIVER_FILES", "CUDA_VISIBLE_DEVICES", "HIP_VISIBLE_DEVICES",
            "ROCR_VISIBLE_DEVICES", "GPU_DEVICE_ORDINAL", "MESA_VK_DEVICE_SELECT"]

_MINER_GPU_FLAGS = {"--cuda", "--opencl", "--no-cpu", "--no-cuda", "--no-opencl", "--disable-cpu", "--disable-gpu",
                    "-G", "-U", "--cuda-only", "--opencl-only"}


def find_gpu(gpus: list[GPU], target: str) -> GPU | None:
    if target == "igpu":
        return next((g for g in gpus if g.integrated), None)
    if target == "dgpu":
        return next((g for g in gpus if not g.integrated), None)
    return None


def device_options(group: Group, gpus: list[GPU]) -> dict[str, tuple[bool, str]]:
    """Para cada destino, indica si se puede elegir y por qué no."""
    root = group.root
    desc = group.desc
    out: dict[str, tuple[bool, str]] = {}
    base_reason = ""
    if group.locked:
        base_reason = group.lock_reason
    elif group.key == "kernel":
        base_reason = "Las tareas del núcleo no se pueden mover."
    elif not root.cmdline:
        base_reason = "No se puede leer cómo se inició este programa."
    elif not desc.gpu_capable:
        base_reason = "Este programa solo sabe funcionar con el procesador (no usa la tarjeta gráfica)."
    miner = desc.miner
    for t in TARGETS:
        if base_reason:
            out[t] = (False, base_reason)
            continue
        if t != "cpu" and find_gpu(gpus, t) is None:
            out[t] = (False, f"Este equipo no tiene {TARGETS[t].lower()}.")
            continue
        if miner:
            if t == "cpu" and not miner.cpu:
                out[t] = (False, "Este minero solo funciona con tarjeta gráfica.")
                continue
            if t != "cpu" and not (miner.cuda or miner.opencl):
                out[t] = (False, "Este minero solo funciona con el procesador.")
                continue
            g = find_gpu(gpus, t)
            if t != "cpu" and g and g.vendor == "NVIDIA" and not (miner.cuda or miner.opencl):
                out[t] = (False, "Este minero no es compatible con tarjetas NVIDIA.")
                continue
            if t != "cpu" and g and g.vendor != "NVIDIA" and not miner.opencl:
                out[t] = (False, f"Este minero no es compatible con tarjetas {g.vendor}.")
                continue
        out[t] = (True, "")
    return out


def current_target(group: Group, gpus: list[GPU]) -> str:
    """Dónde se está ejecutando (principalmente) el grupo."""
    pct = group.gpu_pct
    dg = find_gpu(gpus, "dgpu")
    ig = find_gpu(gpus, "igpu")
    if dg and (dg.pci in group.gpu_open or pct.get(dg.pci, 0) > 0):
        return "dgpu"
    if ig and pct.get(ig.pci, 0) >= 0.5:
        return "igpu"
    root_env = _environ(group.root.pid)
    if miner_args_target(group.root.cmdline) in ("dgpu", "igpu"):
        return "dgpu" if dg else "igpu"
    if root_env.get("__NV_PRIME_RENDER_OFFLOAD") == "1" and dg:
        return "dgpu"
    return "cpu"


def miner_args_target(cmdline: list[str]) -> str:
    args = set(cmdline[1:])
    if args & {"--cuda", "--opencl", "-G", "-U", "--disable-cpu"} or "--no-cpu" in args:
        return "dgpu"
    return "cpu"


_ENV_CACHE: dict[int, dict[str, str]] = {}


def _environ(pid: int) -> dict[str, str]:
    if pid in _ENV_CACHE:
        return _ENV_CACHE[pid]
    try:
        env = psutil.Process(pid).environ()
    except psutil.Error:
        env = {}
    if len(_ENV_CACHE) > 2000:
        _ENV_CACHE.clear()
    _ENV_CACHE[pid] = env
    return env


def build_launch(cmdline: list[str], env: dict[str, str], target: str, gpus: list[GPU],
                 kind: str = "", miner_family: str = "", miner=None) -> tuple[list[str], dict[str, str], list[str]]:
    """Devuelve (orden, entorno, explicación) para lanzar en el destino indicado."""
    cmd = list(cmdline)
    env = {k: v for k, v in env.items() if k not in _GPU_ENV}
    notes: list[str] = []
    gpu = find_gpu(gpus, target)

    if target == "cpu":
        env.update({"LIBGL_ALWAYS_SOFTWARE": "1", "GALLIUM_DRIVER": "llvmpipe", "__GLX_VENDOR_LIBRARY_NAME": "mesa",
                    "CUDA_VISIBLE_DEVICES": "-1", "HIP_VISIBLE_DEVICES": "-1", "ROCR_VISIBLE_DEVICES": "-1",
                    "__VK_LAYER_NV_optimus": "non_NVIDIA_only"})
        notes.append("Dibujo por software (llvmpipe) y tarjetas de cálculo ocultas (CUDA/ROCm).")
        icd = lavapipe_icd()
        if icd:
            env["VK_ICD_FILENAMES"] = icd
            notes.append("Vulkan por software (lavapipe).")
        if kind == "chromium" and "--disable-gpu" not in cmd:
            cmd.insert(1, "--disable-gpu")
            notes.append("Parámetro «--disable-gpu» añadido (aplicaciones Chromium/Electron).")
    elif gpu is not None:
        if gpu.vendor == "NVIDIA" and not gpu.integrated:
            env.update({"__NV_PRIME_RENDER_OFFLOAD": "1", "__GLX_VENDOR_LIBRARY_NAME": "nvidia",
                        "__VK_LAYER_NV_optimus": "NVIDIA_only"})
            notes.append("PRIME render offload de NVIDIA activado.")
        else:
            env["DRI_PRIME"] = "pci-" + gpu.pci.replace(":", "_").replace(".", "_")
            env["__GLX_VENDOR_LIBRARY_NAME"] = "mesa"
            env["__VK_LAYER_NV_optimus"] = "non_NVIDIA_only"
            env["MESA_VK_DEVICE_SELECT"] = _vk_select(gpu)
            if not env["MESA_VK_DEVICE_SELECT"]:
                env.pop("MESA_VK_DEVICE_SELECT")
            if not any(not g.integrated and g.vendor == "NVIDIA" for g in gpus) or gpu.integrated:
                env["CUDA_VISIBLE_DEVICES"] = "-1"
            notes.append(f"DRI_PRIME apunta a {gpu.name}.")
        cmd = [a for a in cmd if a != "--disable-gpu"]

    if miner is not None:
        cmd, mnotes = _miner_args(cmd, target, gpu, miner_family)
        notes += mnotes
    return cmd, env, notes


def _vk_select(gpu: GPU) -> str:
    try:
        vendor = Path(f"/sys/bus/pci/devices/{gpu.pci}/vendor").read_text().strip()
        device = Path(f"/sys/bus/pci/devices/{gpu.pci}/device").read_text().strip()
        return f"{vendor[2:]}:{device[2:]}"
    except OSError:
        return ""


def _strip(cmd: list[str], flags: set[str]) -> list[str]:
    out = []
    for a in cmd:
        if a in flags or a.split("=", 1)[0] in ("--cuda-loader", "--opencl-platform", "--cuda-devices", "--opencl-devices"):
            continue
        out.append(a)
    return out


def _miner_args(cmd: list[str], target: str, gpu: GPU | None, family: str) -> tuple[list[str], list[str]]:
    notes = []
    head, args = cmd[:1], _strip(cmd[1:], _MINER_GPU_FLAGS)
    if family in ("xmrig", "xmrstak"):
        if target == "cpu":
            notes.append("Minero configurado para usar solo el procesador.")
        else:
            backend = "--cuda" if gpu and gpu.vendor == "NVIDIA" else "--opencl"
            args += ["--no-cpu", backend]
            notes.append(f"Minero configurado para usar solo la tarjeta gráfica ({backend}).")
    elif family == "srb":
        args += ["--disable-gpu"] if target == "cpu" else ["--disable-cpu"]
        notes.append("Parámetros de SRBMiner ajustados.")
    elif family == "ethminer":
        args += ["-U"] if gpu and gpu.vendor == "NVIDIA" else ["-G"]
        notes.append("Parámetros de Ethminer ajustados.")
    return head + args, notes


@dataclass
class LaunchResult:
    ok: bool
    pid: int = 0
    message: str = ""
    log: str = ""


def relaunch(group: Group, target: str, gpus: list[GPU]) -> LaunchResult:
    root = group.root
    try:
        proc = psutil.Process(root.pid)
        cmdline = proc.cmdline()
        cwd = proc.cwd()
        env = proc.environ()
    except psutil.Error as exc:
        return LaunchResult(False, message=f"No se pudo leer el proceso: {exc}")
    if not cmdline:
        return LaunchResult(False, message="El proceso no tiene línea de órdenes.")
    desc = group.desc
    miner_root = next((p for p in group.procs if p.is_miner), None)
    if miner_root is not None and miner_root.pid != root.pid:
        root = miner_root
        try:
            proc = psutil.Process(root.pid)
            cmdline, cwd, env = proc.cmdline(), proc.cwd(), proc.environ()
        except psutil.Error as exc:
            return LaunchResult(False, message=f"No se pudo leer el proceso: {exc}")
    cmd, new_env, notes = build_launch(cmdline, env, target, gpus, kind=desc.kind,
                                       miner_family=desc.miner.family if desc.miner else "", miner=desc.miner)
    exe = shutil.which(cmd[0], path=env.get("PATH")) if not os.path.isabs(cmd[0]) else cmd[0]
    if not exe or not os.path.exists(exe):
        try:
            exe = proc.exe()
        except psutil.Error:
            exe = ""
        if not exe:
            return LaunchResult(False, message="No se encuentra el ejecutable del programa.")
        cmd[0] = exe
    pids = [p.pid for p in group.procs] if root is group.root else [root.pid]
    alive = terminate(pids)
    if alive:
        return LaunchResult(False, message="El programa no se cerró a tiempo; no se ha reiniciado.")
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    log = STATE_DIR / f"{os.path.basename(cmd[0])}-{int(time.time())}.log"
    try:
        with open(log, "ab") as fh:
            fh.write(("# Vigía: " + " ".join(cmd) + "\n# " + " | ".join(notes) + "\n").encode())
            fh.flush()
            new = subprocess.Popen(cmd, cwd=cwd if os.path.isdir(cwd) else str(Path.home()), env=new_env,
                                   stdin=subprocess.DEVNULL, stdout=fh, stderr=subprocess.STDOUT,
                                   start_new_session=True)
    except OSError as exc:
        return LaunchResult(False, message=f"No se pudo iniciar de nuevo: {exc}", log=str(log))
    return LaunchResult(True, new.pid, " ".join(notes), str(log))


def launch_new(cmdline: list[str], target: str, gpus: list[GPU], kind: str = "",
               extra_env: dict[str, str] | None = None) -> LaunchResult:
    base = dict(os.environ)
    base.update(extra_env or {})
    cmd, env, notes = build_launch(cmdline, base, target, gpus, kind=kind)
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    log = STATE_DIR / f"{os.path.basename(cmd[0])}-{int(time.time())}.log"
    try:
        with open(log, "ab") as fh:
            new = subprocess.Popen(cmd, env=env, cwd=str(Path.home()), stdin=subprocess.DEVNULL,
                                   stdout=fh, stderr=subprocess.STDOUT, start_new_session=True)
    except OSError as exc:
        return LaunchResult(False, message=str(exc))
    return LaunchResult(True, new.pid, " ".join(notes), str(log))
