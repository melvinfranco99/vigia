"""Pruebas de la lógica principal (sin interfaz gráfica). Ejecutar: python -m unittest -v"""

import unittest

from vigia.catalog import describe, detect_miner, translate_terms
from vigia.control import build_launch
from vigia.devices import GPU
from vigia.share import rebalance

GPUS = [GPU("0000:00:02.0", "Intel", "UHD Graphics", True, "i915"),
        GPU("0000:01:00.0", "NVIDIA", "GeForce RTX 3050", False, "nvidia")]

XMRIG = ["/opt/xmrig", "-o", "stratum+tcp://pool.supportxmr.com:3333", "-u", "WALLET", "-t", "4",
         "--donate-level", "1", "-a", "rx/0"]


class Catalog(unittest.TestCase):
    def test_known_miner_by_name(self):
        miner, reasons = detect_miner("xmrig", "/opt/xmrig", XMRIG)
        self.assertIsNotNone(miner)
        self.assertEqual(miner.family, "xmrig")
        self.assertGreaterEqual(len(reasons), 2)

    def test_unknown_miner_by_cmdline(self):
        miner, _ = detect_miner("worker", "/tmp/worker", ["/tmp/worker", "-o", "stratum+ssl://x.nicehash.com:1"])
        self.assertIsNotNone(miner)

    def test_shell_mentioning_stratum_is_not_miner(self):
        miner, _ = detect_miner("zsh", "/usr/bin/zsh", ["zsh", "-c", "echo stratum+tcp://foo"])
        self.assertIsNone(miner)

    def test_script_miner_through_interpreter(self):
        miner, _ = detect_miner("python3", "/usr/bin/python3.14", ["python3", "./xmrig", "--donate-level", "1"])
        self.assertIsNotNone(miner)
        self.assertEqual(miner.friendly, "Minero XMRig")

    def test_translations(self):
        terms = dict(translate_terms(XMRIG))
        self.assertIn("Cartera", terms["-u WALLET"])
        self.assertIn("RandomX", terms["-a rx/0"])
        self.assertIn("4", terms["-t 4"])

    def test_kernel_thread_protected(self):
        d = describe("kworker/0:1-events", "", [], kernel_thread=True)
        self.assertTrue(d.protected)
        self.assertEqual(d.category, "nucleo")

    def test_systemd_protected(self):
        self.assertTrue(describe("systemd", "/usr/lib/systemd/systemd", ["/sbin/init"], kernel_thread=False).protected)

    def test_firefox_gpu_capable(self):
        d = describe("firefox", "/usr/lib/firefox/firefox", ["/usr/lib/firefox/firefox"], kernel_thread=False)
        self.assertTrue(d.gpu_capable)
        self.assertFalse(d.protected)


class Launch(unittest.TestCase):
    def test_miner_to_nvidia(self):
        from vigia.catalog import MINERS
        cmd, env, _ = build_launch(XMRIG, {"PATH": "/usr/bin"}, "dgpu", GPUS, miner=MINERS["xmrig"],
                                   miner_family="xmrig")
        self.assertIn("--cuda", cmd)
        self.assertIn("--no-cpu", cmd)
        self.assertEqual(env["__NV_PRIME_RENDER_OFFLOAD"], "1")

    def test_miner_back_to_cpu(self):
        from vigia.catalog import MINERS
        cmd, env, _ = build_launch(XMRIG + ["--no-cpu", "--cuda"], {"__NV_PRIME_RENDER_OFFLOAD": "1"}, "cpu",
                                   GPUS, miner=MINERS["xmrig"], miner_family="xmrig")
        self.assertNotIn("--cuda", cmd)
        self.assertNotIn("--no-cpu", cmd)
        self.assertNotIn("__NV_PRIME_RENDER_OFFLOAD", env)
        self.assertEqual(env["CUDA_VISIBLE_DEVICES"], "-1")

    def test_chromium_cpu_flag(self):
        cmd, env, _ = build_launch(["/usr/bin/brave"], {}, "cpu", GPUS, kind="chromium")
        self.assertIn("--disable-gpu", cmd)
        self.assertEqual(env["LIBGL_ALWAYS_SOFTWARE"], "1")

    def test_integrated(self):
        cmd, env, _ = build_launch(["/usr/bin/blender"], {}, "igpu", GPUS)
        self.assertEqual(env["DRI_PRIME"], "pci-0000_00_02_0")


class Shares(unittest.TestCase):
    def test_two_way(self):
        self.assertEqual(rebalance({"a": 50, "b": 50}, "a", 70), {"a": 70, "b": 30})

    def test_sum_is_100(self):
        for v in range(1, 100):
            out = rebalance({"a": 40, "b": 35, "c": 25}, "b", v)
            self.assertEqual(sum(out.values()), 100)
            self.assertTrue(all(x >= 1 for x in out.values()))

    def test_proportional(self):
        out = rebalance({"a": 20, "b": 60, "c": 20}, "b", 40)
        self.assertEqual(out["a"], out["c"])


if __name__ == "__main__":
    unittest.main()
