# Ally RGB (Decky Loader Plugin)

Direct USB HID **LampArray** (`0x0059`, interface `00`) + **ASUS `0x5D` Aura** (interface `02`) thumbstick RGB controller for the **ROG Xbox Ally X** and **ROG Ally X** (`0B05:1B4C`) on Bazzite and SteamOS.

## Why This Plugin Exists
On Bazzite 45 (kernel `7.3.5-ogc3.1`), `hid-asus-ally` registers `/sys/class/leds/ally:rgb:joystick_rings` with `multi_index = rgb rgb rgb rgb` (24-bit packed integers) without setting `max_intensity = 0xFFFFFF`, causing `led-class-multicolor` to clamp every written value to `<= 255` (Blue only).

**Ally RGB** bypasses `sysfs` `multi_intensity` entirely and communicates directly with the hardware's HID interfaces:
- **LampArray (`hidraw`, interface `00`)** — Full 24-bit RGB across all 4 thumbstick zones (solid color or independent Left / Right stick colors + smooth 0–100% brightness).
- **ASUS Aura (`0x5D` on `hidraw`, interface `02`)** — Hardware MCU effects (Rainbow Wave, Color Cycle, Breathe, Pulse, Strobe, Static) with 0% CPU usage, plus master brightness & power wake.
- **Auto-restore** — Saves your settings and automatically re-applies them on boot and after waking from suspend.

## Installation
1. In Steam Gaming Mode, open **Quick Access Menu (`...`) → Decky → Settings (gear icon) → General**.
2. Enable **Developer Mode**.
3. Go to **Developer** and choose **Install Plugin from ZIP**.
4. Select `AllyRGB-1.0.0.zip`.

*(Recommended: disable RGB handling in Ally Center / Panel de Control so only Ally RGB controls the rings.)*
