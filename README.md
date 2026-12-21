# Ally RGB (Decky Loader Plugin)

Direct USB HID **LampArray** (`0x0059`, interface `00`) + **ASUS `0x5D` Aura** (interface `02`) thumbstick RGB controller for the **ROG Xbox Ally X** and **ROG Ally X** (`0B05:1B4C`) on Bazzite and SteamOS.

> **Download the latest ready-to-install Decky plugin ZIP from [GitHub Releases](https://github.com/gloverthe/AllyRGB/releases/latest).**

---

## Features
- **LampArray Per-Zone RGB (`0x0059`, interface `00`):** Full 24-bit RGB across all 4 thumbstick zones — solid color or independent **Left / Right stick colors** with smooth 0–100% brightness.
- **ASUS Hardware Aura Effects (`0x5D`, interface `02`):** Runs directly on the MCU at 0% CPU overhead (**Rainbow Wave**, **Color Cycle**, **Breathe**, **Pulse**, **Strobe**, **Static**) with speed and direction controls, plus automatic `ally-fix` 4-zone sync.
- **Presets & Live Preview:** One-tap presets (Xbox Green, ROG Red, Portal Split, Rainbow Wave, etc.) and live dual-ring preview in the Quick Access Menu.
- **Suspend / Resume Auto-Restore:** Hooks system power-state transitions to automatically re-initialize the MCU and re-apply active lighting profiles immediately after boot or sleep.
- **Sleep Animation Toggle:** Control whether the thumbstick rings pulse while the device is suspended.

---

## Why This Plugin Exists
Existing tools and Decky plugins frequently fail to reliably control thumbstick RGB on the ROG Ally X under Bazzite—often leaving rings permanently unlit after sleep or locking them into a single color.

By tracing the kernel module behavior and reverse-engineering the USB HID descriptors, we identified the underlying culprit: on Bazzite 45 (kernel `7.3.5-ogc3.1`), `hid-asus-ally` registers `/sys/class/leds/ally:rgb:joystick_rings` with `multi_index = rgb rgb rgb rgb` (24-bit packed integers) without setting `max_intensity = 0xFFFFFF`. This causes the kernel's `led-class-multicolor` subsystem to clamp every written value to `<= 255` (forcing Blue only).

**Ally RGB** completely bypasses the broken `sysfs` `multi_intensity` interface, directly addressing the device's native USB HID endpoints for deterministic control and zero-overhead hardware effects.

---

## Important Pre-Requisite
> **Before using Ally RGB:** Disable RGB management in any other hardware, Decky, or system tools (such as **HueSync**, **Ally Center**, or custom OpenGamepadUI/Handheld Daemon LED hooks). Running multiple tools targeting the same MCU interfaces simultaneously will cause USB endpoint collisions and state flickering.

---

## Installation
Compatible with **Decky Loader v4.0.0+** (Steam ES-module client / Steam Frame) as well as **Decky Loader v3.x**.

1. Download the latest `AllyRGB-*.zip` from the **[Releases page](https://github.com/gloverthe/AllyRGB/releases/latest)** (each release also includes a `.sha256` checksum file).
2. In Steam **Gaming Mode**, open **Quick Access Menu (`...`) → Decky → Settings (gear icon) → General** and enable **Developer Mode**.
3. Navigate to **Developer → Install Plugin from ZIP** and select the downloaded `AllyRGB-*.zip` file.
4. Open **Ally RGB** directly from your Decky plugin menu.

---

## Building from Source
```bash
# Run unit tests
python3 -W error -m unittest discover -s tests -v

# Package the release artifact
python3 scripts/package.py
