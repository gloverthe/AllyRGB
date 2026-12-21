// Ally RGB - Decky Loader v4 / v3 (api_version: 1) frontend bundle
// Uses Steam/Decky runtime globals directly (SP_REACT, DFL, deckyLoaderAPIInit)
// and negotiates Decky frontend loader API v3 with v1 fallback (matching @decky/api v1.2.0).

const React = SP_REACT;
const h = React.createElement;
const { useState, useEffect, useCallback, useRef } = React;
const dfl = typeof DFL !== "undefined" && DFL ? DFL : {};
const PanelSection =
  dfl.PanelSection ||
  function FallbackPanelSection({ title, children }) {
    return h(
      "div",
      { style: { padding: "8px 16px" } },
      title
        ? h(
            "div",
            {
              style: {
                fontSize: "12px",
                fontWeight: 600,
                textTransform: "uppercase",
                opacity: 0.7,
                marginBottom: "6px",
              },
            },
            title
          )
        : null,
      children
    );
  };
const PanelSectionRow =
  dfl.PanelSectionRow ||
  function FallbackPanelSectionRow({ children }) {
    return h("div", { style: { marginBottom: "8px" } }, children);
  };
const Field =
  dfl.Field ||
  function FallbackField({ label, description, children }) {
    return h(
      "div",
      {
        style: {
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          gap: "8px",
          padding: "4px 0",
        },
      },
      h(
        "div",
        null,
        label ? h("div", { style: { fontSize: "14px" } }, label) : null,
        description ? h("div", { style: { fontSize: "12px", opacity: 0.7 } }, description) : null
      ),
      children
    );
  };
const { ToggleField, SliderField, DropdownItem, ButtonItem } = dfl;

const PLUGIN_NAME = "Ally RGB";
const LOADER_API_VERSION = 3;

function connectDeckyApi() {
  const init =
    typeof window !== "undefined"
      ? window.__DECKY_SECRET_INTERNALS_DO_NOT_USE_OR_YOU_WILL_BE_FIRED_deckyLoaderAPIInit
      : null;
  if (!init || typeof init.connect !== "function") {
    return null;
  }
  // Decky Loader v3.0.x throws on API version mismatch; fall back to v1 cleanly.
  try {
    return init.connect(LOADER_API_VERSION, PLUGIN_NAME);
  } catch (_) {
    try {
      return init.connect(1, PLUGIN_NAME);
    } catch (_) {
      return null;
    }
  }
}

const deckyApi = connectDeckyApi();
const useQuickAccessVisible =
  deckyApi && typeof deckyApi.useQuickAccessVisible === "function"
    ? deckyApi.useQuickAccessVisible
    : () => true;

function makeCallable(method) {
  if (deckyApi && typeof deckyApi.callable === "function") {
    return deckyApi.callable(method);
  }
  if (deckyApi && typeof deckyApi.call === "function") {
    return (...args) => deckyApi.call(method, ...args);
  }
  return async () => ({ ok: false, error: "Decky API bridge unavailable" });
}

const rpcGetState = makeCallable("get_state");
const rpcApplySettings = makeCallable("apply_settings");
const rpcApplyPreset = makeCallable("apply_preset");
const rpcReapply = makeCallable("reapply");
const rpcOnResume = makeCallable("on_resume");

function showToast(title, body) {
  try {
    if (deckyApi && deckyApi.toaster && typeof deckyApi.toaster.toast === "function") {
      deckyApi.toaster.toast({ title, body });
    }
  } catch (_) {}
}

const MODE_OPTIONS = [
  { data: "solid", label: "Solid Color (LampArray)" },
  { data: "dual", label: "Dual Stick — Left / Right" },
  { data: "aura_rainbow", label: "Rainbow Wave (Hardware)" },
  { data: "aura_color_cycle", label: "Color Cycle (Hardware)" },
  { data: "aura_breathe", label: "Breathe (Hardware)" },
  { data: "aura_pulse", label: "Pulse (Hardware)" },
  { data: "aura_strobe", label: "Strobe (Hardware)" },
  { data: "aura_static", label: "Static (Hardware Aura)" },
];

const SPEED_OPTIONS = [
  { data: "slow", label: "Slow" },
  { data: "medium", label: "Medium" },
  { data: "fast", label: "Fast" },
];

function rgbToHex(rgb) {
  const [r = 0, g = 0, b = 0] = rgb || [];
  const toHex = (n) => Math.max(0, Math.min(255, Math.round(n))).toString(16).padStart(2, "0");
  return `#${toHex(r)}${toHex(g)}${toHex(b)}`.toUpperCase();
}

function rgbCss(rgb) {
  const [r = 0, g = 0, b = 0] = rgb || [];
  return `rgb(${r}, ${g}, ${b})`;
}

// Preserve last known state across QAM close/reopen so the panel opens instantly.
let cachedState = null;

function RingIcon() {
  return h(
    "svg",
    {
      xmlns: "http://www.w3.org/2000/svg",
      viewBox: "0 0 24 24",
      fill: "none",
      stroke: "currentColor",
      strokeWidth: 2,
      strokeLinecap: "round",
      strokeLinejoin: "round",
      style: { width: "1em", height: "1em" },
    },
    h("circle", { cx: 7.5, cy: 12, r: 4.5 }),
    h("circle", { cx: 7.5, cy: 12, r: 1.5, fill: "currentColor" }),
    h("circle", { cx: 16.5, cy: 12, r: 4.5 }),
    h("circle", { cx: 16.5, cy: 12, r: 1.5, fill: "currentColor" })
  );
}

function RingPreview({ settings }) {
  const enabled = settings.enabled && settings.brightness > 0;
  const mode = settings.mode;
  const isRainbow = mode === "aura_rainbow" || mode === "aura_color_cycle";
  const isDual = mode === "dual";
  const leftColor = rgbCss(settings.color1);
  const rightColor = isDual ? rgbCss(settings.color2) : leftColor;
  const opacity = enabled ? Math.max(0.25, settings.brightness / 100) : 0.15;

  const makeRing = (label, color) => {
    const ringStyle = isRainbow && enabled
      ? {
          width: "38px",
          height: "38px",
          borderRadius: "50%",
          padding: "4px",
          background: "conic-gradient(#ff2040, #ffaa00, #00ff40, #00d8ff, #8020ff, #ff2040)",
          boxShadow: "0 0 10px rgba(0, 220, 255, 0.55)",
          opacity,
          boxSizing: "border-box",
        }
      : {
          width: "38px",
          height: "38px",
          borderRadius: "50%",
          padding: "4px",
          background: enabled ? color : "#444",
          boxShadow: enabled ? `0 0 12px ${color}` : "none",
          opacity,
          boxSizing: "border-box",
        };

    return h(
      "div",
      { style: { display: "flex", flexDirection: "column", alignItems: "center", gap: "4px" } },
      h(
        "div",
        { style: ringStyle },
        h("div", {
          style: {
            width: "100%",
            height: "100%",
            borderRadius: "50%",
            background: "#1b1f26",
          },
        })
      ),
      h(
        "span",
        { style: { fontSize: "11px", color: "#b8bcbf" } },
        label
      )
    );
  };

  return h(
    "div",
    {
      style: {
        display: "flex",
        justifyContent: "space-around",
        alignItems: "center",
        padding: "8px 0 4px 0",
        width: "100%",
      },
    },
    makeRing(isDual ? `Left ${rgbToHex(settings.color1)}` : "Left Stick", leftColor),
    makeRing(isDual ? `Right ${rgbToHex(settings.color2)}` : "Right Stick", rightColor)
  );
}

function ColorSliders({ title, color, onChange, disabled }) {
  const [r, g, b] = color;
  const setChannel = (idx, val) => {
    const next = [r, g, b];
    next[idx] = val;
    onChange(next);
  };

  return h(
    React.Fragment,
    null,
    h(
      PanelSectionRow,
      null,
      h(
        Field,
        { label: title },
        h(
          "div",
          { style: { display: "flex", alignItems: "center", gap: "8px" } },
          h("span", {
            style: {
              display: "inline-block",
              width: "16px",
              height: "16px",
              borderRadius: "50%",
              backgroundColor: rgbCss(color),
              border: "1px solid rgba(255,255,255,0.35)",
            },
          }),
          h("span", { style: { fontSize: "12px", fontFamily: "monospace" } }, rgbToHex(color))
        )
      )
    ),
    h(
      PanelSectionRow,
      null,
      h(SliderField, {
        label: "Red",
        value: r,
        min: 0,
        max: 255,
        step: 5,
        showValue: true,
        disabled,
        onChange: (v) => setChannel(0, v),
      })
    ),
    h(
      PanelSectionRow,
      null,
      h(SliderField, {
        label: "Green",
        value: g,
        min: 0,
        max: 255,
        step: 5,
        showValue: true,
        disabled,
        onChange: (v) => setChannel(1, v),
      })
    ),
    h(
      PanelSectionRow,
      null,
      h(SliderField, {
        label: "Blue",
        value: b,
        min: 0,
        max: 255,
        step: 5,
        showValue: true,
        disabled,
        onChange: (v) => setChannel(2, v),
      })
    )
  );
}

function PresetDot({ swatch, swatch2 }) {
  if (swatch === "rainbow") {
    return h("span", {
      style: {
        display: "inline-block",
        width: "12px",
        height: "12px",
        borderRadius: "50%",
        background: "conic-gradient(#ff2040, #ffaa00, #00ff40, #00d8ff, #8020ff, #ff2040)",
        marginRight: "8px",
        verticalAlign: "middle",
      },
    });
  }
  if (swatch2) {
    return h("span", {
      style: {
        display: "inline-block",
        width: "12px",
        height: "12px",
        borderRadius: "50%",
        background: `linear-gradient(90deg, ${swatch} 50%, ${swatch2} 50%)`,
        border: "1px solid rgba(255,255,255,0.3)",
        marginRight: "8px",
        verticalAlign: "middle",
      },
    });
  }
  return h("span", {
    style: {
      display: "inline-block",
      width: "12px",
      height: "12px",
      borderRadius: "50%",
      backgroundColor: swatch,
      border: "1px solid rgba(255,255,255,0.3)",
      marginRight: "8px",
      verticalAlign: "middle",
    },
  });
}

function Content() {
  const isQamVisible = useQuickAccessVisible();
  const [state, setStateRaw] = useState(cachedState);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const pendingPatchRef = useRef(null);
  const timerRef = useRef(null);

  const setState = useCallback((next) => {
    cachedState = next;
    setStateRaw(next);
  }, []);

  const refresh = useCallback(async () => {
    try {
      const res = await rpcGetState();
      if (res && res.settings) {
        setState(res);
      }
      setError(res && !res.ok ? res.error || "Failed to load state" : res?.error || "");
    } catch (e) {
      setError(String(e));
    }
  }, [setState]);

  useEffect(() => {
    if (isQamVisible) {
      refresh();
    }
  }, [isQamVisible, refresh]);

  useEffect(() => {
    return () => {
      if (timerRef.current) {
        clearTimeout(timerRef.current);
        timerRef.current = null;
      }
      const pending = pendingPatchRef.current;
      pendingPatchRef.current = null;
      if (pending) {
        rpcApplySettings(pending).catch(() => {});
      }
    };
  }, []);

  const sendPatchNow = useCallback(
    async (patch) => {
      try {
        const res = await rpcApplySettings(patch);
        if (res && res.settings) {
          setState(res);
        }
        if (res && !res.ok) {
          setError(res.error || "Failed to update LEDs");
        } else {
          setError("");
        }
      } catch (e) {
        setError(String(e));
      }
    },
    [setState]
  );

  // Optimistically update local state and coalesce rapid slider changes (50ms).
  const updateSettings = useCallback(
    (patch, immediate = false) => {
      if (cachedState && cachedState.settings) {
        const optimistic = {
          ...cachedState,
          settings: { ...cachedState.settings, ...patch },
        };
        setState(optimistic);
      }

      if (immediate) {
        if (timerRef.current) {
          clearTimeout(timerRef.current);
          timerRef.current = null;
        }
        const merged = { ...(pendingPatchRef.current || {}), ...patch };
        pendingPatchRef.current = null;
        sendPatchNow(merged);
        return;
      }

      pendingPatchRef.current = { ...(pendingPatchRef.current || {}), ...patch };
      if (!timerRef.current) {
        timerRef.current = setTimeout(() => {
          timerRef.current = null;
          const payload = pendingPatchRef.current;
          pendingPatchRef.current = null;
          if (payload) sendPatchNow(payload);
        }, 50);
      }
    },
    [sendPatchNow, setState]
  );

  const onPreset = async (presetId) => {
    setBusy(true);
    try {
      const res = await rpcApplyPreset(presetId);
      if (res && res.settings) setState(res);
      if (res && !res.ok) {
        setError(res.error || "Failed to apply preset");
        showToast(PLUGIN_NAME, res.error || "Failed to apply preset");
      } else {
        setError("");
      }
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  };

  const onReapply = async () => {
    setBusy(true);
    try {
      const res = await rpcReapply();
      if (res && res.settings) setState(res);
      if (res && res.ok) {
        setError("");
        showToast(PLUGIN_NAME, "Thumbstick LEDs refreshed");
      } else {
        const msg = (res && res.error) || "Could not refresh LEDs";
        setError(msg);
        showToast(PLUGIN_NAME, msg);
      }
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  };

  if (!state || !state.settings) {
    return h(
      PanelSection,
      { title: "Thumbstick RGB" },
      h(
        PanelSectionRow,
        null,
        h("div", { style: { fontSize: "13px", color: "#b8bcbf" } }, error || "Connecting to Ally RGB...")
      )
    );
  }

  const { settings, device, presets = [] } = state;
  const mode = settings.mode;
  const disabled = !settings.enabled;
  const needsPrimaryColor =
    mode === "solid" ||
    mode === "dual" ||
    mode === "aura_static" ||
    mode === "aura_breathe" ||
    mode === "aura_pulse" ||
    mode === "aura_strobe";
  const needsSecondaryColor = mode === "dual" || mode === "aura_breathe";
  const needsSpeed =
    mode === "aura_breathe" ||
    mode === "aura_color_cycle" ||
    mode === "aura_rainbow" ||
    mode === "aura_pulse" ||
    mode === "aura_strobe";
  const needsDirection = mode === "aura_rainbow";

  const deviceSummary = device && device.ready
    ? `${device.lamparray ? `LampArray (${device.lamp_count})` : "No LampArray"} · ${
        device.asus_hid ? "Aura HID" : "No Aura"
      }`
    : "ROG Ally HID not detected";

  return h(
    React.Fragment,
    null,
    h(
      PanelSection,
      { title: "Thumbstick RGB" },
      h(PanelSectionRow, null, h(RingPreview, { settings })),
      error
        ? h(
            PanelSectionRow,
            null,
            h(
              "div",
              { style: { color: "#ff6b6b", fontSize: "12px", paddingBottom: "4px" } },
              error
            )
          )
        : null,
      h(
        PanelSectionRow,
        null,
        h(ToggleField, {
          label: "Enable RGB Rings",
          description: deviceSummary,
          checked: settings.enabled,
          onChange: (val) => updateSettings({ enabled: val }, true),
        })
      ),
      h(
        PanelSectionRow,
        null,
        h(SliderField, {
          label: "Brightness",
          value: settings.brightness,
          min: 0,
          max: 100,
          step: 5,
          showValue: true,
          valueSuffix: "%",
          disabled,
          onChange: (val) => updateSettings({ brightness: val }),
        })
      ),
      h(
        PanelSectionRow,
        null,
        h(DropdownItem, {
          label: "Lighting Mode",
          rgOptions: MODE_OPTIONS,
          selectedOption: mode,
          disabled,
          onChange: (opt) => updateSettings({ mode: opt.data }, true),
        })
      ),
      needsSpeed
        ? h(
            PanelSectionRow,
            null,
            h(DropdownItem, {
              label: "Animation Speed",
              rgOptions: SPEED_OPTIONS,
              selectedOption: settings.speed,
              disabled,
              onChange: (opt) => updateSettings({ speed: opt.data }, true),
            })
          )
        : null,
      needsDirection
        ? h(
            PanelSectionRow,
            null,
            h(ToggleField, {
              label: "Reverse Direction",
              checked: settings.direction === 1,
              disabled,
              onChange: (val) => updateSettings({ direction: val ? 1 : 0 }, true),
            })
          )
        : null
    ),

    needsPrimaryColor
      ? h(
          PanelSection,
          { title: mode === "dual" ? "Stick Colors" : "Color" },
          h(ColorSliders, {
            title:
              mode === "dual"
                ? "Left Stick"
                : mode === "aura_breathe"
                ? "Primary Color"
                : "Ring Color",
            color: settings.color1,
            disabled,
            onChange: (rgb) => updateSettings({ color1: rgb }),
          }),
          needsSecondaryColor
            ? h(ColorSliders, {
                title: mode === "dual" ? "Right Stick" : "Secondary Color",
                color: settings.color2,
                disabled,
                onChange: (rgb) => updateSettings({ color2: rgb }),
              })
            : null,
          mode === "dual"
            ? h(
                PanelSectionRow,
                null,
                h(
                  ButtonItem,
                  {
                    layout: "below",
                    disabled,
                    onClick: () =>
                      updateSettings({ color1: settings.color2, color2: settings.color1 }, true),
                  },
                  "Swap Left / Right Colors"
                )
              )
            : null
        )
      : null,

    h(
      PanelSection,
      { title: "Presets" },
      presets.map((p) =>
        h(
          PanelSectionRow,
          { key: p.id },
          h(
            ButtonItem,
            {
              layout: "below",
              disabled: busy,
              onClick: () => onPreset(p.id),
            },
            h(PresetDot, { swatch: p.swatch, swatch2: p.swatch2 }),
            p.label
          )
        )
      )
    ),

    h(
      PanelSection,
      { title: "Hardware & Power" },
      h(
        PanelSectionRow,
        null,
        h(ToggleField, {
          label: "Sleep Ring Animation",
          description: "Pulse thumbstick rings while suspended",
          checked: settings.sleep_animation,
          onChange: (val) => updateSettings({ sleep_animation: val }, true),
        })
      ),
      h(
        PanelSectionRow,
        null,
        h(
          ButtonItem,
          {
            layout: "below",
            disabled: busy,
            onClick: onReapply,
          },
          "Wake / Re-apply LEDs"
        )
      )
    )
  );
}

export default function () {
  // Optional secondary resume hook from Steam Client (backend also detects
  // suspend/resume directly via CLOCK_BOOTTIME - CLOCK_MONOTONIC).
  let resumeSub = null;
  try {
    if (
      typeof SteamClient !== "undefined" &&
      SteamClient &&
      SteamClient.System &&
      typeof SteamClient.System.RegisterForOnResumeFromSuspend === "function"
    ) {
      resumeSub = SteamClient.System.RegisterForOnResumeFromSuspend(() => {
        rpcOnResume().catch(() => {});
      });
    }
  } catch (_) {}

  return {
    name: PLUGIN_NAME,
    titleView: h("div", { style: { flex: 0.9 } }, PLUGIN_NAME),
    content: h(Content, null),
    icon: h(RingIcon, null),
    onDismount() {
      try {
        if (typeof resumeSub === "function") resumeSub();
        else if (resumeSub && typeof resumeSub.unregister === "function") resumeSub.unregister();
      } catch (_) {}
      resumeSub = null;
    },
  };
}
