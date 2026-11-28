"""Direct USB HID LampArray + ASUS 0x5D Aura RGB controller for ROG Xbox Ally X / ROG Ally X.

Bypasses the Bazzite 45 / Linux 7.3 `hid-asus-ally` + `led-class-multicolor` clamping bug
where `/sys/class/leds/ally:rgb:joystick_rings/multi_intensity` clamps all values to <= 255.

Hardware interfaces on 0B05:1B4C (and 0B05:1ABE):
  - Interface 00: USB HID LampArray (Usage Page 0x0059, 4 lamps = 2 per thumbstick)
  - Interface 02: ASUS N-KEY Vendor HID (Report ID 0x5D Aura + Report ID 0x5A EC commands)
"""

from __future__ import annotations

import fcntl
import glob
import os
import struct
import time
from dataclasses import dataclass
from typing import Any

# Supported ASUS ROG Ally USB VID:PID pairs (uppercase hex as shown in uevent HID_ID)
SUPPORTED_HID_IDS = (
    "00000B05:00001B4C",  # ROG Ally X / ROG Xbox Ally X
    "00000B05:00001ABE",  # ROG Ally (original)
)

SYSFS_LED_DIR = "/sys/class/leds/ally:rgb:joystick_rings"

# ASUS Aura 0x5D mode IDs
AURA_MODES = {
    "aura_static": 0x00,
    "aura_breathe": 0x01,
    "aura_color_cycle": 0x02,
    "aura_rainbow": 0x03,
    "aura_strobe": 0x0A,
    "aura_pulse": 0x0C,
}

# ASUS Aura speed byte values
AURA_SPEEDS = {
    "slow": 0xE1,
    "medium": 0xEB,
    "fast": 0xF5,
}

VALID_MODES = (
    "solid",
    "dual",
    "aura_static",
    "aura_breathe",
    "aura_color_cycle",
    "aura_rainbow",
    "aura_pulse",
    "aura_strobe",
)

DEFAULT_SETTINGS: dict[str, Any] = {
    "enabled": True,
    "mode": "solid",
    "brightness": 80,           # 0..100
    "color1": [0, 255, 64],     # Primary / Left stick RGB (default: Xbox Green)
    "color2": [0, 170, 255],    # Secondary / Right stick RGB (default: Cyan-Blue)
    "speed": "medium",          # slow | medium | fast
    "direction": 0,             # 0 = Right/CW, 1 = Left/CCW
    "sleep_animation": False,   # Pulse ring LEDs during suspend
}

PRESETS: dict[str, dict[str, Any]] = {
    "xbox_green": {
        "label": "Xbox Green",
        "swatch": "#00FF40",
        "patch": {"enabled": True, "mode": "solid", "color1": [0, 255, 64]},
    },
    "rog_red": {
        "label": "ROG Red",
        "swatch": "#FF1428",
        "patch": {"enabled": True, "mode": "solid", "color1": [255, 20, 40]},
    },
    "electric_blue": {
        "label": "Electric Blue",
        "swatch": "#0088FF",
        "patch": {"enabled": True, "mode": "solid", "color1": [0, 136, 255]},
    },
    "cyber_cyan": {
        "label": "Cyber Cyan",
        "swatch": "#00F0FF",
        "patch": {"enabled": True, "mode": "solid", "color1": [0, 240, 255]},
    },
    "purple_glow": {
        "label": "Purple Glow",
        "swatch": "#A020FF",
        "patch": {"enabled": True, "mode": "solid", "color1": [160, 32, 255]},
    },
    "warm_white": {
        "label": "Warm White",
        "swatch": "#FFF0D8",
        "patch": {"enabled": True, "mode": "solid", "color1": [255, 240, 216]},
    },
    "portal_split": {
        "label": "Portal Split",
        "swatch": "#FF6600",
        "swatch2": "#00AAFF",
        "patch": {
            "enabled": True,
            "mode": "dual",
            "color1": [255, 102, 0],
            "color2": [0, 170, 255],
        },
    },
    "xbox_cyan_split": {
        "label": "Xbox / Cyan",
        "swatch": "#00FF40",
        "swatch2": "#00D8FF",
        "patch": {
            "enabled": True,
            "mode": "dual",
            "color1": [0, 255, 64],
            "color2": [0, 216, 255],
        },
    },
    "rainbow_wave": {
        "label": "Rainbow Wave",
        "swatch": "rainbow",
        "patch": {"enabled": True, "mode": "aura_rainbow", "speed": "medium"},
    },
    "breathe_xbox": {
        "label": "Xbox Breathe",
        "swatch": "#00FF40",
        "swatch2": "#004422",
        "patch": {
            "enabled": True,
            "mode": "aura_breathe",
            "color1": [0, 255, 64],
            "color2": [0, 68, 34],
            "speed": "slow",
        },
    },
}


def _hidiocsfeature(length: int) -> int:
    return 0xC0004806 | (length << 16)


def _hidiocgfeature(length: int) -> int:
    return 0xC0004807 | (length << 16)


def _clamp_byte(value: Any, default: int = 0) -> int:
    try:
        iv = int(value)
    except (TypeError, ValueError):
        return default
    return max(0, min(255, iv))


def _clamp_rgb(value: Any, default: list[int]) -> list[int]:
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        return list(default)
    return [_clamp_byte(value[i], default[i]) for i in range(3)]


def sanitize_settings(raw: dict[str, Any] | None) -> dict[str, Any]:
    src = raw if isinstance(raw, dict) else {}
    mode = src.get("mode", DEFAULT_SETTINGS["mode"])
    if mode not in VALID_MODES:
        mode = DEFAULT_SETTINGS["mode"]
    speed = src.get("speed", DEFAULT_SETTINGS["speed"])
    if speed not in AURA_SPEEDS:
        speed = DEFAULT_SETTINGS["speed"]
    try:
        brightness = max(0, min(100, int(src.get("brightness", DEFAULT_SETTINGS["brightness"]))))
    except (TypeError, ValueError):
        brightness = DEFAULT_SETTINGS["brightness"]
    direction = 1 if src.get("direction") in (1, True, "1", "left") else 0
    return {
        "enabled": bool(src.get("enabled", DEFAULT_SETTINGS["enabled"])),
        "mode": mode,
        "brightness": brightness,
        "color1": _clamp_rgb(src.get("color1"), DEFAULT_SETTINGS["color1"]),
        "color2": _clamp_rgb(src.get("color2"), DEFAULT_SETTINGS["color2"]),
        "speed": speed,
        "direction": direction,
        "sleep_animation": bool(src.get("sleep_animation", DEFAULT_SETTINGS["sleep_animation"])),
    }


@dataclass
class DeviceNodes:
    lamparray: str | None = None
    asus_hid: str | None = None
    hid_id: str | None = None
    lamp_count: int = 4

    def to_dict(self) -> dict[str, Any]:
        return {
            "lamparray": self.lamparray,
            "asus_hid": self.asus_hid,
            "hid_id": self.hid_id,
            "lamp_count": self.lamp_count,
            "ready": bool(self.lamparray or self.asus_hid),
        }


def _send_feature(fd, data: bytes | list[int], pad: int | None = None) -> None:
    buf = bytearray(data)
    if pad is not None and len(buf) < pad:
        buf.extend(b"\x00" * (pad - len(buf)))
    fcntl.ioctl(fd, _hidiocsfeature(len(buf)), buf)


def _get_feature(fd, report_id: int, length: int) -> bytes:
    buf = bytearray(length)
    buf[0] = report_id
    fcntl.ioctl(fd, _hidiocgfeature(length), buf)
    return bytes(buf)


def discover_devices() -> DeviceNodes:
    """Locate the ROG Ally LampArray (interface 00) and ASUS HID (interface 02) hidraw nodes."""
    nodes = DeviceNodes()
    for sys_path in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        uevent_path = os.path.join(sys_path, "device", "uevent")
        try:
            with open(uevent_path, "r", encoding="utf-8", errors="ignore") as f:
                uevent = f.read()
        except OSError:
            continue

        matched_id = None
        for hid_id in SUPPORTED_HID_IDS:
            if hid_id in uevent:
                matched_id = hid_id
                break
        if not matched_id:
            continue

        iface_path = os.path.join(sys_path, "device", "..", "bInterfaceNumber")
        if not os.path.exists(iface_path):
            continue
        try:
            with open(iface_path, "r", encoding="utf-8") as f:
                iface = f.read().strip()
        except OSError:
            continue

        dev_path = f"/dev/{os.path.basename(sys_path)}"
        nodes.hid_id = matched_id
        if iface == "00" and nodes.lamparray is None:
            nodes.lamparray = dev_path
        elif iface == "02" and nodes.asus_hid is None:
            nodes.asus_hid = dev_path

    # Query LampCount if LampArray is present
    if nodes.lamparray:
        try:
            with open(nodes.lamparray, "r+b", buffering=0) as f0:
                attr = _get_feature(f0, 0x01, 23)
                count = struct.unpack_from("<H", attr, 1)[0]
                if 1 <= count <= 8:
                    nodes.lamp_count = count
        except OSError:
            pass

    return nodes


def _brightness_to_hw_level(brightness_pct: int, enabled: bool) -> int:
    if not enabled or brightness_pct <= 0:
        return 0
    if brightness_pct <= 33:
        return 1
    if brightness_pct <= 66:
        return 2
    return 3


def _build_lamp_multi_update(zones_rgb: list[tuple[int, int, int]], intensity: int) -> bytes:
    """Build LampMultiUpdateReport (Report ID 4, 51 bytes) for up to 8 lamps."""
    count = min(8, len(zones_rgb))
    lamp_ids = list(range(count)) + [0] * (8 - count)
    channels: list[int] = []
    for i in range(8):
        if i < count:
            r, g, b = zones_rgb[i]
            channels.extend([_clamp_byte(r), _clamp_byte(g), _clamp_byte(b), _clamp_byte(intensity)])
        else:
            channels.extend([0, 0, 0, 0])
    return struct.pack("<BBB8H32B", 0x04, count, 0x01, *lamp_ids, *channels)


def device_fingerprint() -> tuple[str, int, int] | None:
    """Return a fingerprint of the kernel LED device node.

    When the ROG Ally USB MCU re-enumerates on wake, `hid-asus-ally` recreates
    `/sys/class/leds/ally:rgb:joystick_rings` with a new device path / inode / mtime
    and then clears the LEDs to `0 0 0 0` after an internal 1500ms delay.
    """
    try:
        real = os.path.realpath(SYSFS_LED_DIR)
        st = os.stat(SYSFS_LED_DIR)
        return (real, st.st_ino, st.st_mtime_ns)
    except OSError:
        return None


def _set_sleep_animation_sysfs(enabled: bool) -> None:
    path = os.path.join(SYSFS_LED_DIR, "sleep_animation")
    if not os.path.exists(path):
        return
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write("1\n" if enabled else "0\n")
    except OSError:
        pass


class AllyRGBController:
    """Applies settings to the ROG Xbox Ally X / ROG Ally X thumbstick RGB rings."""

    def __init__(self) -> None:
        self._initialized = False
        self._last_hw_level: int | None = None
        self._last_ec_mask: int | None = None
        self._last_autonomous: int | None = None

    def get_device_info(self) -> DeviceNodes:
        return discover_devices()

    def apply(self, settings: dict[str, Any], force_wake: bool = False) -> DeviceNodes:
        cfg = sanitize_settings(settings)
        nodes = discover_devices()
        if not nodes.lamparray and not nodes.asus_hid:
            raise RuntimeError("ROG Ally RGB HID device (0B05:1B4C / 1ABE) not found")

        enabled = cfg["enabled"] and cfg["brightness"] > 0
        mode = cfg["mode"]
        brightness_pct = cfg["brightness"]
        r1, g1, b1 = cfg["color1"]
        r2, g2, b2 = cfg["color2"]
        sleep_anim = cfg["sleep_animation"]

        # LED power mask: bit0=boot, bit1=awake, bit2=sleep, bit3=shutdown
        ec_power_mask = 0x0F if sleep_anim else 0x0B

        # 1. Wake / configure master brightness & power states on ASUS HID (interface 02)
        # Only re-send wake/power packets when forced or when brightness/power state changes,
        # keeping live RGB slider updates flicker-free.
        if nodes.asus_hid:
            hw_level = 3 if (enabled and mode in ("solid", "dual")) else _brightness_to_hw_level(brightness_pct, enabled)
            need_power = force_wake or not self._initialized
            need_brightness = need_power or hw_level != self._last_hw_level
            need_ec_mask = need_power or ec_power_mask != self._last_ec_mask
            if need_power or need_brightness or need_ec_mask:
                with open(nodes.asus_hid, "r+b", buffering=0) as f5:
                    if need_power:
                        # ROG Ally / Ally X zone-sync & power command (ally-fix).
                        # Never send laptop `5d bd 01 ae ...` bytes here, as those desync the
                        # 4 Ally zones and break hardware Rainbow/Aura animations.
                        _send_feature(f5, [0x5D, 0xBD, 0x01, 0xFF, 0xFF, 0xFF, 0xFF], pad=64)
                        time.sleep(0.05)
                    if need_brightness:
                        # Never send brightness=0 right before hw_level>0: if the MCU is busy
                        # right after wake it can drop the second report and stay dark.
                        _send_feature(f5, [0x5D, 0xBA, 0xC5, 0xC4, hw_level], pad=64)
                        time.sleep(0.05)
                    if need_ec_mask:
                        # EC sleep/awake LED power mask
                        _send_feature(f5, [0x5A, 0xD1, 0x09, 0x01, ec_power_mask], pad=16)
                        time.sleep(0.03)
                self._initialized = True
                self._last_hw_level = hw_level
                self._last_ec_mask = ec_power_mask

        _set_sleep_animation_sysfs(sleep_anim)

        # 2. If disabled, blank LampArray lamps and stop here
        if not enabled:
            if nodes.lamparray:
                with open(nodes.lamparray, "r+b", buffering=0) as f0:
                    if force_wake or self._last_autonomous != 0:
                        _send_feature(f0, [0x06, 0x00])  # Host LampArray control
                        self._last_autonomous = 0
                    blank = [(0, 0, 0)] * nodes.lamp_count
                    _send_feature(f0, _build_lamp_multi_update(blank, 0))
            return nodes

        # 3A. LampArray modes (full 24-bit per-zone RGB + smooth 0-100% intensity)
        if mode in ("solid", "dual"):
            if not nodes.lamparray:
                # Fallback to Aura static if LampArray interface isn't exposed (e.g. original Ally)
                mode = "aura_static"
            else:
                intensity = max(1, min(255, round(brightness_pct * 255 / 100)))
                # Scale RGB directly as well as setting intensity so brightness works smoothly
                # across all LampArray firmware revisions.
                scale = brightness_pct / 100.0
                c1 = (round(r1 * scale), round(g1 * scale), round(b1 * scale))
                c2 = (round(r2 * scale), round(g2 * scale), round(b2 * scale))

                if mode == "dual" and nodes.lamp_count >= 4:
                    # Lamps 0,1 = Left thumbstick ring; Lamps 2,3 = Right thumbstick ring
                    zones = [c1, c1, c2, c2]
                else:
                    zones = [c1] * nodes.lamp_count

                with open(nodes.lamparray, "r+b", buffering=0) as f0:
                    if force_wake or self._last_autonomous != 0:
                        if force_wake:
                            # Toggle AutonomousMode 1 -> 0 with a generous MCU settle delay so
                            # the controller cleanly re-enters Host LampArray mode after wake.
                            _send_feature(f0, [0x06, 0x01])
                            time.sleep(0.05)
                        _send_feature(f0, [0x06, 0x00])  # AutonomousMode = 0 (Host control)
                        self._last_autonomous = 0
                        time.sleep(0.03)
                    _send_feature(f0, _build_lamp_multi_update(zones, intensity))
                return nodes

        # 3B. Hardware MCU Aura 0x5D modes (0% CPU)
        if nodes.lamparray and (force_wake or self._last_autonomous != 1):
            with open(nodes.lamparray, "r+b", buffering=0) as f0:
                _send_feature(f0, [0x06, 0x01])  # AutonomousMode = 1 (MCU/Aura control)
                self._last_autonomous = 1
            time.sleep(0.05)

        if not nodes.asus_hid:
            raise RuntimeError("ASUS Aura HID interface (interface 02) not found")

        aura_mode_byte = AURA_MODES.get(mode, 0x00)
        speed_byte = AURA_SPEEDS.get(cfg["speed"], AURA_SPEEDS["medium"])
        direction_byte = 0x01 if cfg["direction"] else 0x00
        hw_level = _brightness_to_hw_level(brightness_pct, enabled)

        aura_pkt = [
            0x5D, 0xB3,
            0x00,            # Zone (all)
            aura_mode_byte,  # Effect mode
            r1, g1, b1,      # Primary color
            speed_byte,      # Speed
            direction_byte,  # Direction
            0x00,            # Reserved
            r2, g2, b2,      # Secondary color (used by Breathe)
        ]

        with open(nodes.asus_hid, "r+b", buffering=0) as f5:
            # Ensure all 4 Ally zones are synced before applying hardware Aura effects
            _send_feature(f5, [0x5D, 0xBD, 0x01, 0xFF, 0xFF, 0xFF, 0xFF], pad=64)
            time.sleep(0.05)
            if force_wake:
                # After hid-asus-ally sends 0x5A EC direct black (0 0 0 0) on wake,
                # the MCU ignores re-sending the SAME Aura mode byte. Applying a
                # different temporary mode first forces the MCU to exit 0x5A direct
                # mode and restart the Hardware Aura engine.
                kick_mode = 0x01 if aura_mode_byte == 0x00 else 0x00
                kick_pkt = [
                    0x5D, 0xB3,
                    0x00,
                    kick_mode,
                    r1, g1, b1,
                    speed_byte,
                    direction_byte,
                    0x00,
                    r2, g2, b2,
                ]
                _send_feature(f5, kick_pkt, pad=64)
                time.sleep(0.05)
                _send_feature(f5, [0x5D, 0xB5], pad=64)  # Apply temporary mode
                time.sleep(0.10)
            _send_feature(f5, aura_pkt, pad=64)
            time.sleep(0.05)
            _send_feature(f5, [0x5D, 0xB5], pad=64)  # Apply
            time.sleep(0.05)
            _send_feature(f5, [0x5D, 0xB4], pad=64)  # Save to MCU flash
            time.sleep(0.04)
            # Re-assert master brightness after Aura apply/save so LEDs stay lit post-wake
            _send_feature(f5, [0x5D, 0xBA, 0xC5, 0xC4, hw_level], pad=64)

        return nodes
