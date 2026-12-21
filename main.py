"""Decky Loader backend for Ally RGB."""

from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
import time
from typing import Any

import decky

PLUGIN_DIR = os.path.dirname(os.path.abspath(__file__))
if PLUGIN_DIR not in sys.path:
    sys.path.insert(0, PLUGIN_DIR)

import ally_rgb  # noqa: E402


def _read_version() -> str:
    env_ver = getattr(decky, "DECKY_PLUGIN_VERSION", "") or os.getenv("DECKY_PLUGIN_VERSION", "")
    if env_ver:
        return str(env_ver)
    for filename in ("package.json", "plugin.json"):
        try:
            with open(os.path.join(PLUGIN_DIR, filename), "r", encoding="utf-8") as f:
                ver = json.load(f).get("version")
            if ver:
                return str(ver)
        except (OSError, ValueError):
            continue
    return "1.0.0"


VERSION = _read_version()


def _atomic_write_json(path: str, data: dict[str, Any]) -> None:
    parent = os.path.dirname(path)
    os.makedirs(parent, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=".settings-", suffix=".tmp", dir=parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, path)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def _suspend_offset_seconds() -> float:
    """Return CLOCK_BOOTTIME - CLOCK_MONOTONIC.

    CLOCK_MONOTONIC pauses during suspend while CLOCK_BOOTTIME continues counting,
    so any increase in their difference reliably indicates a suspend/resume cycle
    regardless of sleep duration or NTP wall-clock adjustments.
    """
    boottime = getattr(time, "CLOCK_BOOTTIME", None)
    if boottime is not None:
        return time.clock_gettime(boottime) - time.monotonic()
    return time.time() - time.monotonic()


# Staggered delays (seconds after resume) to beat late USB re-enumeration,
# hid-asus-ally's 1500ms delayed `0 0 0 0` clear, and asusd resume hooks.
RESUME_REAPPLY_DELAYS = (1.5, 3.5, 6.5, 10.0)
REPROBE_REAPPLY_DELAYS = (2.0, 4.5)


class Plugin:
    async def _main(self) -> None:
        self.controller = ally_rgb.AllyRGBController()
        self.settings_path = os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "settings.json")
        self.settings = self._load_settings()
        self._lock = asyncio.Lock()
        self._device = self.controller.get_device_info()
        self._last_error = ""
        self._wake_task: asyncio.Task | None = None
        self._reapply_seq_task: asyncio.Task | None = None
        self._last_resume_scheduled: float = 0.0

        decky.logger.info(f"Ally RGB v{VERSION} starting; device={self._device.to_dict()}")
        await self._apply_current(force_wake=True)
        self._wake_task = asyncio.create_task(self._resume_watcher())

    async def _unload(self) -> None:
        for attr in ("_wake_task", "_reapply_seq_task"):
            task = getattr(self, attr, None)
            if task is not None:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
                setattr(self, attr, None)
        decky.logger.info("Ally RGB unloaded.")

    async def _uninstall(self) -> None:
        decky.logger.info("Ally RGB uninstalled.")

    def _load_settings(self) -> dict[str, Any]:
        try:
            with open(self.settings_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return ally_rgb.sanitize_settings(data)
        except (OSError, ValueError):
            return dict(ally_rgb.DEFAULT_SETTINGS)

    def _save_settings(self) -> None:
        try:
            _atomic_write_json(self.settings_path, self.settings)
        except OSError as exc:
            decky.logger.warning(f"Failed to save settings: {exc}")

    async def _apply_current(self, force_wake: bool = False) -> bool:
        async with self._lock:
            try:
                self._device = await asyncio.to_thread(self.controller.apply, self.settings, force_wake)
                self._last_error = ""
                return True
            except Exception as exc:
                self._last_error = str(exc)
                decky.logger.error(f"Failed to apply Ally RGB settings: {exc}")
                return False

    def _cancel_resume_sequence(self) -> None:
        if self._reapply_seq_task is not None and not self._reapply_seq_task.done():
            self._reapply_seq_task.cancel()
        self._reapply_seq_task = None

    def _schedule_resume_reapply(
        self,
        reason: str,
        delays: tuple[float, ...] | None = None,
        force_restart: bool = False,
    ) -> None:
        now = time.monotonic()
        if (
            not force_restart
            and self._reapply_seq_task is not None
            and not self._reapply_seq_task.done()
            and (now - self._last_resume_scheduled) < 1.5
        ):
            # Already running a fresh resume restore triggered moments ago (e.g. boottime + SteamClient).
            return

        self._cancel_resume_sequence()
        self._last_resume_scheduled = now
        active_delays = RESUME_REAPPLY_DELAYS if delays is None else delays

        async def _run() -> None:
            prev = 0.0
            for delay in active_delays:
                await asyncio.sleep(max(0.0, delay - prev))
                prev = delay
                decky.logger.info(f"Resume re-apply ({reason}) at +{delay:.1f}s")
                await self._apply_current(force_wake=True)

        self._reapply_seq_task = asyncio.create_task(_run())

    async def _resume_watcher(self) -> None:
        """Detect suspend/resume AND hid-asus-ally USB re-probes after wake."""
        poll_interval = 1.0
        last_offset = _suspend_offset_seconds()
        last_fp = ally_rgb.device_fingerprint()
        while True:
            await asyncio.sleep(poll_interval)
            now_offset = _suspend_offset_seconds()
            slept_for = now_offset - last_offset
            last_offset = now_offset
            now_fp = ally_rgb.device_fingerprint()

            if slept_for >= 0.5:
                last_fp = now_fp
                decky.logger.info(f"Wake from suspend detected (slept {slept_for:.1f}s); scheduling RGB restore")
                self._schedule_resume_reapply(f"boottime+{slept_for:.1f}s", RESUME_REAPPLY_DELAYS)
            elif now_fp is not None and now_fp != last_fp:
                # hid-asus-ally re-probed the USB device; wait past its 1500ms clear and restore.
                last_fp = now_fp
                decky.logger.info(f"LED device re-probed ({now_fp[0]}); scheduling post-probe RGB restore")
                self._schedule_resume_reapply("usb_reprobe", REPROBE_REAPPLY_DELAYS, force_restart=True)
            else:
                last_fp = now_fp

    def _state_payload(self, ok: bool = True, error: str = "") -> dict[str, Any]:
        return {
            "ok": ok,
            "error": error or self._last_error,
            "version": VERSION,
            "settings": dict(self.settings),
            "device": self._device.to_dict(),
            "presets": [
                {
                    "id": pid,
                    "label": p["label"],
                    "swatch": p["swatch"],
                    "swatch2": p.get("swatch2", ""),
                }
                for pid, p in ally_rgb.PRESETS.items()
            ],
        }

    # --- Frontend RPC methods ---

    async def get_state(self) -> dict[str, Any]:
        self._device = await asyncio.to_thread(self.controller.get_device_info)
        return self._state_payload(ok=True)

    async def apply_settings(self, patch: dict[str, Any]) -> dict[str, Any]:
        self._cancel_resume_sequence()
        merged = dict(self.settings)
        if isinstance(patch, dict):
            merged.update(patch)
        self.settings = ally_rgb.sanitize_settings(merged)
        self._save_settings()
        ok = await self._apply_current()
        return self._state_payload(ok=ok, error="" if ok else self._last_error)

    async def apply_preset(self, preset_id: str) -> dict[str, Any]:
        self._cancel_resume_sequence()
        preset = ally_rgb.PRESETS.get(preset_id)
        if not preset:
            return self._state_payload(ok=False, error=f"Unknown preset: {preset_id}")
        merged = dict(self.settings)
        merged.update(preset["patch"])
        self.settings = ally_rgb.sanitize_settings(merged)
        self._save_settings()
        ok = await self._apply_current()
        return self._state_payload(ok=ok, error="" if ok else self._last_error)

    async def reapply(self) -> dict[str, Any]:
        self._cancel_resume_sequence()
        ok = await self._apply_current(force_wake=True)
        return self._state_payload(ok=ok, error="" if ok else self._last_error)

    async def on_resume(self) -> dict[str, Any]:
        """Called by SteamClient resume hook as a secondary wake trigger."""
        decky.logger.info("SteamClient resume notification received; scheduling RGB restore")
        self._schedule_resume_reapply("steam_client")
        return self._state_payload(ok=True)
