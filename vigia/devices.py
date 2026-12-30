"""Detección de tarjetas gráficas y medición de su uso sin despertarlas innecesariamente."""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

VENDORS = {"0x8086": "Intel", "0x10de": "NVIDIA", "0x1002": "AMD"}


@dataclass
class GPU:
    pci: str            # 0000:01:00.0
    vendor: str         # Intel / NVIDIA / AMD / Otro
    name: str
    integrated: bool
    driver: str

    @property
    def key(self) -> str:
        return "igpu" if self.integrated else "dgpu"

    @property
    def label(self) -> str:
        kind = "integrada" if self.integrated else "dedicada"
        return f"Gráfica {kind} ({self.vendor})"

    def runtime_active(self) -> bool:
        """True si la tarjeta está encendida (no en reposo profundo)."""
        p = Path(f"/sys/bus/pci/devices/{self.pci}/power/runtime_status")
        try:
            return p.read_text().strip() == "active"
        except OSError:
            return True

    def busy_percent(self) -> float | None:
        """Uso global de la tarjeta (si el controlador lo expone sin despertarla)."""
        p = Path(f"/sys/bus/pci/devices/{self.pci}/gpu_busy_percent")  # AMD
        if p.exists():
            try:
                return float(p.read_text().strip())
            except (OSError, ValueError):
                return None
        if self.vendor == "NVIDIA" and self.runtime_active() and shutil.which("nvidia-smi"):
            try:
                out = subprocess.run(
                    ["nvidia-smi", f"--id={self.pci.removeprefix('0000:')}", "--query-gpu=utilization.gpu",
                     "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=3)
                return float(out.stdout.strip().splitlines()[0])
            except Exception:
                return None
        return None


def _lspci_name(pci: str) -> str:
    if not shutil.which("lspci"):
        return ""
    try:
        out = subprocess.run(["lspci", "-mm", "-s", pci], capture_output=True, text=True, timeout=3).stdout
        # Formato: 01:00.0 "3D controller" "NVIDIA Corporation" "GA107M [GeForce RTX 3050 Mobile]" ...
        parts = [p for p in out.split('"') if p.strip()]
        if len(parts) >= 4:
            name = parts[3]
            if "[" in name and "]" in name:
                name = name[name.index("[") + 1: name.rindex("]")]
            return name
    except Exception:
        pass
    return ""


def detect_gpus() -> list[GPU]:
    gpus: list[GPU] = []
    base = Path("/sys/bus/pci/devices")
    if not base.is_dir():
        return gpus
    for dev in sorted(base.iterdir()):
        try:
            cls = (dev / "class").read_text().strip()
        except OSError:
            continue
        if not cls.startswith("0x03"):
            continue
        vendor_id = (dev / "vendor").read_text().strip()
        vendor = VENDORS.get(vendor_id, "Otro")
        try:
            boot_vga = (dev / "boot_vga").read_text().strip() == "1"
        except OSError:
            boot_vga = False
        driver = os.path.basename(os.readlink(dev / "driver")) if (dev / "driver").exists() else ""
        integrated = vendor == "Intel" or (vendor == "AMD" and boot_vga and _is_apu(dev))
        name = _lspci_name(dev.name) or f"{vendor} {dev.name}"
        gpus.append(GPU(dev.name, vendor, name, integrated, driver))
    # Si solo hay una gráfica, se considera la principal; si no hay integrada, la primera hace de integrada.
    if gpus and not any(g.integrated for g in gpus) and len(gpus) > 1:
        gpus[0].integrated = True
    return gpus


def _is_apu(dev: Path) -> bool:
    # Las APU de AMD suelen tener poca VRAM dedicada (<= 2 GiB).
    try:
        vram = int((dev / "mem_info_vram_total").read_text())
        return vram <= 2 * 1024 ** 3
    except (OSError, ValueError):
        return True


def lavapipe_icd() -> str:
    for d in ("/usr/share/vulkan/icd.d", "/etc/vulkan/icd.d"):
        p = Path(d) / "lvp_icd.x86_64.json"
        if p.exists():
            return str(p)
    return ""
