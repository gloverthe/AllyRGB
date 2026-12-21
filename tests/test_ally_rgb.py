"""Unit tests for ally_rgb hardware packet generation, settings sanitization, and Plugin RPC."""

import asyncio
import json
import os
import struct
import sys
import tempfile
import types
import unittest
from unittest import mock

PLUGIN_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PLUGIN_DIR)

import ally_rgb  # noqa: E402


class TestAllyRGB(unittest.TestCase):
    def test_sanitize_settings_defaults_and_clamps(self):
        cfg = ally_rgb.sanitize_settings({
            "enabled": True,
            "mode": "invalid_mode",
            "brightness": 150,
            "color1": [-5, 300, "64"],
            "color2": [10, 20],  # wrong length -> fallback
            "speed": "warp",
            "direction": 1,
            "sleep_animation": True,
        })
        self.assertEqual(cfg["mode"], "solid")
        self.assertEqual(cfg["brightness"], 100)
        self.assertEqual(cfg["color1"], [0, 255, 64])
        self.assertEqual(cfg["color2"], ally_rgb.DEFAULT_SETTINGS["color2"])
        self.assertEqual(cfg["speed"], "medium")
        self.assertEqual(cfg["direction"], 1)
        self.assertTrue(cfg["sleep_animation"])

    def test_lamp_multi_update_packet_format(self):
        pkt = ally_rgb._build_lamp_multi_update(
            [(0, 255, 64), (0, 255, 64), (255, 0, 128), (255, 0, 128)],
            intensity=200,
        )
        self.assertEqual(len(pkt), 51)
        unpacked = struct.unpack("<BBB8H32B", pkt)
        self.assertEqual(unpacked[0], 0x04)  # Report ID 4
        self.assertEqual(unpacked[1], 4)     # LampCount
        self.assertEqual(unpacked[2], 0x01)  # LampUpdateComplete
        self.assertEqual(unpacked[3:7], (0, 1, 2, 3))
        # Lamp 0 RGBI
        self.assertEqual(unpacked[11:15], (0, 255, 64, 200))
        # Lamp 2 RGBI
        self.assertEqual(unpacked[19:23], (255, 0, 128, 200))
        # Unused lamp 4 RGBI
        self.assertEqual(unpacked[27:31], (0, 0, 0, 0))

    def test_discover_devices_on_host_or_mock(self):
        nodes = ally_rgb.discover_devices()
        # On this ROG Xbox Ally X host, both interfaces should be found cleanly!
        if os.path.exists("/sys/class/leds/ally:rgb:joystick_rings"):
            self.assertIsNotNone(nodes.lamparray)
            self.assertIsNotNone(nodes.asus_hid)
            self.assertEqual(nodes.hid_id, "00000B05:00001B4C")

    def test_apply_solid_and_aura_packets_mocked(self):
        sent = []

        def fake_ioctl(fd, req, buf):
            sent.append((fd.name, req, bytes(buf)))
            return 0

        class FakeFile:
            def __init__(self, name):
                self.name = name

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        fake_nodes = ally_rgb.DeviceNodes(
            lamparray="/dev/hidraw0",
            asus_hid="/dev/hidraw5",
            hid_id="00000B05:00001B4C",
            lamp_count=4,
        )

        ctrl = ally_rgb.AllyRGBController()
        with (
            mock.patch.object(ally_rgb, "discover_devices", return_value=fake_nodes),
            mock.patch.object(ally_rgb, "_set_sleep_animation_sysfs"),
            mock.patch("builtins.open", side_effect=lambda p, *a, **kw: FakeFile(p)),
            mock.patch("fcntl.ioctl", side_effect=fake_ioctl),
        ):
            # 1) Dual-stick LampArray mode
            ctrl.apply({
                "enabled": True,
                "mode": "dual",
                "brightness": 100,
                "color1": [255, 100, 0],
                "color2": [0, 170, 255],
            })
            self.assertTrue(any(p == "/dev/hidraw0" and b == b"\x06\x00" for p, _, b in sent))
            lamp_pkts = [b for p, _, b in sent if p == "/dev/hidraw0" and len(b) == 51 and b[0] == 0x04]
            self.assertEqual(len(lamp_pkts), 1)
            unpacked = struct.unpack("<BBB8H32B", lamp_pkts[0])
            self.assertEqual(unpacked[11:15], (255, 100, 0, 255))
            self.assertEqual(unpacked[19:23], (0, 170, 255, 255))

            # 2) Hardware Aura Rainbow Wave mode
            sent.clear()
            ctrl.apply({
                "enabled": True,
                "mode": "aura_rainbow",
                "brightness": 80,
                "speed": "fast",
                "direction": 1,
            })
            self.assertTrue(any(p == "/dev/hidraw0" and b == b"\x06\x01" for p, _, b in sent))
            aura_b3 = [b for p, _, b in sent if p == "/dev/hidraw5" and b[:2] == b"\x5d\xb3"]
            self.assertEqual(len(aura_b3), 1)
            self.assertEqual(len(aura_b3[0]), 64)
            self.assertEqual(aura_b3[0][3], 0x03)  # rainbow wave
            self.assertEqual(aura_b3[0][7], 0xF5)  # fast
            self.assertEqual(aura_b3[0][8], 0x01)  # left/CCW
            self.assertTrue(any(b[:7] == b"\x5d\xbd\x01\xff\xff\xff\xff" for _, _, b in sent))
            self.assertFalse(any(b[:4] == b"\x5d\xbd\x01\xae" for _, _, b in sent))
            self.assertTrue(any(b[:2] == b"\x5d\xb5" for _, _, b in sent))
            self.assertTrue(any(b[:2] == b"\x5d\xb4" for _, _, b in sent))

            # 3) force_wake sets target brightness directly (never bounces 0 -> 3)
            # and toggles AutonomousMode 1 -> 0 cleanly
            sent.clear()
            ctrl.apply({
                "enabled": True,
                "mode": "solid",
                "brightness": 80,
                "color1": [0, 255, 64],
            }, force_wake=True)
            bright_pkts = [b[4] for p, _, b in sent if p == "/dev/hidraw5" and b[:4] == b"\x5d\xba\xc5\xc4"]
            self.assertEqual(bright_pkts, [3])
            auto_pkts = [b[1] for p, _, b in sent if p == "/dev/hidraw0" and len(b) == 2 and b[0] == 0x06]
            self.assertEqual(auto_pkts, [1, 0])

            # 4) force_wake in hardware Aura mode kicks the MCU with a temporary mode change
            # (Static 0x00 -> Rainbow 0x03) so it exits 0x5A EC direct black after wake
            sent.clear()
            ctrl.apply({
                "enabled": True,
                "mode": "aura_rainbow",
                "brightness": 80,
                "speed": "medium",
            }, force_wake=True)
            auto_pkts = [b[1] for p, _, b in sent if p == "/dev/hidraw0" and len(b) == 2 and b[0] == 0x06]
            self.assertEqual(auto_pkts, [1])
            b3_modes = [b[3] for p, _, b in sent if p == "/dev/hidraw5" and b[:2] == b"\x5d\xb3"]
            self.assertEqual(b3_modes, [0x00, 0x03])
            bright_pkts = [b[4] for p, _, b in sent if p == "/dev/hidraw5" and b[:4] == b"\x5d\xba\xc5\xc4"]
            self.assertEqual(bright_pkts[-1], 3)

            # And for aura_static (0x00), temporary kick mode must differ (0x01 -> 0x00)
            sent.clear()
            ctrl.apply({
                "enabled": True,
                "mode": "aura_static",
                "brightness": 80,
                "color1": [0, 255, 64],
            }, force_wake=True)
            b3_modes = [b[3] for p, _, b in sent if p == "/dev/hidraw5" and b[:2] == b"\x5d\xb3"]
            self.assertEqual(b3_modes, [0x01, 0x00])

    def test_plugin_rpc_lifecycle_and_persistence(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fake_decky = types.SimpleNamespace(
                DECKY_PLUGIN_SETTINGS_DIR=tmpdir,
                logger=types.SimpleNamespace(
                    info=lambda *a, **kw: None,
                    warning=lambda *a, **kw: None,
                    error=lambda *a, **kw: None,
                ),
            )
            with mock.patch.dict(sys.modules, {"decky": fake_decky}):
                import importlib
                import main as plugin_main
                importlib.reload(plugin_main)

                fake_nodes = ally_rgb.DeviceNodes("/dev/hidraw0", "/dev/hidraw5", "00000B05:00001B4C", 4)

                async def run():
                    p = plugin_main.Plugin()
                    with (
                        mock.patch.object(ally_rgb.AllyRGBController, "get_device_info", return_value=fake_nodes),
                        mock.patch.object(ally_rgb.AllyRGBController, "apply", return_value=fake_nodes) as apply_mock,
                    ):
                        await p._main()
                        self.assertEqual(apply_mock.call_count, 1)

                        res = await p.apply_preset("portal_split")
                        self.assertTrue(res["ok"])
                        self.assertEqual(res["settings"]["mode"], "dual")
                        self.assertEqual(res["settings"]["color1"], [255, 102, 0])

                        res2 = await p.apply_settings({"brightness": 55})
                        self.assertTrue(res2["ok"])
                        self.assertEqual(res2["settings"]["brightness"], 55)

                        # Verify persisted to disk
                        with open(os.path.join(tmpdir, "settings.json"), encoding="utf-8") as sf:
                            saved = json.load(sf)
                        self.assertEqual(saved["brightness"], 55)
                        self.assertEqual(saved["mode"], "dual")

                        # Verify on_resume triggers staggered force_wake re-applies
                        with mock.patch.object(plugin_main, "RESUME_REAPPLY_DELAYS", (0.01, 0.02)):
                            before = apply_mock.call_count
                            res_resume = await p.on_resume()
                            self.assertTrue(res_resume["ok"])
                            await asyncio.sleep(0.06)
                            self.assertEqual(apply_mock.call_count, before + 2)
                            for call_args in apply_mock.call_args_list[-2:]:
                                self.assertTrue(call_args.args[1])  # force_wake=True

                        await p._unload()
                        await p._uninstall()

                asyncio.run(run())

    def test_decky_v4_manifest_and_bundle_invariants(self):
        with open(os.path.join(PLUGIN_DIR, "plugin.json"), encoding="utf-8") as f:
            manifest = json.load(f)
        with open(os.path.join(PLUGIN_DIR, "package.json"), encoding="utf-8") as f:
            pkg = json.load(f)
        with open(os.path.join(PLUGIN_DIR, "dist", "index.js"), encoding="utf-8") as f:
            bundle = f.read()

        self.assertEqual(manifest["version"], pkg["version"])
        self.assertGreaterEqual(manifest["api_version"], 1)
        self.assertEqual(pkg["type"], "module")
        self.assertIn("export default", bundle)
        self.assertIn("LOADER_API_VERSION = 3", bundle)
        self.assertIn("init.connect(1, PLUGIN_NAME)", bundle)
        self.assertIn(f'"{manifest["name"]}"', bundle)
        self.assertNotIn("staticClasses.Title", bundle)
        self.assertIn("useQuickAccessVisible", bundle)

    def test_main_reads_decky_plugin_version_env(self):
        fake_decky = types.SimpleNamespace(
            DECKY_PLUGIN_SETTINGS_DIR=tempfile.gettempdir(),
            DECKY_PLUGIN_VERSION="9.9.9",
            logger=types.SimpleNamespace(
                info=lambda *a, **kw: None,
                warning=lambda *a, **kw: None,
                error=lambda *a, **kw: None,
            ),
        )
        with mock.patch.dict(sys.modules, {"decky": fake_decky}):
            import importlib
            import main as plugin_main
            importlib.reload(plugin_main)
            self.assertEqual(plugin_main.VERSION, "9.9.9")


if __name__ == "__main__":
    unittest.main()
