# Ally RGB (Decky Loader Plugin)

Direct USB HID **LampArray** (`0x0059`, interface `00`) + **ASUS `0x5D` Aura** (interface `02`) thumbstick RGB controller for the **ROG Xbox Ally X** and **ROG Ally X** (`0B05:1B4C`) on Bazzite and SteamOS.

> **Download the latest ready-to-install Decky plugin ZIP from [GitHub Releases](https://github.com/gloverthe/AllyRGB/releases/latest).**

## Features
- **LampArray Per-Zone RGB (`0x0059`, interface `00`):** Full 24-bit RGB across all 4 thumbstick zones — solid color or independent **Left / Right stick colors** with smooth 0–100% brightness.
- **ASUS Hardware Aura Effects (`0x5D`, interface `02`):** Runs directly on the MCU at 0% CPU (**Rainbow Wave**, **Color Cycle**, **Breathe**, **Pulse**, **Strobe**, **Static**) with speed and direction controls, plus automatic `ally-fix` 4-zone sync.
- **Presets & Live Preview:** One-tap presets (Xbox Green, ROG Red, Portal Split, Rainbow Wave, etc.) and live dual-ring preview in the Quick Access Menu.
- **Suspend / Resume Auto-Restore:** Automatically wakes and re-applies your saved lighting after boot or sleep.
- **Sleep Animation Toggle:** Control whether the thumbstick rings pulse while suspended.

## Why This Plugin Exists
This plugin was created because other tools and Decky plugins did not reliably control the thumbstick RGB on the ROG Xbox Ally X under Bazzite. Through an AI-driven exploration of the kernel modules and USB HID descriptors, we mapped out the exact LampArray and ASUS Aura commands the controller expects, and this plugin was built as the result.

Specifically, on Bazzite 45 (kernel `7.3.5-ogc3.1`), `hid-asus-ally` registers `/sys/class/leds/ally:rgb:joystick_rings` with `multi_index = rgb rgb rgb rgb` (24-bit packed integers) without setting `max_intensity = 0xFFFFFF`, causing `led-class-multicolor` to clamp every written value to `<= 255` (Blue only). **Ally RGB** bypasses `sysfs` `multi_intensity` completely and talks directly to the device's HID interfaces.

## Installation
Compatible with **Decky Loader v4.0.0+** (Steam ES-module client / Steam Frame) as well as **Decky Loader v3.x**.

1. Download the latest `AllyRGB-*.zip` from the **[Releases page](https://github.com/gloverthe/AllyRGB/releases/latest)** (each release also includes a `.sha256` checksum file).
2. In Steam **Gaming Mode**, open **Quick Access Menu (`...`) → Decky → Settings (gear icon) → General** and enable **Developer Mode**.
3. Go to **Developer → Install Plugin from ZIP** and select the downloaded `AllyRGB-*.zip` file.
4. Open **Ally RGB** from your Decky plugin menu.

*(Recommended: disable RGB handling in any other hardware or RGB plugins so only Ally RGB controls the MCU.)*

## Building from Source
```bash
python3 -W error -m unittest discover -s tests -v
python3 scripts/package.py
```
This outputs `AllyRGB-<version>.zip` and `AllyRGB-<version>.zip.sha256` in the repository root.
