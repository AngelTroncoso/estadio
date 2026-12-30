"""Módulo de visualización 3D interactiva del Estadio Santiago Bernabéu.

Genera un documento HTML completamente autónomo con Three.js + OrbitControls
(vía CDN jsDelivr) y texturas procedurales en CanvasTexture, listo para
incrustarse en Streamlit mediante ``streamlit.components.v1.html``.

Características principales (v3 — Digital Twin 2026):
- Capas de analítica espacial 3D sobre césped/hipogeo: Mapa de calor (xG / Presión),
  Red de pases táctica y Mapa térmico UV (Hipogeo).
- Tone mapping ACES Filmic calibrado por iluminación, sky dome con estrellas nocturnas
  y sistema de partículas atmosféricas 3D (THREE.Points).
- HUD de Gemelo Digital con contador FPS real, progreso % instantáneo, mini-indicador
  de las 6 bandejas y cotas/etiquetas 3D proyectadas con toggle en vivo.
- Cinemática de partido (22 jugadores estilizados y balón en movimiento en modo Fútbol)
  y show de drones luminosos (InstancedMesh) en modo Concierto.
- Materiales PBR avanzados (roughnessMap/bumpMap procedurales en césped, metal y hormigón)
  y sprites de halo luminoso (AdditiveBlending) en reflectores y videomarcador 360°.
- Entorno urbano del Paseo de la Castellana, reflejos PMREMGenerator, graderío vivo,
  detalle FIFA/Concierto premium e hipogeo mecánico de 6 niveles ultradetallado.
"""

from __future__ import annotations

import json
from typing import Dict, List, Optional

# ---------------------------------------------------------------------------
# Constantes públicas del contrato con app.py
# ---------------------------------------------------------------------------
SCENARIO_FOOTBALL = "Fútbol (Césped activo)"
SCENARIO_CONCERT = "Concierto (Escenario + Pista oculta)"
SCENARIO_ENGINEERING = "Ingeniería (Corte transversal)"

LIGHTING_DAY = "Día"
LIGHTING_SUNSET = "Atardecer"
LIGHTING_NIGHT = "Noche"

CAMERA_AERIAL = "Aérea"
CAMERA_PITCH = "A ras de césped"
CAMERA_HYPOGEUM = "Corte del hipogeo (6 niveles)"
CAMERA_TOP = "Cenital"
CAMERA_CITY = "Plaza / Ciudad"

# Capas de analítica espacial (Digital Twin 2026)
OVERLAY_NONE = "Ninguno"
OVERLAY_HEATMAP = "Mapa de calor (xG / Presión)"
OVERLAY_PASSING = "Red de pases táctica"
OVERLAY_UV = "Mapa térmico UV (Hipogeo)"
ANALYTICS_OVERLAYS = (
    OVERLAY_NONE,
    OVERLAY_HEATMAP,
    OVERLAY_PASSING,
    OVERLAY_UV,
)

# Parámetros compartidos entre Python y JavaScript para la curva mecánica
# secuencial de las 6 bandejas del hipogeo.
_NUM_TRAYS = 6
_TRAY_WINDOW_PCT = 26.0
_TRAY_STEP_PCT = (100.0 - _TRAY_WINDOW_PCT) / (_NUM_TRAYS - 1)  # 14.8 %
_DEEPEST_LEVEL_M = 27.5
_LEVEL_SPACING_M = 4.2


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, float(value)))


def _smoothstep(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def compute_tray_states(hypogeum_progress: float) -> List[Dict[str, object]]:
    """Calcula el estado mecánico exacto de las 6 bandejas del hipogeo.

    Utiliza la misma curva secuencial escalonada (ventana de 26%, paso de 14.8%
    y suavizado ``smoothstep``) que la animación WebGL de Three.js.

    Args:
        hypogeum_progress: Progreso global de ocultamiento del césped (0.0 a 100.0).

    Returns:
        Lista de 6 diccionarios con las claves:
        ``id``, ``name``, ``status``, ``progress``, ``depth_m`` y ``uv_active``.
    """
    p = _clamp(hypogeum_progress, 0.0, 100.0)
    states: List[Dict[str, object]] = []

    for idx in range(_NUM_TRAYS):
        start = idx * _TRAY_STEP_PCT
        raw = (p - start) / _TRAY_WINDOW_PCT
        clamped_raw = max(0.0, min(1.0, raw))
        eased = _smoothstep(clamped_raw)

        # La Bandeja 1 desciende primero hasta el nivel más profundo (-27.5 m)
        # y la Bandeja 6 ocupa el nivel superior subterráneo (-6.5 m).
        target_depth_m = _DEEPEST_LEVEL_M - idx * _LEVEL_SPACING_M
        depth_m = round(-target_depth_m * eased, 2)
        if abs(depth_m) < 0.01:
            depth_m = 0.0

        if clamped_raw <= 0.0001:
            status = "EN SUPERFICIE"
            uv_active = False
        elif clamped_raw >= 0.9999:
            status = "EN HIPOGEO"
            uv_active = True
        else:
            status = "EN TRÁNSITO"
            uv_active = eased >= 0.65

        states.append(
            {
                "id": idx + 1,
                "name": f"Bandeja {idx + 1}",
                "status": status,
                "progress": round(eased * 100.0, 1),
                "depth_m": depth_m,
                "uv_active": uv_active,
            }
        )

    return states


def _safe_json_for_script(data: dict) -> str:
    """Serializa un dict a JSON seguro para incrustar dentro de ``<script>``."""
    return (
        json.dumps(data, ensure_ascii=False)
        .replace("</", "<\\/")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def build_stadium_html(
    scenario: str = SCENARIO_FOOTBALL,
    hypogeum_progress: float = 0.0,
    roof_open: float = 100.0,
    facade_opacity: float = 100.0,
    lighting: str = LIGHTING_NIGHT,
    camera_preset: str = CAMERA_AERIAL,
    height_px: int = 700,
    show_concert_stage: Optional[bool] = None,
    analytics_overlay: str = OVERLAY_NONE,
    show_annotations: bool = False,
) -> str:
    """Construye el HTML completo e independiente del visor 3D del Bernabéu."""
    safe_height = max(360, int(height_px))
    if show_concert_stage is None:
        stage_visible = scenario == SCENARIO_CONCERT
    else:
        stage_visible = bool(show_concert_stage)

    overlay_value = str(analytics_overlay) if analytics_overlay in ANALYTICS_OVERLAYS else OVERLAY_NONE

    config = {
        "scenario": str(scenario),
        "hypogeumProgress": _clamp(hypogeum_progress, 0.0, 100.0),
        "roofOpen": _clamp(roof_open, 0.0, 100.0),
        "facadeOpacity": _clamp(facade_opacity, 0.0, 100.0),
        "lighting": str(lighting),
        "cameraPreset": str(camera_preset),
        "showConcertStage": stage_visible,
        "analyticsOverlay": overlay_value,
        "showAnnotations": bool(show_annotations),
        "trayWindowPct": _TRAY_WINDOW_PCT,
        "trayStepPct": _TRAY_STEP_PCT,
        "deepestLevelM": _DEEPEST_LEVEL_M,
        "levelSpacingM": _LEVEL_SPACING_M,
        "constants": {
            "SCENARIO_FOOTBALL": SCENARIO_FOOTBALL,
            "SCENARIO_CONCERT": SCENARIO_CONCERT,
            "SCENARIO_ENGINEERING": SCENARIO_ENGINEERING,
            "LIGHTING_DAY": LIGHTING_DAY,
            "LIGHTING_SUNSET": LIGHTING_SUNSET,
            "LIGHTING_NIGHT": LIGHTING_NIGHT,
            "CAMERA_AERIAL": CAMERA_AERIAL,
            "CAMERA_PITCH": CAMERA_PITCH,
            "CAMERA_HYPOGEUM": CAMERA_HYPOGEUM,
            "CAMERA_TOP": CAMERA_TOP,
            "CAMERA_CITY": CAMERA_CITY,
            "OVERLAY_NONE": OVERLAY_NONE,
            "OVERLAY_HEATMAP": OVERLAY_HEATMAP,
            "OVERLAY_PASSING": OVERLAY_PASSING,
            "OVERLAY_UV": OVERLAY_UV,
        },
    }
    config_json = _safe_json_for_script(config)

    html = _HTML_TEMPLATE.replace("__CONFIG_JSON__", config_json).replace(
        "__VIEWPORT_HEIGHT__", str(safe_height)
    )
    return html


# ---------------------------------------------------------------------------
# Plantilla HTML / CSS / JS (Three.js 0.128.0 + OrbitControls)
# ---------------------------------------------------------------------------
_HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Estadio Santiago Bernabéu 3D</title>
<style>
  *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
  html, body {
    width: 100%;
    height: 100%;
    overflow: hidden;
    background: #060b16;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
    color: #e8eefc;
    user-select: none;
  }
  #scene-root {
    position: relative;
    width: 100%;
    height: __VIEWPORT_HEIGHT__px;
    min-height: 360px;
    overflow: hidden;
    border-radius: 14px;
    border: 1px solid rgba(180, 205, 255, 0.16);
    background: #070d1b;
  }
  #canvas-container {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
  }
  canvas { display: block; width: 100%; height: 100%; outline: none; }

  /* Etiquetas / cotas 3D proyectadas */
  #annotations-layer {
    position: absolute;
    inset: 0;
    pointer-events: none;
    overflow: hidden;
    z-index: 8;
  }
  .anno-label {
    position: absolute;
    transform: translate(-50%, -100%);
    padding: 3px 8px;
    border-radius: 6px;
    background: rgba(7, 14, 29, 0.80);
    border: 1px solid rgba(147, 197, 253, 0.45);
    color: #f1f5f9;
    font-size: 10.5px;
    font-weight: 600;
    letter-spacing: 0.02em;
    white-space: nowrap;
    backdrop-filter: blur(6px);
    -webkit-backdrop-filter: blur(6px);
    box-shadow: 0 4px 12px rgba(0, 0, 0, 0.4);
  }
  .anno-label::after {
    content: "";
    position: absolute;
    left: 50%;
    bottom: -5px;
    width: 5px;
    height: 5px;
    border-radius: 999px;
    transform: translateX(-50%);
    background: #38bdf8;
    box-shadow: 0 0 8px #38bdf8;
  }
  .anno-label.uv::after { background: #e879f9; box-shadow: 0 0 8px #e879f9; }
  .anno-label.gold::after { background: #fbbf24; box-shadow: 0 0 8px #fbbf24; }

  .hud-top {
    position: absolute;
    top: 12px;
    left: 12px;
    right: 12px;
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    flex-wrap: wrap;
    gap: 8px;
    pointer-events: none;
    z-index: 10;
  }
  .hud-pill {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    padding: 6px 11px;
    border-radius: 10px;
    background: rgba(8, 15, 32, 0.74);
    border: 1px solid rgba(186, 210, 255, 0.22);
    backdrop-filter: blur(10px);
    -webkit-backdrop-filter: blur(10px);
    box-shadow: 0 6px 20px rgba(0, 0, 0, 0.35);
    font-size: 11.5px;
    line-height: 1.25;
    letter-spacing: 0.01em;
  }
  .hud-dot {
    width: 8px;
    height: 8px;
    border-radius: 999px;
    background: #38bdf8;
    box-shadow: 0 0 10px #38bdf8;
    flex-shrink: 0;
  }
  .hud-dot.concert { background: #f43f5e; box-shadow: 0 0 10px #f43f5e; }
  .hud-dot.engineering { background: #c084fc; box-shadow: 0 0 10px #c084fc; }
  .hud-title { font-weight: 700; color: #f8fafc; }
  .hud-sep { color: rgba(203, 213, 225, 0.45); }
  .hud-meta { color: #cbd5e1; font-weight: 500; }

  .hud-stats {
    display: inline-flex;
    align-items: center;
    gap: 9px;
    font-variant-numeric: tabular-nums;
  }
  .hud-stat strong { color: #fde68a; font-weight: 700; }
  .hud-fps { color: #86efac; font-weight: 700; }

  .tray-mini-strip {
    display: inline-flex;
    align-items: center;
    gap: 3px;
    margin-left: 2px;
  }
  .tray-mini-dot {
    width: 7px;
    height: 7px;
    border-radius: 2px;
    background: #22c55e;
    box-shadow: 0 0 4px rgba(34, 197, 94, 0.6);
    transition: background 0.15s ease;
  }

  .hud-bottom {
    position: absolute;
    bottom: 12px;
    left: 12px;
    right: 12px;
    display: flex;
    justify-content: space-between;
    align-items: flex-end;
    flex-wrap: wrap;
    gap: 8px;
    pointer-events: none;
    z-index: 10;
  }
  .hud-controls {
    display: inline-flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 6px;
    pointer-events: auto;
  }
  .hud-btn {
    appearance: none;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    gap: 5px;
    padding: 6px 10px;
    border-radius: 8px;
    background: rgba(10, 19, 38, 0.80);
    border: 1px solid rgba(186, 210, 255, 0.26);
    color: #e2e8f0;
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.01em;
    backdrop-filter: blur(8px);
    -webkit-backdrop-filter: blur(8px);
    transition: background 0.16s ease, border-color 0.16s ease, transform 0.1s ease;
  }
  .hud-btn:hover {
    background: rgba(30, 58, 110, 0.90);
    border-color: rgba(147, 197, 253, 0.58);
  }
  .hud-btn:active { transform: scale(0.97); }
  .hud-btn.active {
    background: rgba(56, 189, 248, 0.25);
    border-color: #38bdf8;
    color: #f8fafc;
    box-shadow: 0 0 12px rgba(56, 189, 248, 0.28);
  }
  .hud-btn.active-purple {
    background: rgba(192, 132, 252, 0.28);
    border-color: #c084fc;
    color: #faf5ff;
    box-shadow: 0 0 12px rgba(192, 132, 252, 0.32);
  }
  .hud-btn.active-gold {
    background: rgba(250, 204, 21, 0.24);
    border-color: #fbbf24;
    color: #fef9c3;
    box-shadow: 0 0 12px rgba(250, 204, 21, 0.30);
  }
  .hud-match-pill {
    display: none;
    align-items: center;
    gap: 7px;
    padding: 5px 10px;
    border-radius: 9px;
    background: rgba(8, 22, 48, 0.84);
    border: 1px solid rgba(251, 191, 36, 0.45);
    color: #f8fafc;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.02em;
    font-variant-numeric: tabular-nums;
    backdrop-filter: blur(8px);
  }
  .hud-match-pill.visible { display: inline-flex; }
  .hud-match-pill.goal {
    background: rgba(180, 83, 9, 0.90);
    border-color: #fde047;
    box-shadow: 0 0 18px rgba(250, 204, 21, 0.55);
  }
  .hud-match-ev {
    color: #fde047;
    font-size: 10px;
    letter-spacing: 0.06em;
    text-transform: uppercase;
  }
  .hud-hint {
    padding: 5px 10px;
    border-radius: 8px;
    background: rgba(8, 15, 32, 0.62);
    border: 1px solid rgba(186, 210, 255, 0.15);
    backdrop-filter: blur(8px);
    font-size: 11px;
    color: rgba(226, 232, 240, 0.85);
  }
  .hud-legend {
    display: inline-flex;
    align-items: center;
    gap: 9px;
    padding: 5px 10px;
    border-radius: 8px;
    background: rgba(8, 15, 32, 0.62);
    border: 1px solid rgba(186, 210, 255, 0.15);
    backdrop-filter: blur(8px);
    font-size: 11px;
    color: rgba(226, 232, 240, 0.88);
  }
  .swatch {
    display: inline-block;
    width: 8px;
    height: 8px;
    border-radius: 2px;
    margin-right: 4px;
    vertical-align: middle;
  }

  #fallback-notice {
    display: none;
    position: absolute;
    inset: 0;
    align-items: center;
    justify-content: center;
    text-align: center;
    padding: 28px;
    background: radial-gradient(circle at center, #13213e 0%, #070d1b 100%);
    color: #e2e8f0;
    z-index: 50;
  }
  #fallback-notice .box {
    max-width: 480px;
    padding: 24px 28px;
    border-radius: 14px;
    border: 1px solid rgba(148, 163, 184, 0.25);
    background: rgba(15, 23, 42, 0.85);
  }
  #fallback-notice h3 { font-size: 17px; margin-bottom: 10px; color: #f8fafc; }
  #fallback-notice p { font-size: 13px; line-height: 1.5; color: #cbd5e1; }
</style>
</head>
<body>
<div id="scene-root">
  <div id="canvas-container"></div>
  <div id="annotations-layer"></div>

  <div class="hud-top">
    <div class="hud-pill">
      <span class="hud-dot" id="hud-dot"></span>
      <span class="hud-title" id="hud-scenario">Fútbol</span>
      <span class="hud-sep">|</span>
      <span class="hud-meta" id="hud-camera">Aérea</span>
      <span class="hud-sep">|</span>
      <span class="hud-meta" id="hud-lighting">Noche</span>
      <span class="tray-mini-strip" id="tray-mini-strip" title="Estado en vivo B1–B6">
        <span class="tray-mini-dot" id="tdot-0"></span>
        <span class="tray-mini-dot" id="tdot-1"></span>
        <span class="tray-mini-dot" id="tdot-2"></span>
        <span class="tray-mini-dot" id="tdot-3"></span>
        <span class="tray-mini-dot" id="tdot-4"></span>
        <span class="tray-mini-dot" id="tdot-5"></span>
      </span>
    </div>
    <div class="hud-pill hud-stats">
      <span class="hud-stat">Hipogeo <strong id="hud-hypo">0%</strong></span>
      <span class="hud-sep">·</span>
      <span class="hud-stat">Techo <strong id="hud-roof">100%</strong></span>
      <span class="hud-sep">·</span>
      <span class="hud-stat">Fachada <strong id="hud-facade">100%</strong></span>
      <span class="hud-sep">·</span>
      <span class="hud-fps" id="hud-fps">60 FPS</span>
    </div>
  </div>

  <div class="hud-bottom">
    <div class="hud-controls">
      <button type="button" class="hud-btn" id="btn-orbit" title="Activar o desactivar giro automático">⟳ Auto-órbita</button>
      <button type="button" class="hud-btn" id="btn-hypo-play" title="Animar el hipogeo de 0% a 100% en vivo">▶ Animar hipogeo</button>
      <button type="button" class="hud-btn" id="btn-annotations" title="Mostrar u ocultar cotas y etiquetas 3D">⌖ Cotas 3D</button>
      <button type="button" class="hud-btn" id="btn-follow-ball" style="display:none;" title="Seguir la pelota y la jugada en vivo">⚽ Seguir balón</button>
      <button type="button" class="hud-btn" id="btn-reset-cam" title="Volver al encuadre recomendado">⌂ Reiniciar cámara</button>
    </div>
    <div class="hud-match-pill" id="hud-match-pill">
      <span id="hud-score">RMA 2 - 0 RIV</span>
      <span class="hud-sep">|</span>
      <span class="hud-match-ev" id="hud-match-ev">EN JUEGO</span>
    </div>
    <div class="hud-hint">Arrastrar: Rotar · Rueda: Zoom · Clic der.: Desplazar</div>
    <div class="hud-legend" id="hud-legend">
      <span><i class="swatch" style="background:#22c55e"></i>Césped</span>
      <span><i class="swatch" style="background:#c026d3"></i>UV Hipogeo</span>
      <span><i class="swatch" style="background:#f59e0b"></i>VIP / LED</span>
    </div>
  </div>

  <div id="fallback-notice">
    <div class="box">
      <h3>Visor 3D no disponible sin conexión</h3>
      <p id="fallback-msg">No se pudo cargar Three.js desde la CDN (jsDelivr) o WebGL no está habilitado en este navegador.</p>
    </div>
  </div>
</div>

<script src="https://cdn.jsdelivr.net/npm/three@0.128.0/build/three.min.js" crossorigin="anonymous"></script>
<script src="https://cdn.jsdelivr.net/npm/three@0.128.0/examples/js/controls/OrbitControls.js" crossorigin="anonymous"></script>
<script>
(function () {
  "use strict";

  const CONFIG = __CONFIG_JSON__;
  const C = CONFIG.constants;

  // Estado interactivo en vivo dentro del visor
  let liveHypoPct = CONFIG.hypogeumProgress;
  let hypoAnimating = false;
  let hypoDirection = liveHypoPct >= 99.5 ? -1 : 1;
  let annotationsVisible = Boolean(CONFIG.showAnnotations);
  let camTransition = null;

  // Referencias HUD
  const scenarioEl = document.getElementById("hud-scenario");
  const cameraEl = document.getElementById("hud-camera");
  const lightingEl = document.getElementById("hud-lighting");
  const hypoEl = document.getElementById("hud-hypo");
  const roofEl = document.getElementById("hud-roof");
  const facadeEl = document.getElementById("hud-facade");
  const fpsEl = document.getElementById("hud-fps");
  const dotEl = document.getElementById("hud-dot");
  const btnOrbit = document.getElementById("btn-orbit");
  const btnHypoPlay = document.getElementById("btn-hypo-play");
  const btnAnnotations = document.getElementById("btn-annotations");
  const btnFollowBall = document.getElementById("btn-follow-ball");
  const btnResetCam = document.getElementById("btn-reset-cam");
  const hudMatchPill = document.getElementById("hud-match-pill");
  const hudScoreEl = document.getElementById("hud-score");
  const hudMatchEvEl = document.getElementById("hud-match-ev");
  const annotationsLayer = document.getElementById("annotations-layer");
  let followBall = false;
  const miniDots = [0, 1, 2, 3, 4, 5].map(i => document.getElementById("tdot-" + i));

  scenarioEl.textContent = CONFIG.scenario.split(" (")[0];
  cameraEl.textContent = CONFIG.cameraPreset;
  lightingEl.textContent = CONFIG.lighting;
  hypoEl.textContent = Math.round(liveHypoPct) + "%";
  roofEl.textContent = Math.round(CONFIG.roofOpen) + "%";
  facadeEl.textContent = Math.round(CONFIG.facadeOpacity) + "%";
  if (CONFIG.scenario === C.SCENARIO_CONCERT) dotEl.classList.add("concert");
  if (CONFIG.scenario === C.SCENARIO_ENGINEERING) dotEl.classList.add("engineering");
  if (annotationsVisible) btnAnnotations.classList.add("active");

  function showFallback(message) {
    const notice = document.getElementById("fallback-notice");
    const msgEl = document.getElementById("fallback-msg");
    if (msgEl && message) msgEl.textContent = message;
    if (notice) notice.style.display = "flex";
  }

  if (typeof THREE === "undefined" || typeof THREE.OrbitControls === "undefined") {
    showFallback("No se pudo cargar Three.js o OrbitControls desde la CDN. Verifica tu conexión a internet.");
    return;
  }

  const root = document.getElementById("scene-root");
  const container = document.getElementById("canvas-container");

  // -----------------------------------------------------------------------
  // Utilidades matemáticas compartidas con stadium_3d.py
  // -----------------------------------------------------------------------
  function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }
  function smoothstep(t) {
    const x = clamp(t, 0, 1);
    return x * x * (3 - 2 * x);
  }
  function computeTrayProgress(globalPct, idx) {
    const start = idx * CONFIG.trayStepPct;
    const raw = clamp((globalPct - start) / CONFIG.trayWindowPct, 0, 1);
    return { raw: raw, eased: smoothstep(raw) };
  }

  // PRNG determinista
  let rngSeed = 19022026;
  function rand() {
    rngSeed = (rngSeed * 1664525 + 1013904223) >>> 0;
    return rngSeed / 4294967296;
  }

  // -----------------------------------------------------------------------
  // Renderizador WebGL con ACESFilmicToneMapping calibrado por iluminación
  // -----------------------------------------------------------------------
  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({
      antialias: true,
      powerPreference: "high-performance",
      alpha: false
    });
  } catch (err) {
    showFallback("WebGL no está disponible en este dispositivo o iframe.");
    return;
  }

  const initW = Math.max(320, root.clientWidth || window.innerWidth || 960);
  const initH = Math.max(320, root.clientHeight || window.innerHeight || 640);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setSize(initW, initH);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = CONFIG.lighting === C.LIGHTING_DAY ? 1.04 :
                                 (CONFIG.lighting === C.LIGHTING_SUNSET ? 1.12 : 1.18);
  renderer.outputEncoding = THREE.sRGBEncoding;
  container.appendChild(renderer.domElement);

  const scene = new THREE.Scene();

  const camera = new THREE.PerspectiveCamera(42, initW / initH, 0.5, 1150);
  const controls = new THREE.OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;
  controls.dampingFactor = 0.065;
  controls.autoRotate = false;
  controls.autoRotateSpeed = 0.85;
  controls.minDistance = 24;
  controls.maxDistance = 360;
  controls.maxPolarAngle = Math.PI * 0.56;
  controls.minPolarAngle = 0.06;

  controls.addEventListener("start", function () {
    camTransition = null;
    if (followBall) {
      followBall = false;
      if (btnFollowBall) btnFollowBall.classList.remove("active-gold");
    }
  });

  // -----------------------------------------------------------------------
  // Presets de cámara
  // -----------------------------------------------------------------------
  const CAMERA_PRESETS = {};
  CAMERA_PRESETS[C.CAMERA_AERIAL] = {
    pos: new THREE.Vector3(148, 94, 156),
    target: new THREE.Vector3(0, 6, 0)
  };
  CAMERA_PRESETS[C.CAMERA_PITCH] = {
    pos: new THREE.Vector3(-42, 6.2, 22),
    target: new THREE.Vector3(24, 9.5, -6)
  };
  CAMERA_PRESETS[C.CAMERA_HYPOGEUM] = {
    pos: new THREE.Vector3(64, -4, 128),
    target: new THREE.Vector3(0, -14.5, 0)
  };
  CAMERA_PRESETS[C.CAMERA_TOP] = {
    pos: new THREE.Vector3(0.1, 228, 16),
    target: new THREE.Vector3(0, -2, 0)
  };
  CAMERA_PRESETS[C.CAMERA_CITY] = {
    pos: new THREE.Vector3(-196, 36, 128),
    target: new THREE.Vector3(-58, 12, -26)
  };

  const activePreset = CAMERA_PRESETS[CONFIG.cameraPreset] || CAMERA_PRESETS[C.CAMERA_AERIAL];
  camera.position.copy(activePreset.pos);
  controls.target.copy(activePreset.target);
  controls.update();

  const isCutaway = (CONFIG.scenario === C.SCENARIO_ENGINEERING) || (CONFIG.facadeOpacity < 95);
  const facadeAlpha = clamp(CONFIG.facadeOpacity / 100.0, 0, 1);
  if (isCutaway) {
    controls.maxPolarAngle = Math.PI * 0.78;
  }

  // -----------------------------------------------------------------------
  // Texturas procedurales PBR y Analítica Espacial (cero archivos externos)
  // -----------------------------------------------------------------------
  function makeSkyTexture(mode) {
    const c = document.createElement("canvas");
    c.width = 64; c.height = 512;
    const ctx = c.getContext("2d");
    const g = ctx.createLinearGradient(0, 0, 0, c.height);
    if (mode === C.LIGHTING_DAY) {
      g.addColorStop(0.0, "#1d5fa7");
      g.addColorStop(0.38, "#58a1e3");
      g.addColorStop(0.58, "#b8daf5");
      g.addColorStop(0.66, "#e8f2fb");
      g.addColorStop(0.75, "#cfe1f2");
      g.addColorStop(1.0, "#637286");
    } else if (mode === C.LIGHTING_SUNSET) {
      g.addColorStop(0.0, "#161538");
      g.addColorStop(0.28, "#4c2a63");
      g.addColorStop(0.50, "#b5485d");
      g.addColorStop(0.63, "#f08c45");
      g.addColorStop(0.72, "#fcd28a");
      g.addColorStop(0.84, "#3b2740");
      g.addColorStop(1.0, "#1c1826");
    } else {
      g.addColorStop(0.0, "#02050d");
      g.addColorStop(0.42, "#071024");
      g.addColorStop(0.62, "#132952");
      g.addColorStop(0.72, "#1a2f58");
      g.addColorStop(0.85, "#0d172e");
      g.addColorStop(1.0, "#050911");
    }
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, c.width, c.height);
    const tex = new THREE.CanvasTexture(c);
    tex.encoding = THREE.sRGBEncoding;
    return tex;
  }

  function buildProceduralEnvMap(mode) {
    const c = document.createElement("canvas");
    c.width = 512; c.height = 256;
    const ctx = c.getContext("2d");
    const g = ctx.createLinearGradient(0, 0, 0, 256);
    if (mode === C.LIGHTING_DAY) {
      g.addColorStop(0.0, "#2f74c0");
      g.addColorStop(0.40, "#9ad0f8");
      g.addColorStop(0.52, "#ffffff");
      g.addColorStop(0.58, "#d4e0ed");
      g.addColorStop(1.0, "#5c6878");
    } else if (mode === C.LIGHTING_SUNSET) {
      g.addColorStop(0.0, "#25204d");
      g.addColorStop(0.32, "#87406b");
      g.addColorStop(0.49, "#ff9d5c");
      g.addColorStop(0.55, "#ffe0a3");
      g.addColorStop(0.68, "#47314a");
      g.addColorStop(1.0, "#1c1926");
    } else {
      g.addColorStop(0.0, "#060e20");
      g.addColorStop(0.38, "#16305c");
      g.addColorStop(0.49, "#38bdf8");
      g.addColorStop(0.54, "#1e2f54");
      g.addColorStop(0.75, "#0d1629");
      g.addColorStop(1.0, "#040811");
    }
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, 512, 256);

    if (mode === C.LIGHTING_DAY) {
      const rg = ctx.createRadialGradient(340, 68, 4, 340, 68, 65);
      rg.addColorStop(0, "rgba(255,252,235,0.95)");
      rg.addColorStop(1, "rgba(255,252,235,0)");
      ctx.fillStyle = rg;
      ctx.fillRect(0, 0, 512, 256);
    } else if (mode === C.LIGHTING_SUNSET) {
      const rg = ctx.createRadialGradient(380, 122, 6, 380, 122, 95);
      rg.addColorStop(0, "rgba(255,220,150,0.98)");
      rg.addColorStop(1, "rgba(255,140,80,0)");
      ctx.fillStyle = rg;
      ctx.fillRect(0, 0, 512, 256);
    } else {
      const colors = ["rgba(56,189,248,0.85)", "rgba(217,70,239,0.7)", "rgba(251,191,36,0.75)"];
      for (let i = 0; i < 6; i++) {
        const px = 45 + i * 82;
        const rg = ctx.createRadialGradient(px, 124, 2, px, 124, 36);
        rg.addColorStop(0, colors[i % colors.length]);
        rg.addColorStop(1, "rgba(0,0,0,0)");
        ctx.fillStyle = rg;
        ctx.fillRect(px - 40, 84, 80, 80);
      }
    }

    const equirect = new THREE.CanvasTexture(c);
    equirect.mapping = THREE.EquirectangularReflectionMapping;
    equirect.encoding = THREE.sRGBEncoding;

    if (typeof THREE.PMREMGenerator !== "undefined") {
      const pmrem = new THREE.PMREMGenerator(renderer);
      pmrem.compileEquirectangularShader();
      const envRT = pmrem.fromEquirectangular(equirect);
      equirect.dispose();
      pmrem.dispose();
      return envRT.texture;
    }
    return equirect;
  }

  scene.environment = buildProceduralEnvMap(CONFIG.lighting);

  function makeBrushedMetalTexture() {
    const c = document.createElement("canvas");
    c.width = 512; c.height = 64;
    const ctx = c.getContext("2d");
    const grad = ctx.createLinearGradient(0, 0, c.width, 0);
    grad.addColorStop(0, "#cfd8e4");
    grad.addColorStop(0.5, "#f3f7fc");
    grad.addColorStop(1, "#c1ccd9");
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, c.width, c.height);
    for (let y = 0; y < c.height; y += 2) {
      const a = 0.03 + rand() * 0.08;
      ctx.fillStyle = rand() > 0.5 ? `rgba(255,255,255,${a})` : `rgba(65,80,105,${a})`;
      ctx.fillRect(0, y, c.width, 1);
    }
    const tex = new THREE.CanvasTexture(c);
    tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
    tex.repeat.set(3, 1);
    tex.encoding = THREE.sRGBEncoding;
    return tex;
  }

  // PBR: bumpMap/roughnessMap para metal cepillado y hormigón
  function makeNoiseBumpTexture(width, height, horizontalStreak) {
    const c = document.createElement("canvas");
    c.width = width; c.height = height;
    const ctx = c.getContext("2d");
    ctx.fillStyle = "#808080";
    ctx.fillRect(0, 0, width, height);
    const n = horizontalStreak ? 400 : 3200;
    for (let i = 0; i < n; i++) {
      const v = Math.floor(96 + rand() * 64);
      ctx.fillStyle = `rgb(${v},${v},${v})`;
      if (horizontalStreak) {
        ctx.fillRect(0, rand() * height, width, 1 + rand() * 2);
      } else {
        ctx.fillRect(rand() * width, rand() * height, 2 + rand() * 4, 2 + rand() * 4);
      }
    }
    const tex = new THREE.CanvasTexture(c);
    tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
    return tex;
  }

  // PBR: roughnessMap de franjas de corte del césped
  function makeTurfRoughnessCanvas() {
    const W = 512, H = 256;
    const c = document.createElement("canvas");
    c.width = W; c.height = H;
    const ctx = c.getContext("2d");
    const stripes = 18;
    const sw = W / stripes;
    for (let i = 0; i < stripes; i++) {
      ctx.fillStyle = (i % 2 === 0) ? "#dcdcdc" : "#b4b4b4";
      ctx.fillRect(i * sw, 0, sw + 1, H);
    }
    return c;
  }

  // Sprite de halo radial para reflectores y videomarcador
  function makeGlowSpriteTexture(innerColor) {
    const c = document.createElement("canvas");
    c.width = 128; c.height = 128;
    const ctx = c.getContext("2d");
    const g = ctx.createRadialGradient(64, 64, 4, 64, 64, 62);
    g.addColorStop(0.0, innerColor || "rgba(255,255,255,0.95)");
    g.addColorStop(0.32, "rgba(186,230,253,0.45)");
    g.addColorStop(1.0, "rgba(0,0,0,0)");
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, 128, 128);
    const tex = new THREE.CanvasTexture(c);
    tex.encoding = THREE.sRGBEncoding;
    return tex;
  }

  // Mejora 1: Texturas de analítica espacial 3D
  function makeHeatmapTexture() {
    const c = document.createElement("canvas");
    c.width = 1024; c.height = 660;
    const ctx = c.getContext("2d");
    ctx.clearRect(0, 0, c.width, c.height);

    const blobs = [
      { x: 165, y: 330, r: 175, c1: "rgba(239,68,68,0.82)", c2: "rgba(250,204,21,0.42)" },
      { x: 860, y: 330, r: 195, c1: "rgba(239,68,68,0.88)", c2: "rgba(249,115,22,0.45)" },
      { x: 745, y: 175, r: 135, c1: "rgba(250,204,21,0.68)", c2: "rgba(34,211,238,0.28)" },
      { x: 745, y: 485, r: 125, c1: "rgba(250,204,21,0.62)", c2: "rgba(34,211,238,0.26)" },
      { x: 512, y: 330, r: 210, c1: "rgba(34,211,238,0.52)", c2: "rgba(59,130,246,0.22)" },
      { x: 340, y: 220, r: 130, c1: "rgba(16,185,129,0.48)", c2: "rgba(59,130,246,0.16)" },
      { x: 350, y: 440, r: 120, c1: "rgba(16,185,129,0.45)", c2: "rgba(59,130,246,0.14)" }
    ];
    blobs.forEach(b => {
      const g = ctx.createRadialGradient(b.x, b.y, 12, b.x, b.y, b.r);
      g.addColorStop(0.0, b.c1);
      g.addColorStop(0.52, b.c2);
      g.addColorStop(1.0, "rgba(0,0,0,0)");
      ctx.fillStyle = g;
      ctx.fillRect(b.x - b.r, b.y - b.r, b.r * 2, b.r * 2);
    });
    const tex = new THREE.CanvasTexture(c);
    tex.encoding = THREE.sRGBEncoding;
    return tex;
  }

  function makePassingNetworkTexture() {
    const c = document.createElement("canvas");
    c.width = 1024; c.height = 660;
    const ctx = c.getContext("2d");
    ctx.clearRect(0, 0, c.width, c.height);

    const nodes = [
      [115, 330, "1"], [285, 160, "2"], [265, 330, "4"], [285, 500, "3"],
      [485, 145, "8"], [470, 330, "5"], [485, 515, "6"],
      [690, 175, "11"], [710, 330, "10"], [690, 485, "7"], [860, 330, "9"]
    ];
    const links = [
      [0,2,2],[1,4,5],[2,5,7],[3,6,5],[4,7,6],[5,8,8],[6,9,5],[5,4,6],[5,6,6],
      [4,8,7],[6,8,6],[7,10,5],[8,10,8],[9,10,6],[1,5,4],[3,5,4]
    ];
    links.forEach(lk => {
      const a = nodes[lk[0]], b = nodes[lk[1]], w = lk[2];
      const mx = (a[0] + b[0]) * 0.5;
      const my = (a[1] + b[1]) * 0.5 - 24;
      ctx.strokeStyle = w >= 7 ? "rgba(250,204,21,0.85)" : "rgba(56,189,248,0.72)";
      ctx.lineWidth = w * 1.6;
      ctx.beginPath();
      ctx.moveTo(a[0], a[1]);
      ctx.quadraticCurveTo(mx, my, b[0], b[1]);
      ctx.stroke();
    });
    nodes.forEach(nd => {
      ctx.beginPath();
      ctx.arc(nd[0], nd[1], 19, 0, Math.PI * 2);
      ctx.fillStyle = "rgba(15,23,42,0.88)";
      ctx.fill();
      ctx.lineWidth = 4;
      ctx.strokeStyle = "#fde047";
      ctx.stroke();
      ctx.fillStyle = "#f8fafc";
      ctx.font = "bold 18px sans-serif";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(nd[2], nd[0], nd[1]);
    });
    const tex = new THREE.CanvasTexture(c);
    tex.encoding = THREE.sRGBEncoding;
    return tex;
  }

  function makeUvThermalSliceTexture() {
    const c = document.createElement("canvas");
    c.width = 256; c.height = 512;
    const ctx = c.getContext("2d");
    const g = ctx.createLinearGradient(0, 0, 256, 0);
    g.addColorStop(0.0, "rgba(107,33,168,0.68)");
    g.addColorStop(0.28, "rgba(217,70,239,0.82)");
    g.addColorStop(0.5, "rgba(245,158,11,0.85)");
    g.addColorStop(0.72, "rgba(217,70,239,0.82)");
    g.addColorStop(1.0, "rgba(107,33,168,0.68)");
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, 256, 512);
    // Líneas de barras UV emisoras
    ctx.strokeStyle = "rgba(255,240,255,0.55)";
    ctx.lineWidth = 4;
    for (let x = 24; x < 256; x += 52) {
      ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, 512); ctx.stroke();
    }
    const tex = new THREE.CanvasTexture(c);
    tex.encoding = THREE.sRGBEncoding;
    return tex;
  }

  function makeConcreteTexture(repeatX, repeatY, darkVariant) {
    const c = document.createElement("canvas");
    c.width = 512; c.height = 512;
    const ctx = c.getContext("2d");
    ctx.fillStyle = darkVariant ? "#2b3342" : "#7c8594";
    ctx.fillRect(0, 0, 512, 512);
    for (let i = 0; i < 6500; i++) {
      const x = rand() * 512;
      const y = rand() * 512;
      const s = 1 + rand() * 3;
      const light = rand() > 0.5;
      ctx.fillStyle = light
        ? `rgba(220,230,245,${darkVariant ? 0.04 : 0.07})`
        : `rgba(10,16,28,${darkVariant ? 0.09 : 0.08})`;
      ctx.fillRect(x, y, s, s);
    }
    ctx.strokeStyle = darkVariant ? "rgba(15,20,32,0.55)" : "rgba(45,54,68,0.28)";
    ctx.lineWidth = 2;
    for (let p = 0; p <= 512; p += 128) {
      ctx.beginPath(); ctx.moveTo(p, 0); ctx.lineTo(p, 512); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(0, p); ctx.lineTo(512, p); ctx.stroke();
    }
    const tex = new THREE.CanvasTexture(c);
    tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
    tex.repeat.set(repeatX || 4, repeatY || 4);
    tex.encoding = THREE.sRGBEncoding;
    return tex;
  }

  function makePlazaTexture() {
    const c = document.createElement("canvas");
    c.width = 512; c.height = 512;
    const ctx = c.getContext("2d");
    ctx.fillStyle = "#596272";
    ctx.fillRect(0, 0, 512, 512);
    for (let y = 0; y < 512; y += 32) {
      for (let x = 0; x < 512; x += 64) {
        const shade = ((x / 64 + y / 32) % 2 === 0) ? 0.06 : -0.04;
        ctx.fillStyle = shade > 0 ? `rgba(255,255,255,${shade})` : `rgba(15,23,42,${-shade})`;
        ctx.fillRect(x + 1, y + 1, 62, 30);
      }
    }
    ctx.strokeStyle = "rgba(30,41,59,0.35)";
    ctx.lineWidth = 1.5;
    for (let y = 0; y <= 512; y += 32) {
      ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(512, y); ctx.stroke();
    }
    for (let x = 0; x <= 512; x += 64) {
      ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, 512); ctx.stroke();
    }
    const tex = new THREE.CanvasTexture(c);
    tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
    tex.repeat.set(18, 18);
    tex.encoding = THREE.sRGBEncoding;
    return tex;
  }

  function makeParkingLotTexture() {
    const c = document.createElement("canvas");
    c.width = 512; c.height = 512;
    const ctx = c.getContext("2d");
    ctx.fillStyle = CONFIG.lighting === C.LIGHTING_DAY ? "#434c59" : "#1f2633";
    ctx.fillRect(0, 0, 512, 512);
    // Ruido asfáltico sutil
    for (let i = 0; i < 3200; i++) {
      ctx.fillStyle = rand() > 0.5 ? "rgba(255,255,255,0.03)" : "rgba(0,0,0,0.08)";
      ctx.fillRect(rand() * 512, rand() * 512, 2, 2);
    }
    // Dos filas de plazas de estacionamiento con carril central
    ctx.strokeStyle = "rgba(241, 245, 249, 0.85)";
    ctx.lineWidth = 4;
    const bayH = 148;
    for (let bx = 24; bx <= 488; bx += 46.4) {
      ctx.beginPath(); ctx.moveTo(bx, 18); ctx.lineTo(bx, 18 + bayH); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(bx, 512 - 18 - bayH); ctx.lineTo(bx, 512 - 18); ctx.stroke();
    }
    // Plazas PMR (movilidad reducida) en azul
    ctx.fillStyle = "rgba(2, 132, 199, 0.72)";
    ctx.fillRect(28, 22, 38, bayH - 8);
    ctx.fillRect(74, 22, 38, bayH - 8);
    // Línea de borde de carril central y flechas
    ctx.strokeStyle = "rgba(250, 204, 21, 0.65)";
    ctx.setLineDash([18, 16]);
    ctx.beginPath(); ctx.moveTo(20, 256); ctx.lineTo(492, 256); ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle = "rgba(241, 245, 249, 0.58)";
    [130, 380].forEach(ax => {
      ctx.beginPath();
      ctx.moveTo(ax, 256); ctx.lineTo(ax - 22, 242); ctx.lineTo(ax - 22, 270);
      ctx.closePath(); ctx.fill();
    });
    const tex = new THREE.CanvasTexture(c);
    tex.encoding = THREE.sRGBEncoding;
    return tex;
  }

  function makeShopSignTexture(label, bgHex, accentHex, subLabel) {
    const c = document.createElement("canvas");
    c.width = 512; c.height = 112;
    const ctx = c.getContext("2d");
    ctx.fillStyle = bgHex;
    ctx.fillRect(0, 0, 512, 112);
    ctx.fillStyle = accentHex;
    ctx.fillRect(0, 0, 512, 8);
    ctx.fillRect(0, 104, 512, 8);
    ctx.fillStyle = "#f8fafc";
    ctx.font = subLabel ? "bold 36px sans-serif" : "bold 40px sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(label, 256, subLabel ? 42 : 56);
    if (subLabel) {
      ctx.fillStyle = accentHex;
      ctx.font = "bold 20px sans-serif";
      ctx.fillText(subLabel, 256, 80);
    }
    const tex = new THREE.CanvasTexture(c);
    tex.encoding = THREE.sRGBEncoding;
    return tex;
  }

  function makeAwningStripeTexture(c1, c2) {
    const c = document.createElement("canvas");
    c.width = 256; c.height = 64;
    const ctx = c.getContext("2d");
    for (let x = 0; x < 256; x += 32) {
      ctx.fillStyle = ((x / 32) % 2 === 0) ? c1 : c2;
      ctx.fillRect(x, 0, 32, 64);
    }
    const tex = new THREE.CanvasTexture(c);
    tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
    tex.encoding = THREE.sRGBEncoding;
    return tex;
  }

  function makeTotemMapTexture(title, lines, accent) {
    const c = document.createElement("canvas");
    c.width = 256; c.height = 512;
    const ctx = c.getContext("2d");
    ctx.fillStyle = "#0b1428";
    ctx.fillRect(0, 0, 256, 512);
    ctx.fillStyle = accent || "#fbbf24";
    ctx.fillRect(0, 0, 256, 16);
    ctx.fillRect(0, 496, 256, 16);
    ctx.fillStyle = "#f8fafc";
    ctx.font = "bold 26px sans-serif";
    ctx.textAlign = "center";
    ctx.fillText(title, 128, 56);
    // Mini plano esquemático del estadio
    ctx.fillStyle = "#166534";
    ctx.fillRect(58, 86, 140, 88);
    ctx.strokeStyle = "#cbd5e1";
    ctx.lineWidth = 4;
    ctx.beginPath();
    ctx.ellipse(128, 130, 84, 56, 0, 0, Math.PI * 2);
    ctx.stroke();
    ctx.fillStyle = "#ef4444";
    ctx.beginPath(); ctx.arc(46, 130, 7, 0, Math.PI * 2); ctx.fill();
    // Líneas direccionales
    ctx.textAlign = "left";
    ctx.font = "bold 21px sans-serif";
    (lines || []).forEach((ln, idx) => {
      const y = 232 + idx * 52;
      ctx.fillStyle = idx % 2 === 0 ? "rgba(30,58,138,0.55)" : "rgba(15,23,42,0.7)";
      ctx.fillRect(16, y - 22, 224, 42);
      ctx.fillStyle = idx === 0 ? "#fde047" : "#e2e8f0";
      ctx.fillText(ln, 26, y + 6);
    });
    const tex = new THREE.CanvasTexture(c);
    tex.encoding = THREE.sRGBEncoding;
    return tex;
  }

  function makeRoadSignTexture(line1, line2, bgHex, borderHex) {
    const c = document.createElement("canvas");
    c.width = 512; c.height = 160;
    const ctx = c.getContext("2d");
    ctx.fillStyle = bgHex || "#0c4a6e";
    ctx.fillRect(0, 0, 512, 160);
    ctx.strokeStyle = borderHex || "#f8fafc";
    ctx.lineWidth = 10;
    ctx.strokeRect(10, 10, 492, 140);
    ctx.fillStyle = "#f8fafc";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.font = "bold 38px sans-serif";
    ctx.fillText(line1, 256, line2 ? 58 : 80);
    if (line2) {
      ctx.fillStyle = "#fde047";
      ctx.font = "bold 28px sans-serif";
      ctx.fillText(line2, 256, 112);
    }
    const tex = new THREE.CanvasTexture(c);
    tex.encoding = THREE.sRGBEncoding;
    return tex;
  }

  function makeMetroDiamondTexture() {
    const c = document.createElement("canvas");
    c.width = 256; c.height = 256;
    const ctx = c.getContext("2d");
    ctx.clearRect(0, 0, 256, 256);
    ctx.beginPath();
    ctx.moveTo(128, 12); ctx.lineTo(244, 128); ctx.lineTo(128, 244); ctx.lineTo(12, 128);
    ctx.closePath();
    ctx.fillStyle = "#dc2626";
    ctx.fill();
    ctx.lineWidth = 12;
    ctx.strokeStyle = "#f8fafc";
    ctx.stroke();
    ctx.fillStyle = "#1d4ed8";
    ctx.fillRect(14, 96, 228, 64);
    ctx.fillStyle = "#ffffff";
    ctx.font = "bold 46px sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText("Metro", 128, 130);
    const tex = new THREE.CanvasTexture(c);
    tex.encoding = THREE.sRGBEncoding;
    return tex;
  }

  function makeSoccerBallTexture() {
    const c = document.createElement("canvas");
    c.width = 256; c.height = 128;
    const ctx = c.getContext("2d");
    ctx.fillStyle = "#f8fafc";
    ctx.fillRect(0, 0, 256, 128);
    ctx.fillStyle = "#111827";
    const spots = [
      [32, 32], [96, 32], [160, 32], [224, 32],
      [64, 64], [128, 64], [192, 64], [0, 64], [256, 64],
      [32, 96], [96, 96], [160, 96], [224, 96]
    ];
    spots.forEach(([sx, sy]) => {
      ctx.beginPath();
      for (let k = 0; k < 5; k++) {
        const a = (k / 5) * Math.PI * 2 - Math.PI / 2;
        const r = 13;
        if (k === 0) ctx.moveTo(sx + Math.cos(a) * r, sy + Math.sin(a) * r);
        else ctx.lineTo(sx + Math.cos(a) * r, sy + Math.sin(a) * r);
      }
      ctx.closePath();
      ctx.fill();
    });
    const tex = new THREE.CanvasTexture(c);
    tex.encoding = THREE.sRGBEncoding;
    return tex;
  }

  function makeFacadePaletteTexture(mode, baseColor, glassTint) {
    const c = document.createElement("canvas");
    c.width = 256; c.height = 512;
    const ctx = c.getContext("2d");
    const isDay = mode === C.LIGHTING_DAY;
    ctx.fillStyle = baseColor;
    ctx.fillRect(0, 0, 256, 512);
    // Cornisas horizontales
    ctx.fillStyle = "rgba(0,0,0,0.16)";
    for (let y = 0; y < 512; y += 64) ctx.fillRect(0, y, 256, 4);
    for (let y = 14; y < 498; y += 22) {
      for (let x = 10; x < 246; x += 24) {
        const lit = rand() > (isDay ? 0.78 : (mode === C.LIGHTING_SUNSET ? 0.52 : 0.40));
        if (isDay) {
          ctx.fillStyle = lit ? glassTint : "rgba(30,41,59,0.55)";
        } else if (lit) {
          ctx.fillStyle = rand() > 0.36 ? "rgba(253, 224, 138, 0.88)" : "rgba(186, 230, 253, 0.82)";
        } else {
          ctx.fillStyle = "rgba(12, 18, 34, 0.76)";
        }
        ctx.fillRect(x, y, 15, 13);
      }
    }
    const tex = new THREE.CanvasTexture(c);
    tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
    tex.encoding = THREE.sRGBEncoding;
    return tex;
  }

  function makeTifoBannerTexture(text, bgHex, fgHex, borderHex) {
    const c = document.createElement("canvas");
    c.width = 512; c.height = 96;
    const ctx = c.getContext("2d");
    ctx.fillStyle = bgHex;
    ctx.fillRect(0, 0, 512, 96);
    ctx.fillStyle = borderHex;
    ctx.fillRect(0, 0, 512, 10);
    ctx.fillRect(0, 86, 512, 10);
    ctx.fillStyle = fgHex;
    ctx.font = "bold 46px sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(text, 256, 50);
    const tex = new THREE.CanvasTexture(c);
    tex.encoding = THREE.sRGBEncoding;
    return tex;
  }

  function makeBuildingFacadeTexture(mode) {
    const c = document.createElement("canvas");
    c.width = 256; c.height = 512;
    const ctx = c.getContext("2d");
    const isDay = mode === C.LIGHTING_DAY;
    ctx.fillStyle = isDay ? "#8c9bb0" : (mode === C.LIGHTING_SUNSET ? "#342a40" : "#111827");
    ctx.fillRect(0, 0, 256, 512);
    for (let y = 12; y < 500; y += 20) {
      for (let x = 10; x < 246; x += 22) {
        const lit = rand() > (isDay ? 0.8 : (mode === C.LIGHTING_SUNSET ? 0.55 : 0.42));
        if (isDay) {
          ctx.fillStyle = lit ? "#cfe6f8" : "#5d6f87";
        } else if (lit) {
          ctx.fillStyle = rand() > 0.35 ? "rgba(253, 224, 138, 0.85)" : "rgba(186, 230, 253, 0.78)";
        } else {
          ctx.fillStyle = "rgba(15, 23, 42, 0.75)";
        }
        ctx.fillRect(x, y, 14, 11);
      }
    }
    const tex = new THREE.CanvasTexture(c);
    tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
    tex.encoding = THREE.sRGBEncoding;
    return tex;
  }

  function makeGoalNetTexture() {
    const c = document.createElement("canvas");
    c.width = 128; c.height = 128;
    const ctx = c.getContext("2d");
    ctx.clearRect(0, 0, 128, 128);
    ctx.strokeStyle = "rgba(241, 245, 249, 0.78)";
    ctx.lineWidth = 3;
    for (let i = 0; i <= 128; i += 16) {
      ctx.beginPath(); ctx.moveTo(i, 0); ctx.lineTo(i, 128); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(0, i); ctx.lineTo(128, i); ctx.stroke();
    }
    const tex = new THREE.CanvasTexture(c);
    tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
    tex.repeat.set(3, 2);
    tex.encoding = THREE.sRGBEncoding;
    return tex;
  }

  function makeAdRibbonTexture() {
    const c = document.createElement("canvas");
    c.width = 1024; c.height = 64;
    const ctx = c.getContext("2d");
    const g = ctx.createLinearGradient(0, 0, 1024, 0);
    if (CONFIG.scenario === C.SCENARIO_CONCERT) {
      g.addColorStop(0.0, "#701a75");
      g.addColorStop(0.5, "#be185d");
      g.addColorStop(1.0, "#0369a1");
    } else if (CONFIG.scenario === C.SCENARIO_ENGINEERING) {
      g.addColorStop(0.0, "#1e1b4b");
      g.addColorStop(0.5, "#6b21a8");
      g.addColorStop(1.0, "#1e1b4b");
    } else {
      g.addColorStop(0.0, "#0f2c66");
      g.addColorStop(0.5, "#1d4ed8");
      g.addColorStop(1.0, "#0f2c66");
    }
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, 1024, 64);
    ctx.fillStyle = "#fde68a";
    ctx.font = "bold 28px sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    const msg = CONFIG.scenario === C.SCENARIO_CONCERT
      ? "BERNABÉU LIVE  •  WORLD TOUR  •  MADRID  •  "
      : (CONFIG.scenario === C.SCENARIO_ENGINEERING
          ? "SISTEMA HIPOGEO  •  6 BANDEJAS  •  UV GROW LED  •  "
          : "REAL MADRID CF  •  ESTADIO SANTIAGO BERNABÉU  •  ");
    ctx.fillText(msg + msg, 512, 33);
    const tex = new THREE.CanvasTexture(c);
    tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
    tex.repeat.set(2, 1);
    tex.encoding = THREE.sRGBEncoding;
    return tex;
  }

  function makeFullPitchCanvas() {
    const W = 2100, H = 1360;
    const c = document.createElement("canvas");
    c.width = W; c.height = H;
    const ctx = c.getContext("2d");

    const stripes = 18;
    const sw = W / stripes;
    for (let i = 0; i < stripes; i++) {
      ctx.fillStyle = (i % 2 === 0) ? "#1f7a38" : "#279042";
      ctx.fillRect(i * sw, 0, sw + 1, H);
    }

    for (let i = 0; i < 16000; i++) {
      const gx = rand() * W;
      const gy = rand() * H;
      ctx.fillStyle = rand() > 0.5 ? "rgba(255,255,255,0.035)" : "rgba(0,30,10,0.05)";
      ctx.fillRect(gx, gy, 3, 2);
    }

    const pxPerM = W / 105;
    ctx.strokeStyle = "rgba(250, 252, 255, 0.94)";
    ctx.fillStyle = "rgba(250, 252, 255, 0.94)";
    ctx.lineWidth = Math.max(4, 0.16 * pxPerM);

    const margin = 12;
    const fw = W - margin * 2;
    const fh = H - margin * 2;
    ctx.strokeRect(margin, margin, fw, fh);

    const cx = W / 2, cy = H / 2;
    ctx.beginPath(); ctx.moveTo(cx, margin); ctx.lineTo(cx, H - margin); ctx.stroke();
    ctx.beginPath(); ctx.arc(cx, cy, 9.15 * pxPerM, 0, Math.PI * 2); ctx.stroke();
    ctx.beginPath(); ctx.arc(cx, cy, 0.45 * pxPerM, 0, Math.PI * 2); ctx.fill();

    const penW = 16.5 * pxPerM;
    const penH = 40.32 * pxPerM;
    const sixW = 5.5 * pxPerM;
    const sixH = 18.32 * pxPerM;
    const spotX = 11 * pxPerM;
    const arcR = 9.15 * pxPerM;

    ctx.strokeRect(margin, cy - penH / 2, penW, penH);
    ctx.strokeRect(margin, cy - sixH / 2, sixW, sixH);
    ctx.beginPath(); ctx.arc(margin + spotX, cy, 0.4 * pxPerM, 0, Math.PI * 2); ctx.fill();
    ctx.beginPath();
    ctx.arc(margin + spotX, cy, arcR, -Math.acos(5.5 / 9.15), Math.acos(5.5 / 9.15));
    ctx.stroke();

    ctx.strokeRect(W - margin - penW, cy - penH / 2, penW, penH);
    ctx.strokeRect(W - margin - sixW, cy - sixH / 2, sixW, sixH);
    ctx.beginPath(); ctx.arc(W - margin - spotX, cy, 0.4 * pxPerM, 0, Math.PI * 2); ctx.fill();
    ctx.beginPath();
    ctx.arc(W - margin - spotX, cy, arcR, Math.PI - Math.acos(5.5 / 9.15), Math.PI + Math.acos(5.5 / 9.15));
    ctx.stroke();

    const cr = 1.6 * pxPerM;
    ctx.beginPath(); ctx.arc(margin, margin, cr, 0, Math.PI / 2); ctx.stroke();
    ctx.beginPath(); ctx.arc(W - margin, margin, cr, Math.PI / 2, Math.PI); ctx.stroke();
    ctx.beginPath(); ctx.arc(W - margin, H - margin, cr, Math.PI, Math.PI * 1.5); ctx.stroke();
    ctx.beginPath(); ctx.arc(margin, H - margin, cr, Math.PI * 1.5, Math.PI * 2); ctx.stroke();

    return c;
  }

  function makeSeatingTexture(tierIndex) {
    const c = document.createElement("canvas");
    c.width = 1024; c.height = 256;
    const ctx = c.getContext("2d");
    ctx.fillStyle = tierIndex === 1 ? "#0c2042" : "#102850";
    ctx.fillRect(0, 0, c.width, c.height);

    const rows = 22;
    const rh = c.height / rows;
    for (let r = 0; r < rows; r++) {
      const y = r * rh;
      if (r === 10) {
        ctx.fillStyle = "#41526e";
        ctx.fillRect(0, y, c.width, rh);
        continue;
      }
      ctx.fillStyle = "rgba(3, 8, 22, 0.45)";
      ctx.fillRect(0, y, c.width, 2);
      for (let x = 0; x < c.width; x += 8) {
        if ((x % 128) < 10) {
          ctx.fillStyle = "#6c7b93";
          ctx.fillRect(x, y + 2, 7, rh - 2);
          continue;
        }
        const rnd = (Math.sin(x * 0.37 + r * 2.13) + 1) * 0.5;
        if (r >= 13 && r <= 16 && rnd > 0.72) {
          ctx.fillStyle = "#dce6f5";
        } else if (rnd > 0.55) {
          ctx.fillStyle = "#1d4b91";
        } else if (rnd > 0.25) {
          ctx.fillStyle = "#123266";
        } else {
          ctx.fillStyle = "#0a1f42";
        }
        ctx.fillRect(x + 1, y + 2, 6, rh - 3);
      }
    }
    const tex = new THREE.CanvasTexture(c);
    tex.wrapS = THREE.RepeatWrapping;
    tex.wrapT = THREE.ClampToEdgeWrapping;
    tex.repeat.set(4, 1);
    tex.encoding = THREE.sRGBEncoding;
    return tex;
  }

  function makeDepthRulerTexture() {
    const c = document.createElement("canvas");
    c.width = 256; c.height = 1024;
    const ctx = c.getContext("2d");
    ctx.fillStyle = "#1f2736";
    ctx.fillRect(0, 0, 256, 1024);

    ctx.strokeStyle = "rgba(192,132,252,0.5)";
    ctx.lineWidth = 4;
    ctx.strokeRect(4, 4, 248, 1016);

    const levels = [
      { label: "N6  -6.5m", pct: 6.5 / 31.5 },
      { label: "N5 -10.7m", pct: 10.7 / 31.5 },
      { label: "N4 -14.9m", pct: 14.9 / 31.5 },
      { label: "N3 -19.1m", pct: 19.1 / 31.5 },
      { label: "N2 -23.3m", pct: 23.3 / 31.5 },
      { label: "N1 -27.5m", pct: 27.5 / 31.5 }
    ];
    ctx.font = "bold 30px monospace";
    ctx.textBaseline = "middle";
    levels.forEach(lv => {
      const y = lv.pct * 1024;
      ctx.strokeStyle = "rgba(217, 70, 239, 0.85)";
      ctx.lineWidth = 4;
      ctx.beginPath(); ctx.moveTo(12, y); ctx.lineTo(244, y); ctx.stroke();
      ctx.fillStyle = "#f5d0fe";
      ctx.fillText(lv.label, 22, y - 22);
    });
    const tex = new THREE.CanvasTexture(c);
    tex.encoding = THREE.sRGBEncoding;
    return tex;
  }

  function makeConcertScreenTexture() {
    const c = document.createElement("canvas");
    c.width = 512; c.height = 256;
    const ctx = c.getContext("2d");
    const g = ctx.createLinearGradient(0, 0, 512, 256);
    g.addColorStop(0, "#1e1b4b");
    g.addColorStop(0.5, "#be185d");
    g.addColorStop(1, "#0ea5e9");
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, 512, 256);
    ctx.fillStyle = "rgba(255,255,255,0.92)";
    ctx.font = "bold 46px sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("BERNABÉU LIVE", 256, 118);
    ctx.font = "bold 22px sans-serif";
    ctx.fillStyle = "#fde68a";
    ctx.fillText("WORLD TOUR  •  MADRID", 256, 162);
    const tex = new THREE.CanvasTexture(c);
    tex.encoding = THREE.sRGBEncoding;
    return tex;
  }

  // -----------------------------------------------------------------------
  // Sky dome, estrellas nocturnas y partículas atmosféricas 3D (Mejora 2)
  // -----------------------------------------------------------------------
  const skyGeo = new THREE.SphereGeometry(580, 32, 20);
  const skyMat = new THREE.MeshBasicMaterial({
    map: makeSkyTexture(CONFIG.lighting),
    side: THREE.BackSide,
    depthWrite: false
  });
  scene.add(new THREE.Mesh(skyGeo, skyMat));

  if (CONFIG.lighting === C.LIGHTING_DAY) {
    scene.fog = new THREE.FogExp2(0xc4ddf4, 0.0010);
  } else if (CONFIG.lighting === C.LIGHTING_SUNSET) {
    scene.fog = new THREE.FogExp2(0x3a2444, 0.0013);
  } else {
    scene.fog = new THREE.FogExp2(0x071022, 0.0012);
  }

  // Campo de estrellas visible en Noche y sutilmente en Atardecer
  if (CONFIG.lighting !== C.LIGHTING_DAY) {
    const starCount = CONFIG.lighting === C.LIGHTING_NIGHT ? 900 : 280;
    const starPos = new Float32Array(starCount * 3);
    for (let i = 0; i < starCount; i++) {
      const r = 460 + rand() * 80;
      const theta = rand() * Math.PI * 2;
      const phi = rand() * Math.PI * 0.44;
      starPos[i * 3] = r * Math.sin(phi) * Math.cos(theta);
      starPos[i * 3 + 1] = r * Math.cos(phi) + 25;
      starPos[i * 3 + 2] = r * Math.sin(phi) * Math.sin(theta);
    }
    const starGeo = new THREE.BufferGeometry();
    starGeo.setAttribute("position", new THREE.BufferAttribute(starPos, 3));
    const starMat = new THREE.PointsMaterial({
      color: 0xe2e8f0,
      size: CONFIG.lighting === C.LIGHTING_NIGHT ? 1.85 : 1.2,
      transparent: true,
      opacity: CONFIG.lighting === C.LIGHTING_NIGHT ? 0.85 : 0.42,
      depthWrite: false
    });
    scene.add(new THREE.Points(starGeo, starMat));
  }

  // Partículas atmosféricas 3D flotantes
  const atmCount = 280;
  const atmPos = new Float32Array(atmCount * 3);
  for (let i = 0; i < atmCount; i++) {
    atmPos[i * 3] = (rand() - 0.5) * 230;
    atmPos[i * 3 + 1] = -8 + rand() * 78;
    atmPos[i * 3 + 2] = (rand() - 0.5) * 190;
  }
  const atmGeo = new THREE.BufferGeometry();
  atmGeo.setAttribute("position", new THREE.BufferAttribute(atmPos, 3));
  const atmColor = CONFIG.scenario === C.SCENARIO_CONCERT
    ? 0xf472b6
    : (CONFIG.lighting === C.LIGHTING_SUNSET ? 0xfcd34d : (CONFIG.lighting === C.LIGHTING_DAY ? 0xffffff : 0x93c5fd));
  const atmMat = new THREE.PointsMaterial({
    color: atmColor,
    size: CONFIG.scenario === C.SCENARIO_CONCERT ? 1.35 : 0.95,
    transparent: true,
    opacity: CONFIG.lighting === C.LIGHTING_DAY ? 0.25 : 0.42,
    depthWrite: false,
    blending: THREE.AdditiveBlending
  });
  const atmPoints = new THREE.Points(atmGeo, atmMat);
  scene.add(atmPoints);

  // -----------------------------------------------------------------------
  // Iluminación cinematográfica
  // -----------------------------------------------------------------------
  const hemi = new THREE.HemisphereLight(
    CONFIG.lighting === C.LIGHTING_DAY ? 0xdbeeff : (CONFIG.lighting === C.LIGHTING_SUNSET ? 0xffb38a : 0x5c84c8),
    CONFIG.lighting === C.LIGHTING_DAY ? 0x586270 : 0x111827,
    CONFIG.lighting === C.LIGHTING_DAY ? 0.90 : (CONFIG.lighting === C.LIGHTING_SUNSET ? 0.72 : 0.50)
  );
  scene.add(hemi);

  const keyLight = new THREE.DirectionalLight(
    CONFIG.lighting === C.LIGHTING_DAY ? 0xfff5e0 : (CONFIG.lighting === C.LIGHTING_SUNSET ? 0xff9458 : 0x9ec5ff),
    CONFIG.lighting === C.LIGHTING_DAY ? 1.85 : (CONFIG.lighting === C.LIGHTING_SUNSET ? 1.65 : 0.92)
  );
  keyLight.position.set(
    CONFIG.lighting === C.LIGHTING_SUNSET ? 185 : 120,
    CONFIG.lighting === C.LIGHTING_SUNSET ? 62 : 165,
    110
  );
  keyLight.castShadow = true;
  keyLight.shadow.mapSize.width = 2048;
  keyLight.shadow.mapSize.height = 2048;
  keyLight.shadow.camera.near = 20;
  keyLight.shadow.camera.far = 450;
  keyLight.shadow.camera.left = -150;
  keyLight.shadow.camera.right = 150;
  keyLight.shadow.camera.top = 150;
  keyLight.shadow.camera.bottom = -150;
  keyLight.shadow.bias = -0.0005;
  scene.add(keyLight);

  const rimLight = new THREE.DirectionalLight(
    CONFIG.lighting === C.LIGHTING_DAY ? 0xaad4ff : (CONFIG.lighting === C.LIGHTING_SUNSET ? 0x7c6cf0 : 0x60a5fa),
    CONFIG.lighting === C.LIGHTING_DAY ? 0.55 : 0.78
  );
  rimLight.position.set(-140, 85, -120);
  scene.add(rimLight);

  const floodIntensity = CONFIG.lighting === C.LIGHTING_NIGHT ? 2.1 : (CONFIG.lighting === C.LIGHTING_SUNSET ? 1.35 : 0.4);
  const floodPositions = [
    [-34, 42, -23], [0, 42, -23], [34, 42, -23],
    [-34, 42, 23], [0, 42, 23], [34, 42, 23]
  ];
  const glowTex = makeGlowSpriteTexture("rgba(255,255,255,0.95)");
  floodPositions.forEach(fp => {
    const fl = new THREE.PointLight(0xeef6ff, floodIntensity, 168, 1.4);
    fl.position.set(fp[0], fp[1], fp[2]);
    scene.add(fl);
    // Glow sprites suaves en reflectores de las cerchas (Mejora 5)
    if (CONFIG.lighting !== C.LIGHTING_DAY) {
      const spMat = new THREE.SpriteMaterial({
        map: glowTex,
        color: 0xe0f2fe,
        transparent: true,
        opacity: CONFIG.lighting === C.LIGHTING_NIGHT ? 0.52 : 0.28,
        blending: THREE.AdditiveBlending,
        depthWrite: false
      });
      const sp = new THREE.Sprite(spMat);
      sp.position.set(fp[0], fp[1] + 1.1, fp[2]);
      sp.scale.set(16, 16, 1);
      scene.add(sp);
    }
  });

  if (CONFIG.lighting !== C.LIGHTING_DAY) {
    const beamOp = CONFIG.lighting === C.LIGHTING_NIGHT ? 0.055 : 0.032;
    const beamMat = new THREE.MeshBasicMaterial({
      color: CONFIG.lighting === C.LIGHTING_NIGHT ? 0xdbeafe : 0xffe4b5,
      transparent: true,
      opacity: beamOp,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      side: THREE.DoubleSide
    });
    const coneGeo = new THREE.ConeGeometry(16, 46, 16, 1, true);
    [[-30, -23, 0.25], [0, -23, 0.25], [30, -23, 0.25],
     [-30,  23, -0.25], [0,  23, -0.25], [30,  23, -0.25]].forEach(bc => {
      const cone = new THREE.Mesh(coneGeo, beamMat);
      cone.position.set(bc[0], 21, bc[1] * 0.72);
      cone.rotation.x = bc[2];
      scene.add(cone);
    });
  }

  const hypoAmbient = new THREE.PointLight(0xd946ef, isCutaway ? 2.4 : 1.5, 155, 1.2);
  hypoAmbient.position.set(0, -14, 24);
  scene.add(hypoAmbient);
  const hypoBackLight = new THREE.PointLight(0x818cf8, isCutaway ? 2.0 : 1.2, 145, 1.3);
  hypoBackLight.position.set(-22, -18, -18);
  scene.add(hypoBackLight);
  const hypoRightLight = new THREE.PointLight(0x38bdf8, isCutaway ? 1.5 : 0.9, 130, 1.3);
  hypoRightLight.position.set(28, -16, 12);
  scene.add(hypoRightLight);

  // -----------------------------------------------------------------------
  // Plaza exterior / explanada + Paseo de la Castellana
  // -----------------------------------------------------------------------
  const plazaTex = makePlazaTexture();
  const concreteBump = makeNoiseBumpTexture(256, 256, false);
  concreteBump.repeat.set(6, 6);
  const plazaMat = new THREE.MeshStandardMaterial({
    map: plazaTex,
    bumpMap: concreteBump,
    bumpScale: 0.14,
    roughness: 0.88,
    metalness: 0.08,
    color: CONFIG.lighting === C.LIGHTING_DAY ? 0xd8dee9 : (CONFIG.lighting === C.LIGHTING_SUNSET ? 0xc2b8c8 : 0x8b98ae)
  });

  const plazaShape = new THREE.Shape();
  plazaShape.absellipse(0, 0, 290, 260, 0, Math.PI * 2, false, 0);
  const plazaHole = new THREE.Path();
  plazaHole.moveTo(-58, -38);
  plazaHole.lineTo(58, -38);
  plazaHole.lineTo(58, 38);
  plazaHole.lineTo(-58, 38);
  plazaHole.closePath();
  plazaShape.holes.push(plazaHole);

  const plazaGeo = new THREE.ShapeGeometry(plazaShape, 64);
  plazaGeo.rotateX(-Math.PI / 2);
  const pPos = plazaGeo.attributes.position;
  const pUv = plazaGeo.attributes.uv;
  for (let i = 0; i < pPos.count; i++) {
    pUv.setXY(i, pPos.getX(i) * 0.025, pPos.getZ(i) * 0.025);
  }
  const plazaMesh = new THREE.Mesh(plazaGeo, plazaMat);
  plazaMesh.position.y = -0.35;
  plazaMesh.receiveShadow = true;
  scene.add(plazaMesh);

  // -----------------------------------------------------------------------
  // Red viaria tipo ciudad (Madrid: Castellana + Concha Espina + Padre Damián
  // + Rafael Salgado), carril bici, pasos de peatones y parque urbano
  // -----------------------------------------------------------------------
  const roadMat = new THREE.MeshStandardMaterial({
    color: CONFIG.lighting === C.LIGHTING_DAY ? 0x4b5563 : 0x1c2432,
    roughness: 0.92,
    metalness: 0.04
  });
  const sidewalkMat = new THREE.MeshStandardMaterial({
    color: CONFIG.lighting === C.LIGHTING_DAY ? 0xbfc7d4 : (CONFIG.lighting === C.LIGHTING_SUNSET ? 0x9b92a3 : 0x475569),
    roughness: 0.86,
    metalness: 0.05
  });
  const laneMat = new THREE.MeshBasicMaterial({ color: 0xe2e8f0, transparent: true, opacity: 0.62 });
  const yellowLineMat = new THREE.MeshBasicMaterial({ color: 0xfacc15, transparent: true, opacity: 0.72 });
  const bikeLaneMat = new THREE.MeshStandardMaterial({
    color: CONFIG.lighting === C.LIGHTING_DAY ? 0x16a34a : 0x15803d,
    roughness: 0.82
  });

  // Paseo de la Castellana (Oeste, eje N-S)
  const castellana = new THREE.Mesh(new THREE.PlaneGeometry(34, 460), roadMat);
  castellana.rotation.x = -Math.PI / 2;
  castellana.position.set(-148, -0.27, 0);
  castellana.receiveShadow = true;
  scene.add(castellana);

  // Mediana con setos en la Castellana
  const median = new THREE.Mesh(new THREE.BoxGeometry(2.2, 0.28, 390), sidewalkMat);
  median.position.set(-148, -0.18, 0);
  scene.add(median);

  // Carril bici verde junto al estadio
  const bikeLane = new THREE.Mesh(new THREE.PlaneGeometry(2.8, 380), bikeLaneMat);
  bikeLane.rotation.x = -Math.PI / 2;
  bikeLane.position.set(-129.2, -0.24, 0);
  scene.add(bikeLane);

  for (let lz = -210; lz <= 210; lz += 20) {
    if (Math.abs(lz + 124) < 16 || Math.abs(lz - 122) < 14) continue;
    [-156.5, -139.5].forEach(lx => {
      const dash = new THREE.Mesh(new THREE.PlaneGeometry(0.42, 8.5), laneMat);
      dash.rotation.x = -Math.PI / 2;
      dash.position.set(lx, -0.22, lz);
      scene.add(dash);
    });
  }

  // Avenida de Concha Espina (Norte, eje E-O)
  const conchaEspina = new THREE.Mesh(new THREE.PlaneGeometry(460, 24), roadMat);
  conchaEspina.rotation.x = -Math.PI / 2;
  conchaEspina.position.set(0, -0.265, -124);
  conchaEspina.receiveShadow = true;
  scene.add(conchaEspina);
  for (let lx = -210; lx <= 210; lx += 22) {
    if (Math.abs(lx + 148) < 20 || Math.abs(lx - 138) < 14) continue;
    const dash = new THREE.Mesh(new THREE.PlaneGeometry(9.5, 0.45), yellowLineMat);
    dash.rotation.x = -Math.PI / 2;
    dash.position.set(lx, -0.215, -124);
    scene.add(dash);
  }

  // Calle de Padre Damián (Este, eje N-S)
  const padreDamian = new THREE.Mesh(new THREE.PlaneGeometry(20, 440), roadMat);
  padreDamian.rotation.x = -Math.PI / 2;
  padreDamian.position.set(138, -0.268, 0);
  padreDamian.receiveShadow = true;
  scene.add(padreDamian);
  for (let lz = -200; lz <= 200; lz += 20) {
    if (Math.abs(lz + 124) < 16 || Math.abs(lz - 122) < 14) continue;
    const dash = new THREE.Mesh(new THREE.PlaneGeometry(0.4, 8.5), laneMat);
    dash.rotation.x = -Math.PI / 2;
    dash.position.set(138, -0.215, lz);
    scene.add(dash);
  }

  // Calle de Rafael Salgado (Sur, solo fuera del corte transversal)
  if (!isCutaway) {
    const rafaelSalgado = new THREE.Mesh(new THREE.PlaneGeometry(460, 20), roadMat);
    rafaelSalgado.rotation.x = -Math.PI / 2;
    rafaelSalgado.position.set(0, -0.265, 122);
    rafaelSalgado.receiveShadow = true;
    scene.add(rafaelSalgado);
    for (let lx = -210; lx <= 210; lx += 22) {
      if (Math.abs(lx + 148) < 20 || Math.abs(lx - 138) < 14) continue;
      const dash = new THREE.Mesh(new THREE.PlaneGeometry(9.0, 0.42), laneMat);
      dash.rotation.x = -Math.PI / 2;
      dash.position.set(lx, -0.215, 122);
      scene.add(dash);
    }
  }

  // Helper de paso de peatones (cebra)
  function addCrosswalk(cx, cz, horizontal, width) {
    const stripeCount = 7;
    const span = width || 14;
    for (let s = 0; s < stripeCount; s++) {
      const off = -span / 2 + (s + 0.5) * (span / stripeCount);
      const geo = horizontal ? new THREE.PlaneGeometry(1.15, 4.4) : new THREE.PlaneGeometry(4.4, 1.15);
      const m = new THREE.Mesh(geo, laneMat);
      m.rotation.x = -Math.PI / 2;
      m.position.set(cx + (horizontal ? off : 0), -0.205, cz + (horizontal ? 0 : off));
      scene.add(m);
    }
  }
  addCrosswalk(-139, -108, true, 13);
  addCrosswalk(-157, -108, true, 13);
  addCrosswalk(-127, -124, false, 18);
  addCrosswalk(-127, -34, false, 12);
  addCrosswalk(-148, -60, true, 28);
  addCrosswalk(138, -108, true, 15);
  addCrosswalk(126, -124, false, 18);
  addCrosswalk(0, -124, false, 18);
  if (!isCutaway) {
    addCrosswalk(-148, 60, true, 28);
    addCrosswalk(-127, 122, false, 16);
    addCrosswalk(0, 122, false, 16);
    addCrosswalk(138, 108, true, 15);
  }

  // Rampas de acceso perimetral del estadio
  const rampMat = new THREE.MeshStandardMaterial({
    color: CONFIG.lighting === C.LIGHTING_DAY ? 0xbec8d6 : 0x4b5563,
    roughness: 0.8,
    metalness: 0.1
  });
  [{ x: -112, z: -30, ry: 0 }, { x: -112, z: 30, ry: 0 },
   { x: 112, z: -30, ry: Math.PI }, { x: 112, z: 30, ry: Math.PI }].forEach(rm => {
    const ramp = new THREE.Mesh(new THREE.BoxGeometry(16, 1.3, 18), rampMat);
    ramp.position.set(rm.x, 0.2, rm.z);
    ramp.rotation.y = rm.ry;
    ramp.receiveShadow = true;
    scene.add(ramp);
  });

  // -----------------------------------------------------------------------
  // PARQUE URBANO BERNABÉU (Este: césped, estanque/fuente con agua y patos)
  // -----------------------------------------------------------------------
  const parkLawnMat = new THREE.MeshStandardMaterial({
    color: CONFIG.lighting === C.LIGHTING_DAY ? 0x3b8c4e : (CONFIG.lighting === C.LIGHTING_SUNSET ? 0x376643 : 0x1a4230),
    roughness: 0.94
  });
  const parkCenter = { x: 175, z: 46 };
  const parkBase = new THREE.Mesh(new THREE.BoxGeometry(46, 0.36, 86), parkLawnMat);
  parkBase.position.set(parkCenter.x, -0.22, parkCenter.z);
  parkBase.receiveShadow = true;
  scene.add(parkBase);

  // Bordillo de piedra del parque y caminos peatonales en cruz
  const stoneCurbMat = new THREE.MeshStandardMaterial({
    color: CONFIG.lighting === C.LIGHTING_DAY ? 0xd6d3d1 : 0x64748b,
    roughness: 0.85
  });
  const parkPathA = new THREE.Mesh(new THREE.PlaneGeometry(46, 5.6), sidewalkMat);
  parkPathA.rotation.x = -Math.PI / 2; parkPathA.position.set(parkCenter.x, -0.02, parkCenter.z);
  const parkPathB = new THREE.Mesh(new THREE.PlaneGeometry(5.6, 86), sidewalkMat);
  parkPathB.rotation.x = -Math.PI / 2; parkPathB.position.set(parkCenter.x, -0.02, parkCenter.z);
  scene.add(parkPathA, parkPathB);

  // Parterre verde adicional al oeste de la Castellana (bulevar ajardinado)
  const westGreen = new THREE.Mesh(new THREE.BoxGeometry(22, 0.30, 175), parkLawnMat);
  westGreen.position.set(-180, -0.24, -10);
  westGreen.receiveShadow = true;
  scene.add(westGreen);

  // Estanque / fuente circular en Parque Bernabéu
  const pondRing = new THREE.Mesh(
    new THREE.RingGeometry(10.6, 12.1, 32),
    stoneCurbMat
  );
  pondRing.rotation.x = -Math.PI / 2;
  pondRing.position.set(parkCenter.x, 0.08, parkCenter.z);
  scene.add(pondRing);
  const pondRimWall = new THREE.Mesh(
    new THREE.TorusGeometry(11.3, 0.65, 8, 32),
    stoneCurbMat
  );
  pondRimWall.rotation.x = Math.PI / 2;
  pondRimWall.position.set(parkCenter.x, 0.22, parkCenter.z);
  scene.add(pondRimWall);
  const pondWater = new THREE.Mesh(
    new THREE.CircleGeometry(10.8, 32),
    new THREE.MeshStandardMaterial({
      color: CONFIG.lighting === C.LIGHTING_DAY ? 0x0ea5e9 : (CONFIG.lighting === C.LIGHTING_SUNSET ? 0x2563eb : 0x0c4a6e),
      roughness: 0.12,
      metalness: 0.65,
      envMapIntensity: 1.4
    })
  );
  pondWater.rotation.x = -Math.PI / 2;
  pondWater.position.set(parkCenter.x, 0.04, parkCenter.z);
  scene.add(pondWater);

  // Surtidor central de la fuente + chorros animados
  const fountainPedestal = new THREE.Mesh(new THREE.CylinderGeometry(1.1, 1.8, 1.4, 12), stoneCurbMat);
  fountainPedestal.position.set(parkCenter.x, 0.55, parkCenter.z);
  scene.add(fountainPedestal);
  const fountainJets = [];
  const jetMat = new THREE.MeshBasicMaterial({
    color: CONFIG.lighting === C.LIGHTING_DAY ? 0xe0f2fe : 0xbae6fd,
    transparent: true, opacity: 0.72, blending: THREE.AdditiveBlending
  });
  for (let ji = 0; ji < 6; ji++) {
    const a = (ji / 6) * Math.PI * 2;
    const drop = new THREE.Mesh(new THREE.ConeGeometry(0.28, 3.2, 6), jetMat);
    drop.position.set(parkCenter.x + Math.cos(a) * 0.65, 2.5, parkCenter.z + Math.sin(a) * 0.65);
    drop.rotation.z = -Math.cos(a) * 0.22;
    drop.rotation.x = Math.sin(a) * 0.22;
    scene.add(drop);
    fountainJets.push({ mesh: drop, phase: ji * 1.05 });
  }
  const fountainPlume = new THREE.Mesh(new THREE.CylinderGeometry(0.22, 0.65, 4.6, 8), jetMat);
  fountainPlume.position.set(parkCenter.x, 3.1, parkCenter.z);
  scene.add(fountainPlume);

  // Segunda placita-fuente pequeña en el bulevar Oeste (Castellana)
  const westFountain = new THREE.Mesh(new THREE.CylinderGeometry(4.6, 5.0, 0.6, 20), stoneCurbMat);
  westFountain.position.set(-180, 0.05, -62);
  scene.add(westFountain);
  const westWater = new THREE.Mesh(
    new THREE.CircleGeometry(4.1, 20),
    new THREE.MeshStandardMaterial({ color: 0x0284c7, roughness: 0.14, metalness: 0.6 })
  );
  westWater.rotation.x = -Math.PI / 2;
  westWater.position.set(-180, 0.37, -62);
  scene.add(westWater);

  // Farolas urbanas con halos suaves
  const poleMat = new THREE.MeshStandardMaterial({ color: 0x334155, metalness: 0.8, roughness: 0.35 });
  const bulbMat = new THREE.MeshBasicMaterial({ color: CONFIG.lighting === C.LIGHTING_DAY ? 0xf8fafc : 0xfde68a });
  const haloSpriteMat = new THREE.MeshBasicMaterial({
    color: 0xfef08a,
    transparent: true,
    opacity: CONFIG.lighting === C.LIGHTING_NIGHT ? 0.22 : (CONFIG.lighting === C.LIGHTING_SUNSET ? 0.14 : 0.0),
    blending: THREE.AdditiveBlending,
    depthWrite: false
  });
  const lampPositions = [];
  for (let i = 0; i < 18; i++) {
    const ang = (i / 18) * Math.PI * 2;
    const lx = 116 * Math.cos(ang);
    const lz = 93 * Math.sin(ang);
    if (isCutaway && lz > 38 && Math.abs(lx) < 92) continue;
    lampPositions.push([lx, lz]);
  }
  // Farolas adicionales a lo largo de la Castellana y Parque Bernabéu
  [-167, -129].forEach(lx => {
    for (let lz = -160; lz <= 160; lz += 40) {
      if (Math.abs(lz + 124) < 16 || Math.abs(lz - 122) < 16) continue;
      lampPositions.push([lx, lz]);
    }
  });
  lampPositions.push([156, 16], [194, 16], [156, 76], [194, 76]);
  lampPositions.forEach(lp => {
    const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.22, 7.2, 6), poleMat);
    pole.position.set(lp[0], 3.3, lp[1]);
    scene.add(pole);
    const bulb = new THREE.Mesh(new THREE.SphereGeometry(0.50, 8, 8), bulbMat);
    bulb.position.set(lp[0], 7.05, lp[1]);
    scene.add(bulb);
    if (CONFIG.lighting !== C.LIGHTING_DAY) {
      const halo = new THREE.Mesh(new THREE.SphereGeometry(2.5, 8, 8), haloSpriteMat);
      halo.position.set(lp[0], 7.05, lp[1]);
      scene.add(halo);
    }
  });

  // -----------------------------------------------------------------------
  // 5 ESPECIES DISTINTAS DE ÁRBOLES Y VEGETACIÓN (InstancedMesh)
  // 1) Plátano de sombra / Roble  2) Pino mediterráneo / Ciprés
  // 3) Palmera con frondas arqueadas  4) Jacaranda / Árbol en flor lila-rosa
  // 5) Setos recortados y maceteros con flores
  // -----------------------------------------------------------------------
  const dummy = new THREE.Object3D();
  const isDayMode = CONFIG.lighting === C.LIGHTING_DAY;
  const isSunsetMode = CONFIG.lighting === C.LIGHTING_SUNSET;

  const barkMat = new THREE.MeshStandardMaterial({ color: 0x5c4033, roughness: 0.95 });
  const palmBarkMat = new THREE.MeshStandardMaterial({ color: 0x7c5c43, roughness: 0.92 });

  const oakCoords = [];
  const pineCoords = [];
  const palmCoords = [];
  const blossomCoords = [];
  const hedgeCoords = [];

  // Arbolado de Paseo de la Castellana (alternando Plátano, Jacaranda y Pino)
  for (let tz = -170; tz <= 170; tz += 22) {
    if (Math.abs(tz + 124) < 16 || Math.abs(tz - 122) < 16) continue;
    const mod = Math.abs(Math.round(tz / 22)) % 4;
    if (mod === 0) oakCoords.push([-125, tz]);
    else if (mod === 1) blossomCoords.push([-125, tz]);
    else if (mod === 2) oakCoords.push([-125, tz]);
    else palmCoords.push([-125, tz]);

    if (tz % 44 === 0 && Math.abs(tz + 102) > 12 && Math.abs(tz - 82) > 12) oakCoords.push([-171, tz]);
    else if (Math.abs(tz) < 96 && Math.abs(tz - 82) > 12) pineCoords.push([-171, tz]);
    else if (Math.abs(tz + 102) > 12 && Math.abs(tz - 82) > 12) blossomCoords.push([-171, tz]);
  }
  // Avenida Norte (Concha Espina) y perímetro del estadio
  for (let tx = -92; tx <= 92; tx += 23) {
    const idx = Math.abs(Math.round(tx / 23)) % 3;
    if (idx === 0) oakCoords.push([tx, -109]);
    else if (idx === 1) blossomCoords.push([tx, -109]);
    else pineCoords.push([tx, -109]);
    if (!isCutaway && Math.abs(tx) > 18) {
      if (idx === 0) blossomCoords.push([tx, 108]);
      else if (idx === 1) palmCoords.push([tx, 108]);
      else oakCoords.push([tx, 108]);
    }
  }
  // Palmeras icónicas flanqueando accesos principales (Oeste y Este)
  [[-116, -20], [-116, 20], [-116, -42], [-116, 42], [122, -18], [122, 18], [122, -40], [122, 40]]
    .forEach(p => palmCoords.push(p));

  // Bosque variado de Parque Bernabéu (rodeando el estanque)
  [
    [160, 12], [168, 10], [182, 11], [190, 14],
    [159, 78], [170, 82], [183, 80], [191, 75]
  ].forEach((p, idx) => {
    if (idx % 3 === 0) pineCoords.push(p);
    else if (idx % 3 === 1) oakCoords.push(p);
    else blossomCoords.push(p);
  });
  [[158, 28], [191, 28], [158, 62], [191, 62]].forEach(p => palmCoords.push(p));
  [[162, 20], [188, 20], [162, 70], [188, 70]].forEach(p => blossomCoords.push(p));

  // Bulevar Oeste (arboleda paralela)
  [[-182, -88], [-180, -40], [-182, -20], [-178, 12], [-183, 38], [-179, 64]].forEach((p, idx) => {
    if (idx % 2 === 0) pineCoords.push(p);
    else oakCoords.push(p);
  });

  // Setos recortados / parterres en la mediana de la Castellana, parque y plaza
  for (let hz = -168; hz <= 168; hz += 16) {
    if (Math.abs(hz + 124) < 18 || Math.abs(hz - 122) < 18) continue;
    hedgeCoords.push({ x: -148, z: hz, sx: 1.5, sz: 9.2, ry: 0, flower: (Math.abs(hz) % 32 === 0) });
  }
  [
    { x: 162, z: 38, sx: 1.4, sz: 6.0, ry: 0, flower: true },
    { x: 188, z: 38, sx: 1.4, sz: 6.0, ry: 0, flower: true },
    { x: 162, z: 54, sx: 1.4, sz: 6.0, ry: 0, flower: false },
    { x: 188, z: 54, sx: 1.4, sz: 6.0, ry: 0, flower: false },
    { x: -102, z: -72, sx: 1.5, sz: 7.0, ry: Math.PI / 2, flower: true },
    { x: 102, z: -72, sx: 1.5, sz: 7.0, ry: Math.PI / 2, flower: true }
  ].forEach(h => hedgeCoords.push(h));

  // (1) Plátanos / Robles (tronco + doble copa frondosa)
  if (oakCoords.length > 0) {
    const tInst = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.45, 0.72, 5.4, 7), barkMat, oakCoords.length);
    const cInst1 = new THREE.InstancedMesh(
      new THREE.IcosahedronGeometry(3.8, 1),
      new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.88 }),
      oakCoords.length
    );
    const cInst2 = new THREE.InstancedMesh(
      new THREE.IcosahedronGeometry(2.6, 1),
      new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.88 }),
      oakCoords.length
    );
    const oakShades = isDayMode
      ? [0x2f7d47, 0x3b8c4e, 0x256b3b, 0x4b9452]
      : (isSunsetMode ? [0x3d6639, 0x4f6d34, 0x2f5432] : [0x1c4a32, 0x24563a, 0x163d29]);
    oakCoords.forEach((tc, i) => {
      const sc = 0.85 + rand() * 0.42;
      dummy.position.set(tc[0], 2.4 * sc, tc[1]);
      dummy.rotation.set(0, rand() * Math.PI, 0);
      dummy.scale.set(sc, sc, sc);
      dummy.updateMatrix();
      tInst.setMatrixAt(i, dummy.matrix);

      dummy.position.set(tc[0], 6.3 * sc, tc[1]);
      dummy.scale.set(sc * 1.08, sc * (0.85 + rand() * 0.25), sc * 1.08);
      dummy.updateMatrix();
      cInst1.setMatrixAt(i, dummy.matrix);
      cInst1.setColorAt(i, new THREE.Color(oakShades[i % oakShades.length]));

      dummy.position.set(tc[0] + (rand() - 0.5) * 1.8, 7.6 * sc, tc[1] + (rand() - 0.5) * 1.8);
      dummy.scale.set(sc * 0.95, sc * 0.85, sc * 0.95);
      dummy.updateMatrix();
      cInst2.setMatrixAt(i, dummy.matrix);
      cInst2.setColorAt(i, new THREE.Color(oakShades[(i + 1) % oakShades.length]));
    });
    tInst.instanceMatrix.needsUpdate = true;
    cInst1.instanceMatrix.needsUpdate = true;
    cInst2.instanceMatrix.needsUpdate = true;
    if (cInst1.instanceColor) cInst1.instanceColor.needsUpdate = true;
    if (cInst2.instanceColor) cInst2.instanceColor.needsUpdate = true;
    scene.add(tInst, cInst1, cInst2);
  }

  // (2) Pinos mediterráneos / Cipreses (tronco + 3 niveles cónicos)
  if (pineCoords.length > 0) {
    const ptInst = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.32, 0.52, 6.2, 6), barkMat, pineCoords.length);
    const pineMat = new THREE.MeshStandardMaterial({
      color: isDayMode ? 0x1e5c3a : (isSunsetMode ? 0x264b34 : 0x133827),
      roughness: 0.9
    });
    const pc1 = new THREE.InstancedMesh(new THREE.ConeGeometry(3.2, 5.2, 7), pineMat, pineCoords.length);
    const pc2 = new THREE.InstancedMesh(new THREE.ConeGeometry(2.4, 4.8, 7), pineMat, pineCoords.length);
    const pc3 = new THREE.InstancedMesh(new THREE.ConeGeometry(1.5, 4.0, 7), pineMat, pineCoords.length);
    pineCoords.forEach((tc, i) => {
      const sc = 0.85 + rand() * 0.45;
      dummy.position.set(tc[0], 2.8 * sc, tc[1]);
      dummy.rotation.set(0, rand() * 6.28, 0);
      dummy.scale.set(sc, sc, sc);
      dummy.updateMatrix();
      ptInst.setMatrixAt(i, dummy.matrix);

      dummy.position.set(tc[0], 5.6 * sc, tc[1]); dummy.updateMatrix(); pc1.setMatrixAt(i, dummy.matrix);
      dummy.position.set(tc[0], 8.2 * sc, tc[1]); dummy.updateMatrix(); pc2.setMatrixAt(i, dummy.matrix);
      dummy.position.set(tc[0], 10.6 * sc, tc[1]); dummy.updateMatrix(); pc3.setMatrixAt(i, dummy.matrix);
    });
    [ptInst, pc1, pc2, pc3].forEach(m => { m.instanceMatrix.needsUpdate = true; scene.add(m); });
  }

  // (3) Palmeras (tronco esbelto + 6 frondas arqueadas)
  if (palmCoords.length > 0) {
    const palmTrunks = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.28, 0.52, 8.8, 7), palmBarkMat, palmCoords.length);
    const frondMat = new THREE.MeshStandardMaterial({
      color: isDayMode ? 0x3f8f45 : (isSunsetMode ? 0x3f7037 : 0x205431),
      roughness: 0.78, side: THREE.DoubleSide
    });
    const frondInst = new THREE.InstancedMesh(new THREE.BoxGeometry(0.95, 0.14, 4.6), frondMat, palmCoords.length * 6);
    let fIdx = 0;
    palmCoords.forEach((tc, i) => {
      const sc = 0.9 + rand() * 0.35;
      const tilt = (rand() - 0.5) * 0.1;
      dummy.position.set(tc[0], 4.2 * sc, tc[1]);
      dummy.rotation.set(tilt, rand() * 6.28, -tilt);
      dummy.scale.set(sc, sc, sc);
      dummy.updateMatrix();
      palmTrunks.setMatrixAt(i, dummy.matrix);

      const topY = 8.4 * sc;
      for (let k = 0; k < 6; k++) {
        const ang = (k / 6) * Math.PI * 2 + i * 0.3;
        dummy.position.set(tc[0] + Math.cos(ang) * 2.1 * sc, topY - 0.25, tc[1] + Math.sin(ang) * 2.1 * sc);
        dummy.rotation.set(0.38, -ang + Math.PI / 2, 0);
        dummy.scale.set(sc, sc, sc);
        dummy.updateMatrix();
        frondInst.setMatrixAt(fIdx++, dummy.matrix);
      }
    });
    palmTrunks.instanceMatrix.needsUpdate = true;
    frondInst.instanceMatrix.needsUpdate = true;
    scene.add(palmTrunks, frondInst);
  }

  // (4) Jacarandas / Árboles en flor (lila / rosa ornamental)
  if (blossomCoords.length > 0) {
    const btInst = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.36, 0.58, 4.8, 6), barkMat, blossomCoords.length);
    const bcInst = new THREE.InstancedMesh(
      new THREE.DodecahedronGeometry(3.4, 1),
      new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.82 }),
      blossomCoords.length
    );
    const bloomPalette = isDayMode
      ? [0xc084fc, 0xf472b6, 0xa855f7, 0xf9a8d4]
      : (isSunsetMode ? [0xd8b4fe, 0xfb7185, 0xc084fc] : [0x7e22ce, 0x9d174d, 0x6b21a8]);
    blossomCoords.forEach((tc, i) => {
      const sc = 0.85 + rand() * 0.38;
      dummy.position.set(tc[0], 2.1 * sc, tc[1]);
      dummy.rotation.set(0, rand() * 6.28, 0);
      dummy.scale.set(sc, sc, sc);
      dummy.updateMatrix();
      btInst.setMatrixAt(i, dummy.matrix);

      dummy.position.set(tc[0], 5.6 * sc, tc[1]);
      dummy.scale.set(sc * 1.15, sc * 0.78, sc * 1.15);
      dummy.updateMatrix();
      bcInst.setMatrixAt(i, dummy.matrix);
      bcInst.setColorAt(i, new THREE.Color(bloomPalette[i % bloomPalette.length]));
    });
    btInst.instanceMatrix.needsUpdate = true;
    bcInst.instanceMatrix.needsUpdate = true;
    if (bcInst.instanceColor) bcInst.instanceColor.needsUpdate = true;
    scene.add(btInst, bcInst);
  }

  // (5) Setos recortados y maceteros florales
  if (hedgeCoords.length > 0) {
    const hedgeInst = new THREE.InstancedMesh(
      new THREE.BoxGeometry(1, 1.15, 1),
      new THREE.MeshStandardMaterial({ color: isDayMode ? 0x2a7a3e : 0x19472c, roughness: 0.9 }),
      hedgeCoords.length
    );
    const flwCoords = hedgeCoords.filter(h => h.flower);
    const flowerInst = new THREE.InstancedMesh(
      new THREE.SphereGeometry(0.32, 6, 6),
      new THREE.MeshBasicMaterial({ color: 0xffffff }),
      Math.max(1, flwCoords.length * 4)
    );
    const flwColors = [new THREE.Color(0xf43f5e), new THREE.Color(0xfbbf24), new THREE.Color(0xe879f9), new THREE.Color(0xfb7185)];
    let flIdx = 0;
    hedgeCoords.forEach((h, i) => {
      dummy.position.set(h.x, 0.42, h.z);
      dummy.rotation.set(0, h.ry, 0);
      dummy.scale.set(h.sx, 1, h.sz);
      dummy.updateMatrix();
      hedgeInst.setMatrixAt(i, dummy.matrix);
      if (h.flower) {
        for (let k = 0; k < 4; k++) {
          const off = -0.35 + (k / 3) * 0.7;
          dummy.position.set(
            h.x + (h.ry ? off * h.sz : 0),
            1.02,
            h.z + (h.ry ? 0 : off * h.sz)
          );
          dummy.scale.set(1, 1, 1);
          dummy.updateMatrix();
          flowerInst.setMatrixAt(flIdx, dummy.matrix);
          flowerInst.setColorAt(flIdx, flwColors[flIdx % flwColors.length]);
          flIdx++;
        }
      }
    });
    hedgeInst.instanceMatrix.needsUpdate = true;
    flowerInst.instanceMatrix.needsUpdate = true;
    if (flowerInst.instanceColor) flowerInst.instanceColor.needsUpdate = true;
    scene.add(hedgeInst, flowerInst);
  }

  // -----------------------------------------------------------------------
  // ARQUITECTURA URBANA VARIADA (Estilo Paseo de la Castellana / Madrid)
  // -----------------------------------------------------------------------
  const bldgMats = [
    new THREE.MeshStandardMaterial({ map: makeFacadePaletteTexture(CONFIG.lighting, isDayMode ? "#94a3b8" : "#111827", "#cbe3f8"), roughness: 0.72, metalness: 0.35 }),
    new THREE.MeshStandardMaterial({ map: makeFacadePaletteTexture(CONFIG.lighting, isDayMode ? "#c8b293" : "#26201f", "#e0f2fe"), roughness: 0.82, metalness: 0.14 }),
    new THREE.MeshStandardMaterial({ map: makeFacadePaletteTexture(CONFIG.lighting, isDayMode ? "#7da1bf" : "#0e1a2e", "#bae6fd"), roughness: 0.38, metalness: 0.68 }),
    new THREE.MeshStandardMaterial({ map: makeFacadePaletteTexture(CONFIG.lighting, isDayMode ? "#b58e76" : "#2b1f22", "#fef3c7"), roughness: 0.85, metalness: 0.12 })
  ];
  const roofCapMat = new THREE.MeshStandardMaterial({ color: isDayMode ? 0x64748b : 0x1e293b, roughness: 0.8 });
  const arcadeGlowMat = new THREE.MeshBasicMaterial({ color: isDayMode ? 0x93c5fd : 0xfde68a, transparent: true, opacity: isDayMode ? 0.38 : 0.62 });

  const cityBlocks = [
    // Oeste (detrás de la Castellana, dejando despejado el corredor de cámara Ciudad)
    [-228, -152, 34, 72, 32, 0], [-232, -96, 30, 96, 30, 2], [-228, -42, 34, 114, 34, 2],
    [-230,  16, 32, 68, 28, 1], [-228,  66, 30, 56, 28, 3], [-228, 168, 34, 48, 28, 1],
    // Norte (detrás del parking y Avenida Concha Espina)
    [-120, -210, 44, 78, 30, 1], [-52, -214, 40, 96, 32, 2], [20, -210, 46, 68, 28, 3],
    [92, -206, 38, 102, 30, 2], [164, -198, 42, 72, 30, 0],
    // Este (detrás de parking Este y Parque Bernabéu)
    [226, -120, 32, 82, 30, 2], [228, -56, 30, 90, 28, 1], [226, 12, 32, 64, 28, 3],
    [226,  68, 30, 52, 28, 1]
  ];
  // Bloques Sur solo si no hay corte transversal (y manteniendo libre x>80,z>110 para cámara Aérea)
  if (!isCutaway) {
    cityBlocks.push(
      [-115, 178, 42, 54, 28, 1], [-54, 182, 40, 62, 28, 3], [8, 180, 44, 48, 28, 0]
    );
  }
  cityBlocks.forEach((bp, idx) => {
    const [bx, bz, bw, bh, bd, mIdx] = bp;
    const bm = new THREE.Mesh(new THREE.BoxGeometry(bw, bh, bd), bldgMats[mIdx % bldgMats.length]);
    bm.position.set(bx, bh / 2 - 0.5, bz);
    bm.castShadow = true;
    scene.add(bm);

    // Ático escalonado y antena en azotea
    const cap = new THREE.Mesh(new THREE.BoxGeometry(bw * 0.68, 4.2, bd * 0.66), roofCapMat);
    cap.position.set(bx, bh + 1.4, bz);
    scene.add(cap);
    if (bh > 82) {
      const ant = new THREE.Mesh(new THREE.CylinderGeometry(0.18, 0.35, 12, 5), poleMat);
      ant.position.set(bx, bh + 9.2, bz);
      scene.add(ant);
      const beacon = new THREE.Mesh(new THREE.SphereGeometry(0.55, 6, 6), new THREE.MeshBasicMaterial({ color: 0xef4444 }));
      beacon.position.set(bx, bh + 15.2, bz);
      scene.add(beacon);
    }

    // Bajos comerciales iluminados a pie de calle (hacia el estadio)
    if (Math.abs(bz) < 170) {
      const arc = new THREE.Mesh(new THREE.PlaneGeometry(bw * 0.88, 4.8), arcadeGlowMat);
      if (bx < -180) { arc.rotation.y = Math.PI / 2; arc.position.set(bx + bw / 2 + 0.08, 2.4, bz); }
      else if (bx > 180) { arc.rotation.y = -Math.PI / 2; arc.position.set(bx - bw / 2 - 0.08, 2.4, bz); }
      else { arc.position.set(bx, 2.4, bz > 0 ? bz - bd / 2 - 0.08 : bz + bd / 2 + 0.08); if (bz > 0) arc.rotation.y = Math.PI; }
      scene.add(arc);
    }

    // Valla publicitaria luminosa en edificios emblemáticos
    if (idx === 1 || idx === 6 || idx === 9) {
      const bbMat = new THREE.MeshBasicMaterial({
        map: makeRoadSignTexture(
          idx === 1 ? "MADRID · CAPITAL" : (idx === 6 ? "TOUR BERNABÉU" : "ESTADIO 365"),
          idx === 1 ? "BIENVENIDOS AL ESTADIO" : (idx === 6 ? "ABIERTO TODOS LOS DÍAS" : "EVENTOS Y CONCIERTOS"),
          idx === 1 ? "#0f172a" : "#1e1b4b",
          "#fbbf24"
        )
      });
      const bb = new THREE.Mesh(new THREE.PlaneGeometry(20, 6.2), bbMat);
      if (bx < -180) { bb.rotation.y = Math.PI / 2; bb.position.set(bx + bw / 2 + 0.2, bh * 0.68, bz); }
      else { bb.position.set(bx, bh * 0.72, bz + bd / 2 + 0.2); }
      scene.add(bb);
    }
  });

  // -----------------------------------------------------------------------
  // ESTACIONAMIENTOS + TRÁFICO URBANO ANIMADO (Coches, Taxis y Autobuses EMT)
  // -----------------------------------------------------------------------
  const parkTex = makeParkingLotTexture();
  const parkMat = new THREE.MeshStandardMaterial({ map: parkTex, roughness: 0.9, metalness: 0.05 });
  const lotConfigs = [
    { x: 174, z: -56, w: 42, d: 82, ry: Math.PI / 2 },  // Lateral Este (sobre Padre Damián)
    { x: -16, z: -160, w: 98, d: 38, ry: 0 }            // Zona Norte (detrás de Concha Espina)
  ];
  const carSpots = [];
  lotConfigs.forEach(lot => {
    const asphalt = new THREE.Mesh(new THREE.PlaneGeometry(lot.w, lot.d), parkMat);
    asphalt.rotation.x = -Math.PI / 2;
    asphalt.rotation.z = lot.ry;
    asphalt.position.set(lot.x, -0.22, lot.z);
    asphalt.receiveShadow = true;
    scene.add(asphalt);

    const boothX = lot.ry === 0 ? lot.x - lot.w / 2 + 3.5 : lot.x - 17;
    const boothZ = lot.ry === 0 ? lot.z + 2.5 : lot.z + lot.d / 2 - 4;
    const booth = new THREE.Mesh(
      new THREE.BoxGeometry(3.2, 3.0, 3.2),
      new THREE.MeshStandardMaterial({ color: 0x1e293b, metalness: 0.5, roughness: 0.4 })
    );
    booth.position.set(boothX, 1.3, boothZ);
    scene.add(booth);
    const bar = new THREE.Mesh(
      new THREE.BoxGeometry(6.5, 0.22, 0.22),
      new THREE.MeshBasicMaterial({ color: 0xf43f5e })
    );
    bar.position.set(boothX + 4.2, 1.4, boothZ);
    scene.add(bar);

    // Tótem luminoso "P" de parking con plazas libres
    const pSignPole = new THREE.Mesh(new THREE.CylinderGeometry(0.18, 0.2, 5.2, 6), poleMat);
    pSignPole.position.set(boothX - 2.0, 2.5, boothZ + 2.2);
    scene.add(pSignPole);
    const pSign = new THREE.Mesh(
      new THREE.BoxGeometry(3.2, 2.4, 0.45),
      new THREE.MeshBasicMaterial({ map: makeRoadSignTexture("P PARKING", "LIBRE: 24", "#0369a1", "#e0f2fe") })
    );
    pSign.position.set(boothX - 2.0, 5.8, boothZ + 2.2);
    scene.add(pSign);

    const isRot = lot.ry !== 0;
    const rows = [-1, 1];
    const countAlong = 10;
    for (let rIdx = 0; rIdx < rows.length; rIdx++) {
      for (let k = 0; k < countAlong; k++) {
        if (rand() < 0.14) continue;
        const offAlong = -0.41 + (k / (countAlong - 1)) * 0.82;
        if (isRot) {
          carSpots.push({
            x: lot.x + rows[rIdx] * 12.2,
            z: lot.z + offAlong * lot.d,
            ry: rows[rIdx] < 0 ? 0 : Math.PI
          });
        } else {
          carSpots.push({
            x: lot.x + offAlong * lot.w,
            z: lot.z + rows[rIdx] * 11.2,
            ry: rows[rIdx] < 0 ? Math.PI / 2 : -Math.PI / 2
          });
        }
      }
    }
  });

  // Tráfico móvil por las avenidas (InstancedMesh)
  const trafficCars = [];
  for (let ti = 0; ti < 10; ti++) {
    const northBound = ti < 5;
    trafficCars.push({
      axis: "z",
      laneX: northBound ? -136.5 : -159.5,
      pos: -180 + ((ti % 5) / 5) * 360,
      dir: northBound ? -1 : 1,
      speed: 11 + rand() * 5,
      isTaxi: ti === 2 || ti === 7,
      ry: northBound ? Math.PI / 2 : -Math.PI / 2
    });
  }
  for (let ti = 0; ti < 8; ti++) {
    const eastBound = ti < 4;
    trafficCars.push({
      axis: "x",
      laneZ: eastBound ? -118.5 : -129.5,
      pos: -195 + ((ti % 4) / 4) * 390,
      dir: eastBound ? 1 : -1,
      speed: 10 + rand() * 4.5,
      isTaxi: ti === 1,
      ry: eastBound ? 0 : Math.PI
    });
  }
  for (let ti = 0; ti < 4; ti++) {
    trafficCars.push({
      axis: "z",
      laneX: ti < 2 ? 142.5 : 133.5,
      pos: -160 + (ti % 2) * 180,
      dir: ti < 2 ? -1 : 1,
      speed: 9.5 + rand() * 3,
      isTaxi: ti === 0,
      ry: ti < 2 ? Math.PI / 2 : -Math.PI / 2
    });
  }
  if (!isCutaway) {
    for (let ti = 0; ti < 4; ti++) {
      trafficCars.push({
        axis: "x",
        laneZ: ti < 2 ? 126.5 : 117.5,
        pos: -180 + (ti % 2) * 185,
        dir: ti < 2 ? 1 : -1,
        speed: 9.0 + rand() * 3,
        isTaxi: ti === 3,
        ry: ti < 2 ? 0 : Math.PI
      });
    }
  }

  const totalCars = carSpots.length + trafficCars.length;
  let carBodyInst = null, carCabinInst = null, carHeadInst = null, carTailInst = null;
  const carPalette = [
    new THREE.Color(0xf8fafc), new THREE.Color(0x1f2937), new THREE.Color(0x3b82f6),
    new THREE.Color(0x94a3b8), new THREE.Color(0xdc2626), new THREE.Color(0x475569),
    new THREE.Color(0x0f172a), new THREE.Color(0xca8a04)
  ];
  if (totalCars > 0) {
    carBodyInst = new THREE.InstancedMesh(
      new THREE.BoxGeometry(4.4, 1.05, 2.0),
      new THREE.MeshStandardMaterial({ color: 0xffffff, metalness: 0.58, roughness: 0.34 }),
      totalCars
    );
    carCabinInst = new THREE.InstancedMesh(
      new THREE.BoxGeometry(2.35, 0.85, 1.75),
      new THREE.MeshStandardMaterial({ color: 0x111827, metalness: 0.72, roughness: 0.2 }),
      totalCars
    );
    carHeadInst = new THREE.InstancedMesh(
      new THREE.BoxGeometry(0.18, 0.26, 1.55),
      new THREE.MeshBasicMaterial({ color: isDayMode ? 0xe2e8f0 : 0xfef08a }),
      totalCars
    );
    carTailInst = new THREE.InstancedMesh(
      new THREE.BoxGeometry(0.18, 0.24, 1.55),
      new THREE.MeshBasicMaterial({ color: isDayMode ? 0x991b1b : 0xef4444 }),
      totalCars
    );
  }
  function placeCarInstance(idx, x, z, ry, col) {
    if (!carBodyInst) return;
    dummy.position.set(x, 0.45, z);
    dummy.rotation.set(0, ry, 0);
    dummy.scale.set(1, 1, 1);
    dummy.updateMatrix();
    carBodyInst.setMatrixAt(idx, dummy.matrix);
    if (col) carBodyInst.setColorAt(idx, col);

    dummy.position.set(x - Math.cos(ry) * 0.25, 1.3, z + Math.sin(ry) * 0.25);
    dummy.updateMatrix();
    carCabinInst.setMatrixAt(idx, dummy.matrix);

    dummy.position.set(x + Math.cos(ry) * 2.22, 0.48, z - Math.sin(ry) * 2.22);
    dummy.updateMatrix();
    carHeadInst.setMatrixAt(idx, dummy.matrix);

    dummy.position.set(x - Math.cos(ry) * 2.22, 0.48, z + Math.sin(ry) * 2.22);
    dummy.updateMatrix();
    carTailInst.setMatrixAt(idx, dummy.matrix);
  }
  if (totalCars > 0) {
    carSpots.forEach((sp, i) => placeCarInstance(i, sp.x, sp.z, sp.ry, carPalette[i % carPalette.length]));
    trafficCars.forEach((tc, ti) => {
      const idx = carSpots.length + ti;
      const col = tc.isTaxi ? new THREE.Color(0xfacc15) : carPalette[(ti + 2) % carPalette.length];
      const cx = tc.axis === "x" ? tc.pos : tc.laneX;
      const cz = tc.axis === "z" ? tc.pos : tc.laneZ;
      placeCarInstance(idx, cx, cz, tc.ry, col);
    });
    [carBodyInst, carCabinInst, carHeadInst, carTailInst].forEach(m => {
      m.instanceMatrix.needsUpdate = true;
      scene.add(m);
    });
    if (carBodyInst.instanceColor) carBodyInst.instanceColor.needsUpdate = true;
  }

  // Autobuses de equipos y autobús urbano EMT
  [
    { x: -120, z: -62, color: 0xf8fafc, stripe: 0xfbbf24 },
    { x: -120, z: -84, color: 0x1e3a8a, stripe: 0x38bdf8 },
    { x:  146, z:  -6, color: 0x0284c7, stripe: 0xf8fafc }
  ].forEach(bs => {
    const bus = new THREE.Group();
    const body = new THREE.Mesh(
      new THREE.BoxGeometry(3.2, 3.6, 12.2),
      new THREE.MeshStandardMaterial({ color: bs.color, metalness: 0.45, roughness: 0.38 })
    );
    body.position.y = 1.85;
    const stripe = new THREE.Mesh(new THREE.BoxGeometry(3.28, 0.5, 11.8), new THREE.MeshBasicMaterial({ color: bs.stripe }));
    stripe.position.y = 1.35;
    const win = new THREE.Mesh(
      new THREE.BoxGeometry(3.26, 1.25, 10.6),
      new THREE.MeshStandardMaterial({ color: 0x0f172a, metalness: 0.85, roughness: 0.15 })
    );
    win.position.y = 2.65;
    bus.add(body, stripe, win);
    bus.position.set(bs.x, 0, bs.z);
    scene.add(bus);
  });

  // -----------------------------------------------------------------------
  // LOCALES COMERCIALES, METRO, FARMACIA, KIOSCO PRENSA Y MOBILIARIO URBANO
  // -----------------------------------------------------------------------
  const shops = [
    { name: "TIENDA OFICIAL RM", sub: "CAMISETAS · TOUR", x: -108, z: -56, w: 20, d: 8.5, ry: Math.PI / 2, bg: "#0f2c66", acc: "#fbbf24", stripe: "#1d4ed8", umbrellas: false },
    { name: "TAQUILLAS",         sub: "ENTRADAS · ABONOS", x: -108, z:  54, w: 17, d: 7.5, ry: Math.PI / 2, bg: "#1e293b", acc: "#38bdf8", stripe: "#0284c7", umbrellas: false },
    { name: "FOOD MARKET",       sub: "TAPAS · BURGERS",   x:   56, z: -96, w: 22, d: 8.5, ry: 0,           bg: "#7c2d12", acc: "#f59e0b", stripe: "#b45309", umbrellas: true },
    { name: "CAFÉ BERNABÉU",     sub: "CAFÉ · BRUNCH",     x:  -52, z: -96, w: 18, d: 8.0, ry: 0,           bg: "#14532d", acc: "#fde047", stripe: "#15803d", umbrellas: true },
    { name: "TAPAS & SKY BAR",   sub: "RESTAURANTE",       x:    4, z: -96, w: 18, d: 8.0, ry: 0,           bg: "#451a03", acc: "#fb923c", stripe: "#9a3412", umbrellas: true },
    { name: "MERCHANDISING",     sub: "SOUVENIRS",         x:  114, z: -56, w: 16, d: 7.5, ry: -Math.PI / 2, bg: "#4c1d95", acc: "#e879f9", stripe: "#7e22ce", umbrellas: false },
    { name: "MUSEO TOUR",        sub: "15 COPAS DE EUROPA", x: 114, z:  48, w: 17, d: 7.5, ry: -Math.PI / 2, bg: "#172554", acc: "#fde047", stripe: "#1e3a8a", umbrellas: false },
    { name: "FARMACIA 24H",      sub: "ÓPTICA · SALUD",    x: -175, z: -102, w: 15, d: 7.5, ry: 0,          bg: "#064e3b", acc: "#4ade80", stripe: "#10b981", umbrellas: false, pharmacy: true },
    { name: "HELADERÍA",         sub: "ARTESANAL · CAFÉ",  x: -175, z:  82, w: 14, d: 7.0, ry: Math.PI / 2, bg: "#831843", acc: "#f9a8d4", stripe: "#be185d", umbrellas: true }
  ];
  if (!isCutaway) {
    shops.push(
      { name: "FAN ZONE PUB", sub: "PANTALLAS GIGANTES", x: -46, z: 96, w: 18, d: 7.5, ry: Math.PI, bg: "#1e1b4b", acc: "#38bdf8", stripe: "#312e81", umbrellas: true },
      { name: "KIOSCO PRENSA", sub: "DIARIOS · AGUA",    x:  52, z: 96, w: 12, d: 6.2, ry: Math.PI, bg: "#065f46", acc: "#fde047", stripe: "#047857", umbrellas: false }
    );
  }

  const shopWallMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.62, metalness: 0.32 });
  const glassGlowMat = new THREE.MeshBasicMaterial({
    color: isDayMode ? 0xcbe3f7 : 0xfde68a,
    transparent: true, opacity: isDayMode ? 0.68 : 0.82
  });
  const umbrellaMat = new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.8 });
  const tableMat = new THREE.MeshStandardMaterial({ color: 0x78350f, roughness: 0.72 });

  shops.forEach(sh => {
    const sg = new THREE.Group();
    const body = new THREE.Mesh(new THREE.BoxGeometry(sh.w, 5.4, sh.d), shopWallMat);
    body.position.y = 2.7; body.castShadow = true; body.receiveShadow = true;
    sg.add(body);

    const win = new THREE.Mesh(new THREE.PlaneGeometry(sh.w - 2.2, 2.8), glassGlowMat);
    win.position.set(0, 2.0, sh.d / 2 + 0.06);
    sg.add(win);

    // Toldo a rayas procedural
    const awnMat = new THREE.MeshStandardMaterial({
      map: makeAwningStripeTexture(sh.stripe, "#f8fafc"), roughness: 0.72
    });
    const awning = new THREE.Mesh(new THREE.BoxGeometry(sh.w + 0.6, 0.36, 3.0), awnMat);
    awning.position.set(0, 3.68, sh.d / 2 + 1.25);
    awning.rotation.x = 0.24;
    sg.add(awning);

    const signMat = new THREE.MeshBasicMaterial({ map: makeShopSignTexture(sh.name, sh.bg, sh.acc, sh.sub) });
    const sign = new THREE.Mesh(new THREE.PlaneGeometry(sh.w - 1.0, 1.78), signMat);
    sign.position.set(0, 4.92, sh.d / 2 + 0.1);
    sg.add(sign);

    // Cruz verde luminosa en Farmacia 24H
    if (sh.pharmacy) {
      const crossMat = new THREE.MeshBasicMaterial({ color: 0x22c55e });
      const ch = new THREE.Mesh(new THREE.BoxGeometry(2.2, 0.65, 0.35), crossMat);
      ch.position.set(sh.w / 2 + 1.1, 4.2, sh.d / 2);
      const cv = new THREE.Mesh(new THREE.BoxGeometry(0.65, 2.2, 0.35), crossMat);
      cv.position.set(sh.w / 2 + 1.1, 4.2, sh.d / 2);
      sg.add(ch, cv);
    }

    // Terrazas con sombrillas, mesas y sillas
    if (sh.umbrellas) {
      [-5.6, 0, 5.6].forEach(ux => {
        const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.09, 0.09, 2.8, 6), poleMat);
        pole.position.set(ux, 1.4, sh.d / 2 + 5.2);
        const top = new THREE.Mesh(new THREE.ConeGeometry(2.2, 0.85, 8), umbrellaMat);
        top.position.set(ux, 2.85, sh.d / 2 + 5.2);
        const table = new THREE.Mesh(new THREE.CylinderGeometry(0.85, 0.85, 0.12, 8), tableMat);
        table.position.set(ux, 0.85, sh.d / 2 + 5.2);
        const leg = new THREE.Mesh(new THREE.CylinderGeometry(0.1, 0.14, 0.85, 6), poleMat);
        leg.position.set(ux, 0.42, sh.d / 2 + 5.2);
        sg.add(pole, top, table, leg);
      });
    }

    sg.position.set(sh.x, -0.25, sh.z);
    sg.rotation.y = sh.ry;
    scene.add(sg);
  });

  // Estación de Metro Madrid ("Santiago Bernabéu L10") con rombo luminoso
  const metroGrp = new THREE.Group();
  const metroRoof = new THREE.Mesh(
    new THREE.BoxGeometry(10.5, 0.55, 6.2),
    new THREE.MeshStandardMaterial({ color: 0x0f172a, metalness: 0.72, roughness: 0.25 })
  );
  metroRoof.position.y = 3.8;
  metroGrp.add(metroRoof);
  [[-4.8, -2.6], [4.8, -2.6], [-4.8, 2.6], [4.8, 2.6]].forEach(p => {
    const col = new THREE.Mesh(new THREE.CylinderGeometry(0.22, 0.24, 3.8, 6), poleMat);
    col.position.set(p[0], 1.9, p[1]);
    metroGrp.add(col);
  });
  const metroGlass = new THREE.Mesh(
    new THREE.BoxGeometry(9.6, 2.6, 0.2),
    new THREE.MeshBasicMaterial({ color: 0x1e3a8a, transparent: true, opacity: 0.55 })
  );
  metroGlass.position.set(0, 1.3, -2.6);
  metroGrp.add(metroGlass);
  const metroPole = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.18, 7.6, 6), poleMat);
  metroPole.position.set(-5.6, 3.8, 0);
  metroGrp.add(metroPole);
  const metroDiamondMat = new THREE.MeshBasicMaterial({
    map: makeMetroDiamondTexture(), transparent: true, side: THREE.DoubleSide
  });
  const metroDiamond = new THREE.Mesh(new THREE.PlaneGeometry(4.4, 4.4), metroDiamondMat);
  metroDiamond.position.set(-5.6, 8.2, 0);
  metroDiamond.rotation.y = Math.PI / 2;
  metroGrp.add(metroDiamond);
  metroGrp.position.set(-122, -0.25, -4);
  metroGrp.rotation.y = Math.PI / 2;
  scene.add(metroGrp);

  // Marquesina de autobús EMT + bancada de bicis eléctricas BiciMAD
  const busStop = new THREE.Group();
  const bsRoof = new THREE.Mesh(new THREE.BoxGeometry(2.6, 0.25, 8.5), new THREE.MeshStandardMaterial({ color: 0x0f172a, metalness: 0.7 }));
  bsRoof.position.y = 3.0;
  const bsBack = new THREE.Mesh(new THREE.BoxGeometry(0.18, 2.8, 8.2), new THREE.MeshBasicMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.35 }));
  bsBack.position.set(1.1, 1.4, 0);
  const bsSign = new THREE.Mesh(new THREE.BoxGeometry(0.35, 1.5, 1.2), new THREE.MeshBasicMaterial({ map: makeRoadSignTexture("EMT", "L14·L27·L150", "#1d4ed8", "#f8fafc") }));
  bsSign.position.set(-0.9, 3.6, 4.6);
  busStop.add(bsRoof, bsBack, bsSign);
  busStop.position.set(-127.5, -0.25, 32);
  scene.add(busStop);

  // Bancos de madera en el Parque Bernabéu y plaza Oeste
  const benchCoords = [
    [164, 30, 0], [186, 30, 0], [164, 62, 0], [186, 62, 0],
    [-122, -26, Math.PI / 2], [-122, 22, Math.PI / 2],
    [-28, -90, 0], [28, -90, 0]
  ];
  const benchInst = new THREE.InstancedMesh(new THREE.BoxGeometry(3.2, 0.65, 1.0), tableMat, benchCoords.length);
  benchCoords.forEach((bc, i) => {
    dummy.position.set(bc[0], 0.35, bc[1]);
    dummy.rotation.set(0, bc[2], 0);
    dummy.scale.set(1, 1, 1);
    dummy.updateMatrix();
    benchInst.setMatrixAt(i, dummy.matrix);
  });
  benchInst.instanceMatrix.needsUpdate = true;
  scene.add(benchInst);

  // -----------------------------------------------------------------------
  // SEÑALÉTICA URBANA Y DEL ESTADIO (Semáforos animados, pórticos, mupis, puertas)
  // -----------------------------------------------------------------------
  const trafficLights = [];
  function addTrafficLight(lx, lz, rotY, phaseOffset) {
    const g = new THREE.Group();
    const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.14, 0.16, 6.2, 6), poleMat);
    pole.position.y = 3.1;
    const arm = new THREE.Mesh(new THREE.BoxGeometry(3.6, 0.18, 0.18), poleMat);
    arm.position.set(1.6, 5.9, 0);
    const box = new THREE.Mesh(new THREE.BoxGeometry(0.75, 2.0, 0.55), new THREE.MeshStandardMaterial({ color: 0x111827 }));
    box.position.set(3.2, 5.4, 0);
    const rMat = new THREE.MeshBasicMaterial({ color: 0xef4444 });
    const yMat = new THREE.MeshBasicMaterial({ color: 0x3f3f46 });
    const gMat = new THREE.MeshBasicMaterial({ color: 0x14532d });
    const rB = new THREE.Mesh(new THREE.SphereGeometry(0.22, 6, 6), rMat); rB.position.set(3.2, 6.0, 0.28);
    const yB = new THREE.Mesh(new THREE.SphereGeometry(0.22, 6, 6), yMat); yB.position.set(3.2, 5.4, 0.28);
    const gB = new THREE.Mesh(new THREE.SphereGeometry(0.22, 6, 6), gMat); gB.position.set(3.2, 4.8, 0.28);
    g.add(pole, arm, box, rB, yB, gB);
    g.position.set(lx, -0.25, lz);
    g.rotation.y = rotY;
    scene.add(g);
    trafficLights.push({ rMat: rMat, yMat: yMat, gMat: gMat, phase: phaseOffset });
  }
  addTrafficLight(-130, -109, Math.PI, 0.0);
  addTrafficLight(-165, -138, 0.0, 3.14);
  addTrafficLight(127, -109, 0.0, 1.5);
  if (!isCutaway) addTrafficLight(-130, 108, Math.PI, 2.2);

  // Pórtico señalizador sobre Paseo de la Castellana
  const gantry = new THREE.Group();
  const gpL = new THREE.Mesh(new THREE.CylinderGeometry(0.28, 0.32, 9.6, 8), poleMat);
  gpL.position.set(-18.5, 4.8, 0);
  const gpR = gpL.clone(); gpR.position.x = 18.5;
  const gBeam = new THREE.Mesh(new THREE.BoxGeometry(38, 0.7, 0.7), poleMat);
  gBeam.position.set(0, 9.4, 0);
  const gSignL = new THREE.Mesh(
    new THREE.BoxGeometry(14.5, 3.2, 0.45),
    new THREE.MeshBasicMaterial({ map: makeRoadSignTexture("ESTADIO BERNABÉU", "PUERTAS 1–4  →", "#0c4a6e", "#f8fafc") })
  );
  gSignL.position.set(-8.2, 9.6, 0.5);
  const gSignR = new THREE.Mesh(
    new THREE.BoxGeometry(13.5, 3.2, 0.45),
    new THREE.MeshBasicMaterial({ map: makeRoadSignTexture("PASEO CASTELLANA", "PARKING P  ↑  ·  METRO", "#14532d", "#f8fafc") })
  );
  gSignR.position.set(8.2, 9.6, 0.5);
  gantry.add(gpL, gpR, gBeam, gSignL, gSignR);
  gantry.position.set(-148, -0.25, 22);
  scene.add(gantry);

  // Tótems / mupis informativos en la plaza con mini-plano
  [
    { x: -116, z: -12, ry: Math.PI / 2, title: "ESTADIO", lines: ["↑ PUERTAS 1–4", "← TIENDA OFICIAL", "→ TAQUILLAS", "↓ METRO L10"] },
    { x:   28, z: -90, ry: 0,           title: "PLAZA NORTE", lines: ["↑ FOOD MARKET", "← CAFÉ BERNABÉU", "→ PARKING P", "↓ FAN ZONE"] },
    { x:  124, z:  28, ry: -Math.PI / 2, title: "PARQUE E.", lines: ["→ ESTANQUE", "← MUSEO TOUR", "↑ PARKING ESTE", "↓ SALIDA"] }
  ].forEach(tt => {
    const tBox = new THREE.Mesh(
      new THREE.BoxGeometry(2.6, 5.2, 0.45),
      new THREE.MeshBasicMaterial({ map: makeTotemMapTexture(tt.title, tt.lines, "#fbbf24") })
    );
    tBox.position.set(tt.x, 2.6, tt.z);
    tBox.rotation.y = tt.ry;
    scene.add(tBox);
  });

  // Arcos de señalética de Puertas del Estadio
  const gates = [
    { label: "PUERTA 1 · OESTE", sub: "ACCESO GENERAL", x: -102, z: -26, ry: Math.PI / 2 },
    { label: "PUERTA 2 · NORTE", sub: "FONDO NORTE",    x:    0, z: -83, ry: Math.PI },
    { label: "PUERTA 3 · ESTE",  sub: "MUSEO · TOUR",   x:  102, z: -26, ry: -Math.PI / 2 }
  ];
  if (!isCutaway) {
    gates.push({ label: "PUERTA 4 · SUR", sub: "ACCESO VIP", x: 0, z: 83, ry: 0 });
  }
  gates.forEach(gt => {
    const arch = new THREE.Group();
    const p1 = new THREE.Mesh(new THREE.BoxGeometry(0.65, 5.4, 0.65), poleMat); p1.position.set(-4.6, 2.7, 0);
    const p2 = p1.clone(); p2.position.x = 4.6;
    const hdr = new THREE.Mesh(
      new THREE.BoxGeometry(10.0, 2.0, 0.65),
      new THREE.MeshBasicMaterial({ map: makeRoadSignTexture(gt.label, gt.sub, "#0f2c66", "#fde047") })
    );
    hdr.position.set(0, 5.6, 0);
    arch.add(p1, p2, hdr);
    arch.position.set(gt.x, -0.25, gt.z);
    arch.rotation.y = gt.ry;
    scene.add(arch);
  });

  // -----------------------------------------------------------------------
  // HINCHAS Y PEATONES EXTERIORES (Caminando orientados, filas, bufandas y banderas)
  // -----------------------------------------------------------------------
  const pedData = [];
  const extFlagData = [];
  const targetPeds = isCutaway ? 200 : 320;
  for (let i = 0; i < targetPeds; i++) {
    let px = 0, pz = 0, isWalker = false, axis = 0, span = 0, speed = 0, fanRole = "crowd";
    if (i < 110) {
      isWalker = true;
      fanRole = "walker";
      axis = i % 2;
      if (axis === 0) {
        px = -127.6 + (rand() - 0.5) * 2.2;
        pz = -120 + rand() * 240;
        span = 34 + rand() * 26;
      } else {
        px = -90 + rand() * 180;
        pz = -92 + (rand() - 0.5) * 8;
        span = 26 + rand() * 22;
      }
      speed = 0.22 + rand() * 0.16;
    } else if (i < 195) {
      // Colas ordenadas frente a tiendas, taquillas, metro y food market
      const sh = shops[i % shops.length];
      const qIdx = Math.floor(i / shops.length) % 6;
      const sideX = Math.sin(sh.ry);
      const sideZ = Math.cos(sh.ry);
      px = sh.x + sideX * (sh.d / 2 + 2.8 + qIdx * 1.45) + (rand() - 0.5) * 1.6;
      pz = sh.z + sideZ * (sh.d / 2 + 2.8 + qIdx * 1.45) + (rand() - 0.5) * 1.6;
      fanRole = "queue";
    } else if (i < 260) {
      // Fan zones exteriores animando con bufandas/banderas
      const zone = i % 2 === 0 ? { x: -116, z: 12 } : { x: -18, z: -98 };
      const ang = rand() * Math.PI * 2;
      const rad = 2.0 + rand() * 9.5;
      px = zone.x + Math.cos(ang) * rad;
      pz = zone.z + Math.sin(ang) * rad;
      fanRole = "cheering";
      if (i % 4 === 0) extFlagData.push({ x: px, z: pz, phase: rand() * 6.28, colorIdx: i % 3 });
    } else {
      // Visitantes paseando por el Parque Bernabéu y bulevar Oeste
      px = i % 3 === 0 ? (-182 + (rand() - 0.5) * 12) : (156 + rand() * 34);
      pz = i % 3 === 0 ? (-70 + rand() * 130) : (12 + rand() * 66);
      if (Math.hypot(px - parkCenter.x, pz - parkCenter.z) < 13.0) px += 14.0;
      fanRole = "park";
    }
    if (isCutaway && pz > 34 && Math.abs(px) < 96) continue;
    pedData.push({
      bx: px, bz: pz, isWalker: isWalker, axis: axis, span: span, speed: speed,
      role: fanRole, phase: rand() * Math.PI * 2, scale: 0.88 + rand() * 0.24
    });
  }

  const pedCount = pedData.length;
  let pedBodyInst = null, pedHeadInst = null;
  if (pedCount > 0) {
    pedBodyInst = new THREE.InstancedMesh(
      new THREE.CylinderGeometry(0.32, 0.36, 1.32, 6),
      new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.72 }),
      pedCount
    );
    pedHeadInst = new THREE.InstancedMesh(
      new THREE.SphereGeometry(0.24, 6, 6),
      new THREE.MeshStandardMaterial({ color: 0xe5b899, roughness: 0.75 }),
      pedCount
    );
    const pedPalette = [
      new THREE.Color(0xf8fafc), new THREE.Color(0xf8fafc), new THREE.Color(0x1d4ed8),
      new THREE.Color(0x0f172a), new THREE.Color(0xfbbf24), new THREE.Color(0xe11d48),
      new THREE.Color(0x0ea5e9), new THREE.Color(0xdbeafe)
    ];
    pedData.forEach((pd, i) => {
      dummy.position.set(pd.bx, 0.65 * pd.scale, pd.bz);
      dummy.rotation.set(0, 0, 0);
      dummy.scale.set(pd.scale, pd.scale, pd.scale);
      dummy.updateMatrix();
      pedBodyInst.setMatrixAt(i, dummy.matrix);
      pedBodyInst.setColorAt(i, pedPalette[i % pedPalette.length]);
      dummy.position.set(pd.bx, 1.54 * pd.scale, pd.bz);
      dummy.updateMatrix();
      pedHeadInst.setMatrixAt(i, dummy.matrix);
    });
    pedBodyInst.instanceMatrix.needsUpdate = true;
    if (pedBodyInst.instanceColor) pedBodyInst.instanceColor.needsUpdate = true;
    pedHeadInst.instanceMatrix.needsUpdate = true;
    scene.add(pedBodyInst, pedHeadInst);
  }

  // Banderas / bufandas ondeando en las Fan Zones exteriores
  let extFlagInst = null;
  if (extFlagData.length > 0) {
    extFlagInst = new THREE.InstancedMesh(
      new THREE.PlaneGeometry(1.5, 0.9),
      new THREE.MeshBasicMaterial({ color: 0xffffff, side: THREE.DoubleSide }),
      extFlagData.length
    );
    const flagCols = [new THREE.Color(0xf8fafc), new THREE.Color(0x38bdf8), new THREE.Color(0xfbbf24)];
    extFlagData.forEach((fd, i) => {
      extFlagInst.setColorAt(i, flagCols[fd.colorIdx % flagCols.length]);
      const pMesh = new THREE.Mesh(new THREE.CylinderGeometry(0.04, 0.04, 3.2, 5), poleMat);
      pMesh.position.set(fd.x, 1.6, fd.z);
      scene.add(pMesh);
    });
    if (extFlagInst.instanceColor) extFlagInst.instanceColor.needsUpdate = true;
    scene.add(extFlagInst);
  }

  // -----------------------------------------------------------------------
  // ANIMALES: Bandada de aves en vuelo, palomas en la plaza, patos en estanque,
  // perros paseando y ardillas en el parque
  // -----------------------------------------------------------------------
  // (1) Bandada de aves volando sobre la ciudad y el estadio abierto
  const birdCount = 34;
  const birdData = [];
  const birdWingL = new THREE.InstancedMesh(
    new THREE.BoxGeometry(1.15, 0.08, 0.42),
    new THREE.MeshBasicMaterial({ color: isDayMode ? 0xf8fafc : 0xe2e8f0 }),
    birdCount
  );
  const birdWingR = new THREE.InstancedMesh(
    new THREE.BoxGeometry(1.15, 0.08, 0.42),
    new THREE.MeshBasicMaterial({ color: isDayMode ? 0xf1f5f9 : 0xcbd5e1 }),
    birdCount
  );
  for (let i = 0; i < birdCount; i++) {
    birdData.push({
      radius: 48 + rand() * 115,
      alt: 58 + rand() * 34,
      speed: 0.16 + rand() * 0.14,
      phase: rand() * Math.PI * 2,
      centerX: i < 18 ? 0 : 120,
      centerZ: i < 18 ? 0 : 10,
      flapSpeed: 6.5 + rand() * 3.0
    });
  }
  scene.add(birdWingL, birdWingR);

  // (2) Palomas picoteando por la plaza y el Parque Bernabéu
  const pigeonData = [];
  const pigeonCoords = [
    [-118, -10], [-119, -8], [-117, -9], [-121, 14], [-120, 15.5],
    [162, 42], [163, 44], [161, 45], [186, 48], [185, 49.5],
    [-46, -86], [-45, -85], [52, -86], [53, -84]
  ];
  const pigeonInst = new THREE.InstancedMesh(
    new THREE.SphereGeometry(0.28, 6, 6),
    new THREE.MeshStandardMaterial({ color: 0x94a3b8, roughness: 0.8 }),
    pigeonCoords.length
  );
  pigeonCoords.forEach((pc, i) => {
    pigeonData.push({ bx: pc[0], bz: pc[1], phase: rand() * 6.28 });
  });
  scene.add(pigeonInst);

  // (3) Patos nadando en el estanque del Parque Bernabéu
  const duckCount = 8;
  const duckData = [];
  const duckBodyInst = new THREE.InstancedMesh(
    new THREE.BoxGeometry(0.85, 0.38, 0.52),
    new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.7 }),
    duckCount
  );
  const duckHeadInst = new THREE.InstancedMesh(
    new THREE.SphereGeometry(0.22, 6, 6),
    new THREE.MeshStandardMaterial({ color: 0x15803d, roughness: 0.65 }),
    duckCount
  );
  const duckColors = [new THREE.Color(0xf8fafc), new THREE.Color(0x92400e), new THREE.Color(0xfef3c7), new THREE.Color(0x78350f)];
  for (let i = 0; i < duckCount; i++) {
    duckData.push({
      rx: 3.4 + (i % 4) * 1.45,
      rz: 2.8 + (i % 4) * 1.25,
      speed: (i % 2 === 0 ? 1 : -1) * (0.28 + rand() * 0.14),
      phase: (i / duckCount) * Math.PI * 2
    });
    duckBodyInst.setColorAt(i, duckColors[i % duckColors.length]);
  }
  if (duckBodyInst.instanceColor) duckBodyInst.instanceColor.needsUpdate = true;
  scene.add(duckBodyInst, duckHeadInst);

  // (4) Perros paseando por la Castellana y el Parque Bernabéu (rutas despejadas)
  const dogData = [
    { x: -127.2, z: 24, axis: "z", span: 16, speed: 0.24, phase: 0.4, color: 0xd97706 },
    { x: -127.2, z: -32, axis: "z", span: 16, speed: 0.25, phase: 2.1, color: 0xf8fafc },
    { x: -179, z: -18, axis: "z", span: 28, speed: 0.20, phase: 1.2, color: 0x78350f },
    { x: 162, z: 24, axis: "x", span: 12, speed: 0.30, phase: 0.9, color: 0xca8a04 },
    { x: 168, z: 72, axis: "x", span: 14, speed: 0.26, phase: 3.5, color: 0x1f2937 },
    { x: -18, z: -88, axis: "x", span: 22, speed: 0.24, phase: 1.8, color: 0xb45309 }
  ];
  const dogGroups = dogData.map(dd => {
    const dg = new THREE.Group();
    const dMat = new THREE.MeshStandardMaterial({ color: dd.color, roughness: 0.85 });
    const body = new THREE.Mesh(new THREE.BoxGeometry(0.95, 0.48, 0.42), dMat); body.position.y = 0.45;
    const head = new THREE.Mesh(new THREE.BoxGeometry(0.38, 0.34, 0.34), dMat); head.position.set(0.54, 0.72, 0);
    const tail = new THREE.Mesh(new THREE.BoxGeometry(0.35, 0.12, 0.12), dMat); tail.position.set(-0.62, 0.62, 0); tail.rotation.z = 0.55;
    dg.add(body, head, tail);
    scene.add(dg);
    return { group: dg, tail: tail, data: dd };
  });

  // (5) Ardillas jugueteando cerca de los árboles del parque
  const squirrelData = [
    { bx: 160, bz: 15, phase: 0.3 }, { bx: 189, bz: 16, phase: 1.9 },
    { bx: 160, bz: 75, phase: 2.7 }, { bx: -179, bz: 10, phase: 4.1 }
  ];
  const squirrelInst = new THREE.InstancedMesh(
    new THREE.BoxGeometry(0.45, 0.30, 0.25),
    new THREE.MeshStandardMaterial({ color: 0x9a3412, roughness: 0.85 }),
    squirrelData.length
  );
  scene.add(squirrelInst);

  // -----------------------------------------------------------------------
  // BÓVEDA SUBTERRÁNEA DEL HIPOGEO ULTRADETALLADA
  // -----------------------------------------------------------------------
  const vaultDarkFloorMat = new THREE.MeshStandardMaterial({
    map: makeConcreteTexture(6, 4, true),
    bumpMap: concreteBump,
    bumpScale: 0.12,
    roughness: 0.85,
    metalness: 0.12
  });
  const vaultWallMat = new THREE.MeshStandardMaterial({
    map: makeConcreteTexture(5, 2, true),
    bumpMap: concreteBump,
    bumpScale: 0.12,
    roughness: 0.82,
    metalness: 0.10,
    side: THREE.FrontSide
  });

  const hypogeumGroup = new THREE.Group();
  scene.add(hypogeumGroup);

  const VAULT_W = 114;
  const VAULT_D = 74;
  const VAULT_H = 31.5;

  const vaultFloor = new THREE.Mesh(new THREE.BoxGeometry(VAULT_W, 1.2, VAULT_D), vaultDarkFloorMat);
  vaultFloor.position.set(0, -VAULT_H - 0.6, 0);
  vaultFloor.receiveShadow = true;
  hypogeumGroup.add(vaultFloor);

  const backWall = new THREE.Mesh(new THREE.BoxGeometry(VAULT_W, VAULT_H, 1.4), vaultWallMat);
  backWall.position.set(0, -VAULT_H / 2, -VAULT_D / 2 - 0.7);
  backWall.receiveShadow = true;
  hypogeumGroup.add(backWall);

  const leftWall = new THREE.Mesh(new THREE.BoxGeometry(1.4, VAULT_H, VAULT_D), vaultWallMat);
  leftWall.position.set(-VAULT_W / 2 - 0.7, -VAULT_H / 2, 0);
  hypogeumGroup.add(leftWall);

  const rightWall = new THREE.Mesh(new THREE.BoxGeometry(1.4, VAULT_H, VAULT_D), vaultWallMat);
  rightWall.position.set(VAULT_W / 2 + 0.7, -VAULT_H / 2, 0);
  hypogeumGroup.add(rightWall);

  if (!isCutaway) {
    const frontWall = new THREE.Mesh(new THREE.BoxGeometry(VAULT_W, VAULT_H, 1.4), vaultWallMat);
    frontWall.position.set(0, -VAULT_H / 2, VAULT_D / 2 + 0.7);
    hypogeumGroup.add(frontWall);
  }

  const rulerMat = new THREE.MeshBasicMaterial({ map: makeDepthRulerTexture() });
  const rulerLeft = new THREE.Mesh(new THREE.PlaneGeometry(9.5, VAULT_H), rulerMat);
  rulerLeft.position.set(-22, -VAULT_H / 2, -VAULT_D / 2 + 0.15);
  hypogeumGroup.add(rulerLeft);
  const rulerRight = new THREE.Mesh(new THREE.PlaneGeometry(9.5, VAULT_H), rulerMat);
  rulerRight.position.set(22, -VAULT_H / 2, -VAULT_D / 2 + 0.15);
  hypogeumGroup.add(rulerRight);

  const pillarMat = new THREE.MeshStandardMaterial({ color: 0x3b475c, roughness: 0.68, metalness: 0.35 });
  for (let px = -46; px <= 46; px += 23) {
    const pil = new THREE.Mesh(new THREE.BoxGeometry(1.8, VAULT_H, 2.2), pillarMat);
    pil.position.set(px, -VAULT_H / 2, -VAULT_D / 2 + 0.9);
    hypogeumGroup.add(pil);
  }

  const hvacMat = new THREE.MeshStandardMaterial({ color: 0x94a3b8, metalness: 0.65, roughness: 0.38 });
  const hvacMain = new THREE.Mesh(new THREE.CylinderGeometry(1.15, 1.15, VAULT_W - 8, 12), hvacMat);
  hvacMain.rotation.z = Math.PI / 2;
  hvacMain.position.set(0, -3.2, -VAULT_D / 2 + 2.4);
  hypogeumGroup.add(hvacMain);

  const pipeBlueMat = new THREE.MeshStandardMaterial({ color: 0x0284c7, metalness: 0.5, roughness: 0.38 });
  const pipeGreenMat = new THREE.MeshStandardMaterial({ color: 0x16a34a, metalness: 0.45, roughness: 0.42 });
  [-54.6, 54.6].forEach(px => {
    const p1 = new THREE.Mesh(new THREE.CylinderGeometry(0.42, 0.42, VAULT_H - 2, 8), pipeBlueMat);
    p1.position.set(px, -VAULT_H / 2, -16);
    hypogeumGroup.add(p1);
    const p2 = new THREE.Mesh(new THREE.CylinderGeometry(0.32, 0.32, VAULT_H - 2, 8), pipeGreenMat);
    p2.position.set(px, -VAULT_H / 2, -14.2);
    hypogeumGroup.add(p2);
  });

  const safetyYellowMat = new THREE.MeshStandardMaterial({ color: 0xeab308, metalness: 0.35, roughness: 0.48 });
  [-10.7, -19.1, -27.5].forEach(wy => {
    const deck = new THREE.Mesh(new THREE.BoxGeometry(VAULT_W - 6, 0.35, 2.2), safetyYellowMat);
    deck.position.set(0, wy - 0.9, -VAULT_D / 2 + 2.1);
    hypogeumGroup.add(deck);
    const railTop = new THREE.Mesh(new THREE.BoxGeometry(VAULT_W - 6, 0.14, 0.14), safetyYellowMat);
    railTop.position.set(0, wy + 0.35, -VAULT_D / 2 + 3.15);
    hypogeumGroup.add(railTop);
  });

  const levelBeaconMaterials = [];
  const levelBeamMat = new THREE.MeshBasicMaterial({
    color: 0xd946ef,
    transparent: true,
    opacity: isCutaway ? 0.48 : 0.28
  });
  for (let li = 0; li < 6; li++) {
    const ly = -(CONFIG.deepestLevelM - li * CONFIG.levelSpacingM) - 0.6;
    const beamBack = new THREE.Mesh(new THREE.BoxGeometry(VAULT_W - 4, 0.22, 0.32), levelBeamMat);
    beamBack.position.set(0, ly, -VAULT_D / 2 + 1.1);
    hypogeumGroup.add(beamBack);

    const bMat = new THREE.MeshBasicMaterial({ color: 0x22c55e });
    levelBeaconMaterials.push(bMat);
    [-12, 12].forEach(bx => {
      const beacon = new THREE.Mesh(new THREE.SphereGeometry(0.65, 10, 10), bMat);
      beacon.position.set(bx, ly + 0.6, -VAULT_D / 2 + 1.6);
      hypogeumGroup.add(beacon);
    });
  }

  const railMat = new THREE.MeshStandardMaterial({ color: 0x94a3b8, metalness: 0.85, roughness: 0.28 });
  const chromeMat = new THREE.MeshStandardMaterial({ color: 0xf1f5f9, metalness: 0.96, roughness: 0.12 });
  [
    [-9.5, -35], [9.5, -35], [-9.5, 35], [9.5, 35],
    [-9.5, -18], [9.5, -18], [-9.5, 18], [9.5, 18]
  ].forEach((rc, idx) => {
    const rail = new THREE.Mesh(new THREE.BoxGeometry(0.65, VAULT_H - 0.3, 0.65), railMat);
    rail.position.set(rc[0], -VAULT_H / 2, rc[1]);
    hypogeumGroup.add(rail);
    if (idx < 4) {
      const cylBase = new THREE.Mesh(new THREE.CylinderGeometry(0.62, 0.68, VAULT_H * 0.55, 10), pillarMat);
      cylBase.position.set(rc[0] + (rc[0] < 0 ? -1.1 : 1.1), -VAULT_H + (VAULT_H * 0.275), rc[1]);
      hypogeumGroup.add(cylBase);
      const cylRod = new THREE.Mesh(new THREE.CylinderGeometry(0.36, 0.36, VAULT_H * 0.48, 10), chromeMat);
      cylRod.position.set(rc[0] + (rc[0] < 0 ? -1.1 : 1.1), -VAULT_H * 0.24, rc[1]);
      hypogeumGroup.add(cylRod);
    }
  });

  // -----------------------------------------------------------------------
  // 6 BANDEJAS MECÁNICAS DE CÉSPED + PBR roughnessMap + OVERLAY TÉRMICO UV
  // -----------------------------------------------------------------------
  const PITCH_LEN = 105.0;
  const PITCH_WID = 68.0;
  const TRAY_COUNT = 6;
  const TRAY_X = PITCH_LEN / TRAY_COUNT;
  const TRAY_THICK = 1.15;

  const fullPitchCanvas = makeFullPitchCanvas();
  const fullTurfRoughCanvas = makeTurfRoughnessCanvas();
  const uvThermalTex = makeUvThermalSliceTexture();
  const netTex = makeGoalNetTexture();
  const steelMat = new THREE.MeshStandardMaterial({ color: 0x475569, metalness: 0.78, roughness: 0.36 });
  const bogieMat = new THREE.MeshStandardMaterial({ color: 0xf59e0b, metalness: 0.5, roughness: 0.42 });
  const slabMat = new THREE.MeshStandardMaterial({
    map: makeConcreteTexture(2, 4, false),
    bumpMap: concreteBump,
    bumpScale: 0.08,
    roughness: 0.82,
    metalness: 0.08,
    color: 0xbac4d4,
    transparent: isCutaway,
    opacity: isCutaway ? 0.55 : 1.0
  });

  const trayGroups = [];
  const trayUvMaterials = [];
  const slabCovers = [];
  const cornerFlags = [];

  for (let i = 0; i < TRAY_COUNT; i++) {
    const homeX = -PITCH_LEN / 2 + (i + 0.5) * TRAY_X;

    const sliceCanvas = document.createElement("canvas");
    sliceCanvas.width = Math.round(fullPitchCanvas.width / TRAY_COUNT);
    sliceCanvas.height = fullPitchCanvas.height;
    const sCtx = sliceCanvas.getContext("2d");
    sCtx.drawImage(
      fullPitchCanvas,
      i * sliceCanvas.width, 0, sliceCanvas.width, sliceCanvas.height,
      0, 0, sliceCanvas.width, sliceCanvas.height
    );
    const sliceTex = new THREE.CanvasTexture(sliceCanvas);
    sliceTex.encoding = THREE.sRGBEncoding;
    sliceTex.anisotropy = 4;

    // PBR roughnessMap por franja
    const roughSlice = document.createElement("canvas");
    roughSlice.width = Math.round(fullTurfRoughCanvas.width / TRAY_COUNT);
    roughSlice.height = fullTurfRoughCanvas.height;
    roughSlice.getContext("2d").drawImage(
      fullTurfRoughCanvas,
      i * roughSlice.width, 0, roughSlice.width, roughSlice.height,
      0, 0, roughSlice.width, roughSlice.height
    );
    const roughTex = new THREE.CanvasTexture(roughSlice);

    const turfMat = new THREE.MeshStandardMaterial({
      map: sliceTex,
      roughnessMap: roughTex,
      roughness: 0.94,
      metalness: 0.02
    });

    const trayGroup = new THREE.Group();

    const turfMesh = new THREE.Mesh(new THREE.BoxGeometry(TRAY_X - 0.04, 0.24, PITCH_WID), turfMat);
    turfMesh.position.y = -0.12;
    turfMesh.receiveShadow = true;
    trayGroup.add(turfMesh);

    // Overlay térmico UV sobre cada bandeja si está seleccionado
    if (CONFIG.analyticsOverlay === C.OVERLAY_UV) {
      const uvOverlayMesh = new THREE.Mesh(
        new THREE.PlaneGeometry(TRAY_X - 0.2, PITCH_WID - 0.4),
        new THREE.MeshBasicMaterial({
          map: uvThermalTex,
          transparent: true,
          opacity: 0.65,
          depthWrite: false,
          polygonOffset: true,
          polygonOffsetFactor: -2
        })
      );
      uvOverlayMesh.rotation.x = -Math.PI / 2;
      uvOverlayMesh.position.y = 0.09;
      trayGroup.add(uvOverlayMesh);
    }

    const frameMesh = new THREE.Mesh(new THREE.BoxGeometry(TRAY_X - 0.08, TRAY_THICK - 0.24, PITCH_WID - 0.2), steelMat);
    frameMesh.position.y = -0.24 - (TRAY_THICK - 0.24) / 2;
    frameMesh.castShadow = true;
    trayGroup.add(frameMesh);

    for (let zOff = -28; zOff <= 28; zOff += 14) {
      const rib = new THREE.Mesh(new THREE.BoxGeometry(TRAY_X + 0.12, 0.42, 0.48), railMat);
      rib.position.set(0, -0.78, zOff);
      trayGroup.add(rib);
    }

    [
      [-TRAY_X / 2 + 0.6, -PITCH_WID / 2 - 0.25], [TRAY_X / 2 - 0.6, -PITCH_WID / 2 - 0.25],
      [-TRAY_X / 2 + 0.6,  PITCH_WID / 2 + 0.25], [TRAY_X / 2 - 0.6,  PITCH_WID / 2 + 0.25]
    ].forEach(bp => {
      const bogie = new THREE.Mesh(new THREE.BoxGeometry(1.1, 0.65, 0.55), bogieMat);
      bogie.position.set(bp[0], -0.68, bp[1]);
      trayGroup.add(bogie);
    });

    const uvMat = new THREE.MeshBasicMaterial({ color: 0x3b2c4d });
    trayUvMaterials.push({ mat: uvMat, active: false });
    for (let ux = -6; ux <= 6; ux += 4) {
      const uvBar = new THREE.Mesh(new THREE.BoxGeometry(0.45, 0.18, PITCH_WID - 4), uvMat);
      uvBar.position.set(ux, -TRAY_THICK - 0.1, 0);
      trayGroup.add(uvBar);
    }
    const uvEdge = new THREE.Mesh(new THREE.BoxGeometry(TRAY_X - 0.6, 0.22, 0.28), uvMat);
    uvEdge.position.set(0, -0.45, PITCH_WID / 2 + 0.04);
    trayGroup.add(uvEdge);

    if (!CONFIG.showConcertStage && (i === 0 || i === 5)) {
      const goal = buildGoal(i === 0 ? -1 : 1);
      goal.position.set(i === 0 ? -TRAY_X / 2 + 0.55 : TRAY_X / 2 - 0.55, 0, 0);
      trayGroup.add(goal);

      const fx = i === 0 ? -TRAY_X / 2 + 0.7 : TRAY_X / 2 - 0.7;
      [-PITCH_WID / 2 + 0.7, PITCH_WID / 2 - 0.7].forEach(fz => {
        const cf = buildCornerFlag();
        cf.group.position.set(fx, 0, fz);
        trayGroup.add(cf.group);
        cornerFlags.push(cf);
      });
    }

    scene.add(trayGroup);
    trayGroups.push({
      group: trayGroup,
      homeX: homeX,
      targetDepth: CONFIG.deepestLevelM - i * CONFIG.levelSpacingM,
      index: i
    });

    const cover = new THREE.Mesh(new THREE.BoxGeometry(TRAY_X - 0.05, 0.22, PITCH_WID), slabMat);
    if (isCutaway) cover.scale.z = 0.58;
    cover.receiveShadow = true;
    scene.add(cover);
    slabCovers.push(cover);
  }

  // Capa de Analítica Espacial sobre el terreno de juego (Heatmap / Red de pases)
  if (CONFIG.analyticsOverlay === C.OVERLAY_HEATMAP || CONFIG.analyticsOverlay === C.OVERLAY_PASSING) {
    const ovTex = CONFIG.analyticsOverlay === C.OVERLAY_HEATMAP
      ? makeHeatmapTexture()
      : makePassingNetworkTexture();
    const ovPlane = new THREE.Mesh(
      new THREE.PlaneGeometry(PITCH_LEN - 0.5, PITCH_WID - 0.5),
      new THREE.MeshBasicMaterial({
        map: ovTex,
        transparent: true,
        opacity: CONFIG.analyticsOverlay === C.OVERLAY_HEATMAP ? 0.72 : 0.90,
        depthWrite: false,
        polygonOffset: true,
        polygonOffsetFactor: -3
      })
    );
    ovPlane.rotation.x = -Math.PI / 2;
    ovPlane.position.y = 0.16;
    scene.add(ovPlane);
  }

  function applyHypogeumProgress(pct) {
    const p = clamp(pct, 0, 100);
    hypoEl.textContent = Math.round(p) + "%";

    for (let i = 0; i < TRAY_COUNT; i++) {
      const { raw, eased } = computeTrayProgress(p, i);
      const tObj = trayGroups[i];
      const descendY = -tObj.targetDepth * eased;
      const slideT = smoothstep(clamp((eased - 0.28) / 0.68, 0, 1));
      const currentX = tObj.homeX * (1.0 - slideT);
      tObj.group.position.set(currentX, descendY, 0);

      const uvActive = (raw >= 0.9999) || (raw > 0.0001 && eased >= 0.65);
      trayUvMaterials[i].active = uvActive;
      if (!uvActive) trayUvMaterials[i].mat.color.setHex(0x3b2c4d);

      // Balizas N1–N6 + mini-strip en HUD
      let hexColor = 0x22c55e;
      let cssColor = "#22c55e";
      if (raw >= 0.9999) {
        hexColor = 0xe879f9; cssColor = "#e879f9";
      } else if (raw > 0.0001) {
        hexColor = 0xf59e0b; cssColor = "#f59e0b";
      }
      levelBeaconMaterials[i].color.setHex(hexColor);
      if (miniDots[i]) {
        miniDots[i].style.background = cssColor;
        miniDots[i].style.boxShadow = "0 0 5px " + cssColor;
      }

      const cover = slabCovers[i];
      const closedAmount = smoothstep(clamp((raw - 0.35) / 0.45, 0, 1));
      cover.visible = closedAmount > 0.04 && !(isCutaway && p > 5 && i >= 1 && i <= 4 && closedAmount < 0.99);
      const zSlide = (1.0 - closedAmount) * (PITCH_WID * 0.95);
      cover.position.set(tObj.homeX, -0.14, isCutaway ? zSlide - PITCH_WID * 0.21 : zSlide);
    }

    // Mostrar jugadores y HUD de partido solo cuando el césped está en superficie
    if (matchGroup) {
      matchGroup.visible = p < 8.0;
    }
    const showMatchHud = Boolean(matchGroup && p < 8.0);
    if (btnFollowBall) btnFollowBall.style.display = showMatchHud ? "inline-flex" : "none";
    if (hudMatchPill) hudMatchPill.classList.toggle("visible", showMatchHud);
    if (!showMatchHud && followBall) {
      followBall = false;
      if (btnFollowBall) btnFollowBall.classList.remove("active-gold");
    }
  }

  function buildGoal(sideSign) {
    const g = new THREE.Group();
    const postMat = new THREE.MeshStandardMaterial({ color: 0xf8fafc, metalness: 0.45, roughness: 0.3 });
    const netMat = new THREE.MeshBasicMaterial({
      map: netTex, transparent: true, opacity: 0.85, side: THREE.DoubleSide, depthWrite: false
    });
    const gw = 7.32, gh = 2.44, gd = 2.0;
    const p1 = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.08, gh, 8), postMat);
    p1.position.set(0, gh / 2, -gw / 2);
    const p2 = p1.clone(); p2.position.z = gw / 2;
    const bar = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.08, gw, 8), postMat);
    bar.rotation.x = Math.PI / 2; bar.position.set(0, gh, 0);
    const net = new THREE.Mesh(new THREE.BoxGeometry(gd, gh, gw), netMat);
    net.position.set(sideSign * (gd / 2), gh / 2, 0);
    g.add(p1, p2, bar, net);
    return g;
  }

  function buildCornerFlag() {
    const g = new THREE.Group();
    const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.04, 0.04, 1.55, 6), new THREE.MeshBasicMaterial({ color: 0xf8fafc }));
    pole.position.y = 0.775;
    const pennant = new THREE.Mesh(new THREE.PlaneGeometry(0.55, 0.34), new THREE.MeshBasicMaterial({ color: 0xef4444, side: THREE.DoubleSide }));
    pennant.position.set(0.28, 1.38, 0);
    g.add(pole, pennant);
    return { group: g, pennant: pennant, phase: rand() * 6.28 };
  }

  // -----------------------------------------------------------------------
  // SIMULACIÓN REALISTA DE PARTIDO: Física del balón + IA táctica por jugadas
  // (22 jugadores + árbitro + 2 jueces de línea + fotógrafos + stewards)
  // -----------------------------------------------------------------------
  let matchGroup = null;
  let ballMesh = null;
  let ballShadowMesh = null;
  let carrierRingMesh = null;
  let ballTrailLine = null;
  let ballTrailPositions = null;
  const BALL_TRAIL_LEN = 22;
  const BALL_RADIUS = 0.36;
  const GRAVITY = 15.5;
  const playersAnim = [];
  let refObj = null;
  let linesmen = [];

  // Estado del partido / FSM
  const matchState = {
    homeScore: 2,
    awayScore: 0,
    phase: "KICKOFF",       // KICKOFF, DRIBBLE, FLIGHT, SHOT, GOAL, SAVE, RESET
    eventLabel: "SAQUE",
    playIdx: 0,
    stepIdx: 0,
    timer: 0,
    flightDur: 1.0,
    carrierIdx: 9,
    fromIdx: 9,
    toIdx: 5,
    startPos: new THREE.Vector3(0, BALL_RADIUS, 0),
    targetPos: new THREE.Vector3(0, BALL_RADIUS, 0),
    ballPos: new THREE.Vector3(0, BALL_RADIUS, 0),
    ballVel: new THREE.Vector3(0, 0, 0),
    loftHeight: 0,
    goalFlashTimer: 0,
    keeperDiveDir: 0
  };

  // Playbook de jugadas reales de fútbol (Home = 0..10 ataca hacia +X)
  // 0:GK 1:RB 2:RCB 3:LCB 4:LB 5:CDM 6:RCM 7:LCM 8:RW 9:ST 10:LW
  const MATCH_PLAYBOOK = [
    // Jugada 1: Construcción izquierda → centro al área → remate ¡GOOOL!
    [
      { type: "pass",   from: 9, to: 5,  dur: 0.85, label: "SAQUE" },
      { type: "pass",   from: 5, to: 3,  dur: 0.90, label: "POSESIÓN" },
      { type: "pass",   from: 3, to: 4,  dur: 1.05, label: "SALIDA" },
      { type: "dribble", who: 4, tx: -6, tz: -24, dur: 1.6, label: "CONDUCCIÓN" },
      { type: "pass",   from: 4, to: 7,  dur: 0.90, label: "PASE" },
      { type: "pass",   from: 7, to: 10, dur: 1.15, loft: 1.4, label: "AL ESPACIO" },
      { type: "dribble", who: 10, tx: 37, tz: -22, dur: 2.0, label: "DESBORDE" },
      { type: "pass",   from: 10, to: 9, dur: 1.20, loft: 4.8, tx: 38, tz: 1.2, label: "CENTRO" },
      { type: "shot",   from: 9, tx: 53.6, ty: 1.45, tz: 1.95, dur: 0.72, outcome: "GOAL", label: "REMATE" }
    ],
    // Jugada 2: Tiki-taka interior → balón filtrado → atajada del portero
    [
      { type: "pass",   from: 9, to: 6,  dur: 0.85, label: "SAQUE" },
      { type: "pass",   from: 6, to: 5,  dur: 0.75, label: "TOQUE" },
      { type: "pass",   from: 5, to: 2,  dur: 0.85, label: "POSESIÓN" },
      { type: "pass",   from: 2, to: 1,  dur: 0.95, label: "BANDA DER." },
      { type: "dribble", who: 1, tx: -2, tz: 22, dur: 1.4, label: "AVANCE" },
      { type: "pass",   from: 1, to: 6,  dur: 0.85, label: "PARED" },
      { type: "pass",   from: 6, to: 8,  dur: 1.10, tx: 29, tz: 15, label: "FILTRADO" },
      { type: "dribble", who: 8, tx: 36, tz: 10, dur: 1.2, label: "DIAGONAL" },
      { type: "shot",   from: 8, tx: 49.0, ty: 1.10, tz: -1.8, dur: 0.62, outcome: "SAVE", label: "DISPARO" }
    ],
    // Jugada 3: Cambio de orientación largo → recorte → gol raso ajustado
    [
      { type: "pass",   from: 0, to: 3,  dur: 0.90, label: "EN CORTO" },
      { type: "pass",   from: 3, to: 5,  dur: 0.80, label: "CONSTRUCCIÓN" },
      { type: "dribble", who: 5, tx: -4, tz: -2, dur: 1.4, label: "CONDUCCIÓN" },
      { type: "pass",   from: 5, to: 8,  dur: 1.45, loft: 5.8, tx: 22, tz: 23, label: "CAMBIO BANDA" },
      { type: "dribble", who: 8, tx: 38, tz: 19, dur: 1.6, label: "DESBORDE" },
      { type: "pass",   from: 8, to: 6,  dur: 0.95, tx: 31, tz: 5.5, label: "PASE ATRÁS" },
      { type: "shot",   from: 6, tx: 53.6, ty: 0.72, tz: -2.25, dur: 0.74, outcome: "GOAL", label: "GOLAZO" }
    ],
    // Jugada 4: Combinación central → tiro lejano → estirada del portero
    [
      { type: "pass",   from: 9, to: 7,  dur: 0.82, label: "SAQUE" },
      { type: "pass",   from: 7, to: 5,  dur: 0.78, label: "TIKI-TAKA" },
      { type: "pass",   from: 5, to: 6,  dur: 0.78, label: "TIKI-TAKA" },
      { type: "pass",   from: 6, to: 9,  dur: 0.92, tx: 24, tz: -3, label: "ENTRE LÍNEAS" },
      { type: "dribble", who: 9, tx: 31, tz: -2, dur: 1.25, label: "REGATES" },
      { type: "shot",   from: 9, tx: 49.0, ty: 1.55, tz: 2.0, dur: 0.68, outcome: "SAVE", label: "VOLEA" }
    ]
  ];

  const HOME_BASE = [
    [-48.5, 0], [-28, 22], [-32, 8], [-32, -8], [-28, -22],
    [-16, 0], [-6, 14], [-6, -14], [16, 20], [24, 0], [16, -20]
  ];
  const AWAY_BASE = [
    [49.0, 0], [32, -21], [35, -7], [35, 7], [32, 21],
    [13, -19], [10, -7], [10, 7], [13, 19], [-10, -8], [-10, 8]
  ];

  const ballRollAxis = new THREE.Vector3();
  const ballRollQuat = new THREE.Quaternion();
  const worldUp = new THREE.Vector3(0, 1, 0);

  if (CONFIG.scenario === C.SCENARIO_FOOTBALL && !CONFIG.showConcertStage) {
    matchGroup = new THREE.Group();
    const homeKit = new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.50 });
    const homeGkKit = new THREE.MeshStandardMaterial({ color: 0x22c55e, roughness: 0.50 });
    const awayKit = new THREE.MeshStandardMaterial({ color: 0x1d4ed8, roughness: 0.50 });
    const awayGkKit = new THREE.MeshStandardMaterial({ color: 0xf97316, roughness: 0.50 });
    const shortsWhite = new THREE.MeshStandardMaterial({ color: 0xe2e8f0, roughness: 0.6 });
    const shortsDark = new THREE.MeshStandardMaterial({ color: 0x0f172a, roughness: 0.6 });
    const skinMat = new THREE.MeshStandardMaterial({ color: 0xe5b899, roughness: 0.68 });
    const shadowDiscMat = new THREE.MeshBasicMaterial({ color: 0x052e16, transparent: true, opacity: 0.38 });

    function spawnAthleticPlayer(px, pz, kitMat, shortMat, team, idx) {
      const pg = new THREE.Group();
      const legL = new THREE.Mesh(new THREE.BoxGeometry(0.24, 0.72, 0.24), skinMat);
      legL.position.set(0, 0.36, -0.18);
      const legR = new THREE.Mesh(new THREE.BoxGeometry(0.24, 0.72, 0.24), skinMat);
      legR.position.set(0, 0.36, 0.18);
      const shorts = new THREE.Mesh(new THREE.BoxGeometry(0.46, 0.34, 0.68), shortMat);
      shorts.position.y = 0.78;
      const torso = new THREE.Mesh(new THREE.BoxGeometry(0.44, 0.74, 0.72), kitMat);
      torso.position.y = 1.28;
      const head = new THREE.Mesh(new THREE.SphereGeometry(0.26, 8, 8), skinMat);
      head.position.y = 1.88;
      const sh = new THREE.Mesh(new THREE.CircleGeometry(0.68, 12), shadowDiscMat);
      sh.rotation.x = -Math.PI / 2; sh.position.y = 0.04;
      pg.add(legL, legR, shorts, torso, head, sh);
      pg.position.set(px, 0, pz);
      matchGroup.add(pg);
      return {
        group: pg, legL: legL, legR: legR, torso: torso,
        bx: px, bz: pz, x: px, z: pz, tx: px, tz: pz,
        team: team, idx: idx, phase: idx * 0.75, speed: 0
      };
    }

    HOME_BASE.forEach((p, idx) => {
      playersAnim.push(spawnAthleticPlayer(p[0], p[1], idx === 0 ? homeGkKit : homeKit, shortsWhite, "home", idx));
    });
    AWAY_BASE.forEach((p, idx) => {
      playersAnim.push(spawnAthleticPlayer(p[0], p[1], idx === 0 ? awayGkKit : awayKit, shortsDark, "away", idx + 11));
    });

    // Árbitro principal (camiseta amarilla neón, pantalón negro)
    const refKit = new THREE.MeshStandardMaterial({ color: 0xeaff00, roughness: 0.5 });
    refObj = spawnAthleticPlayer(-8, -10, refKit, shortsDark, "ref", 99);

    // 2 Jueces de línea en las bandas con banderín naranja
    const flagMat = new THREE.MeshBasicMaterial({ color: 0xf97316, side: THREE.DoubleSide });
    [-35.4, 35.4].forEach((lz, li) => {
      const lm = spawnAthleticPlayer(20, lz, refKit, shortsDark, "lm", 90 + li);
      const fp = new THREE.Mesh(new THREE.PlaneGeometry(0.55, 0.36), flagMat);
      fp.position.set(0.35, 1.82, 0.35);
      lm.group.add(fp);
      linesmen.push(lm);
    });

    // Pelota con textura hexagonal clásica + sombra dinámica + estela sutil
    ballMesh = new THREE.Mesh(
      new THREE.SphereGeometry(BALL_RADIUS, 16, 14),
      new THREE.MeshStandardMaterial({ map: makeSoccerBallTexture(), roughness: 0.34, metalness: 0.05 })
    );
    ballMesh.position.set(0, BALL_RADIUS, 0);
    ballMesh.castShadow = true;
    matchGroup.add(ballMesh);

    ballShadowMesh = new THREE.Mesh(
      new THREE.CircleGeometry(0.58, 12),
      new THREE.MeshBasicMaterial({ color: 0x052e16, transparent: true, opacity: 0.45, depthWrite: false })
    );
    ballShadowMesh.rotation.x = -Math.PI / 2;
    ballShadowMesh.position.set(0, 0.06, 0);
    matchGroup.add(ballShadowMesh);

    carrierRingMesh = new THREE.Mesh(
      new THREE.RingGeometry(0.75, 1.05, 20),
      new THREE.MeshBasicMaterial({ color: 0xfde047, transparent: true, opacity: 0.72, side: THREE.DoubleSide, depthWrite: false })
    );
    carrierRingMesh.rotation.x = -Math.PI / 2;
    carrierRingMesh.position.set(0, 0.07, 0);
    matchGroup.add(carrierRingMesh);

    ballTrailPositions = new Float32Array(BALL_TRAIL_LEN * 3);
    const trailGeo = new THREE.BufferGeometry();
    trailGeo.setAttribute("position", new THREE.BufferAttribute(ballTrailPositions, 3));
    ballTrailLine = new THREE.Line(
      trailGeo,
      new THREE.LineBasicMaterial({ color: 0xfef08a, transparent: true, opacity: 0.68 })
    );
    matchGroup.add(ballTrailLine);

    // Personal de campo: stewards en chaleco neón, fotógrafos con trípodes,
    // recoge-pelotas y mesa del cuarto árbitro
    const stewardMat = new THREE.MeshStandardMaterial({ color: 0xa3e635, roughness: 0.6 });
    const camBlackMat = new THREE.MeshStandardMaterial({ color: 0x0f172a, roughness: 0.45 });
    for (let sx = -44; sx <= 44; sx += 22) {
      [-36.5, 36.5].forEach(sz => {
        if (isCutaway && sz > 0) return;
        const stw = new THREE.Mesh(new THREE.CylinderGeometry(0.32, 0.36, 1.45, 6), stewardMat);
        stw.position.set(sx, 0.72, sz);
        const hd = new THREE.Mesh(new THREE.SphereGeometry(0.22, 6, 6), skinMat);
        hd.position.set(sx, 1.65, sz);
        matchGroup.add(stw, hd);
      });
    }
    [-55.2, 55.2].forEach(fx => {
      [-14, -9, 9, 14].forEach(fz => {
        const pg = new THREE.Mesh(new THREE.BoxGeometry(0.55, 1.1, 0.55), camBlackMat);
        pg.position.set(fx, 0.55, fz);
        const lens = new THREE.Mesh(new THREE.CylinderGeometry(0.12, 0.14, 0.85, 6), camBlackMat);
        lens.rotation.z = Math.PI / 2;
        lens.position.set(fx > 0 ? fx - 0.55 : fx + 0.55, 0.92, fz);
        matchGroup.add(pg, lens);
      });
    });
    // Mesa del cuarto árbitro entre banquillos
    const fourthDesk = new THREE.Mesh(new THREE.BoxGeometry(2.6, 1.0, 1.0), camBlackMat);
    fourthDesk.position.set(0, 0.5, -PITCH_WID / 2 - 2.6);
    const subBoard = new THREE.Mesh(new THREE.BoxGeometry(0.9, 0.55, 0.12), new THREE.MeshBasicMaterial({ color: 0x22c55e }));
    subBoard.position.set(0, 1.45, -PITCH_WID / 2 - 2.6);
    matchGroup.add(fourthDesk, subBoard);

    scene.add(matchGroup);
    hudMatchPill.classList.add("visible");
    btnFollowBall.style.display = "inline-flex";
  }

  function resetBallTrailAt(x, y, z) {
    if (!ballTrailPositions) return;
    for (let i = 0; i < BALL_TRAIL_LEN; i++) {
      ballTrailPositions[i * 3] = x;
      ballTrailPositions[i * 3 + 1] = y;
      ballTrailPositions[i * 3 + 2] = z;
    }
    ballTrailLine.geometry.attributes.position.needsUpdate = true;
  }

  function startMatchStep(playIdx, stepIdx) {
    const play = MATCH_PLAYBOOK[playIdx % MATCH_PLAYBOOK.length];
    const step = play[stepIdx];
    matchState.playIdx = playIdx % MATCH_PLAYBOOK.length;
    matchState.stepIdx = stepIdx;
    matchState.timer = 0;
    matchState.eventLabel = step.label || "EN JUEGO";
    matchState.keeperDiveDir = 0;

    if (step.type === "dribble") {
      matchState.phase = "DRIBBLE";
      matchState.carrierIdx = step.who;
      matchState.flightDur = step.dur;
      playersAnim[step.who].tx = step.tx;
      playersAnim[step.who].tz = step.tz;
    } else if (step.type === "pass") {
      matchState.phase = "FLIGHT";
      matchState.fromIdx = step.from;
      matchState.toIdx = step.to;
      matchState.flightDur = step.dur;
      matchState.loftHeight = step.loft || 0.35;
      const kicker = playersAnim[step.from];
      const recv = playersAnim[step.to];
      const rtx = step.tx !== undefined ? step.tx : recv.x;
      const rtz = step.tz !== undefined ? step.tz : recv.z;
      recv.tx = rtx; recv.tz = rtz;
      matchState.startPos.set(kicker.x, BALL_RADIUS, kicker.z);
      matchState.targetPos.set(rtx, BALL_RADIUS, rtz);
      if (ballTrailLine) ballTrailLine.material.color.setHex(step.loft > 2.5 ? 0x38bdf8 : 0xf8fafc);
    } else if (step.type === "shot") {
      matchState.phase = "SHOT";
      matchState.fromIdx = step.from;
      matchState.flightDur = step.dur;
      matchState.loftHeight = Math.max(0.25, step.ty * 0.45);
      const kicker = playersAnim[step.from];
      matchState.startPos.set(kicker.x, BALL_RADIUS, kicker.z);
      matchState.targetPos.set(step.tx, step.ty, step.tz);
      matchState.keeperDiveDir = step.tz >= 0 ? 1 : -1;
      if (ballTrailLine) ballTrailLine.material.color.setHex(0xfbbf24);
    }
    hudMatchEvEl.textContent = matchState.eventLabel;
    hudMatchPill.classList.remove("goal");
  }

  function updateMatchSimulation(dt, t) {
    if (!matchGroup || !matchGroup.visible || playersAnim.length === 0) return;

    const prevX = matchState.ballPos.x;
    const prevY = matchState.ballPos.y;
    const prevZ = matchState.ballPos.z;
    matchState.timer += dt;

    if (matchState.phase === "KICKOFF") {
      matchState.ballPos.set(0, BALL_RADIUS, 0);
      matchState.carrierIdx = 9;
      matchState.eventLabel = "SAQUE CENTRO";
      if (matchState.timer >= 1.1) {
        startMatchStep(matchState.playIdx, 0);
      }
    } else if (matchState.phase === "DRIBBLE") {
      const p = playersAnim[matchState.carrierIdx];
      const u = clamp(matchState.timer / matchState.flightDur, 0, 1);
      const dx = p.tx - p.x;
      const dz = p.tz - p.z;
      const dist = Math.hypot(dx, dz);
      const move = Math.min(dist, dt * 11.5);
      if (dist > 0.05) {
        p.x += (dx / dist) * move;
        p.z += (dz / dist) * move;
        p.group.rotation.y = Math.atan2(-dz, dx);
        p.speed = 1.0;
      } else {
        p.speed = 0.0;
      }
      const fwdX = Math.cos(p.group.rotation.y);
      const fwdZ = -Math.sin(p.group.rotation.y);
      matchState.ballPos.set(
        p.x + fwdX * 1.05,
        BALL_RADIUS + Math.abs(Math.sin(t * 7.5)) * 0.14,
        p.z + fwdZ * 1.05
      );
      if (u >= 1.0) {
        const play = MATCH_PLAYBOOK[matchState.playIdx];
        if (matchState.stepIdx + 1 < play.length) startMatchStep(matchState.playIdx, matchState.stepIdx + 1);
      }
    } else if (matchState.phase === "FLIGHT" || matchState.phase === "SHOT") {
      const u = clamp(matchState.timer / matchState.flightDur, 0, 1);
      const bx = matchState.startPos.x + (matchState.targetPos.x - matchState.startPos.x) * u;
      const bz = matchState.startPos.z + (matchState.targetPos.z - matchState.startPos.z) * u;
      const baseY = matchState.startPos.y + (matchState.targetPos.y - matchState.startPos.y) * u;
      const arcY = 4.0 * matchState.loftHeight * u * (1.0 - u);
      matchState.ballPos.set(bx, Math.max(BALL_RADIUS, baseY + arcY), bz);

      // Receptor corre hacia el punto de entrega
      if (matchState.phase === "FLIGHT") {
        const recv = playersAnim[matchState.toIdx];
        const rx = recv.tx - recv.x;
        const rz = recv.tz - recv.z;
        const rd = Math.hypot(rx, rz);
        if (rd > 0.2) {
          const mv = Math.min(rd, dt * 10.5);
          recv.x += (rx / rd) * mv; recv.z += (rz / rd) * mv;
          recv.group.rotation.y = Math.atan2(-rz, rx);
          recv.speed = 1.0;
        }
      }

      if (u >= 1.0) {
        const play = MATCH_PLAYBOOK[matchState.playIdx];
        const step = play[matchState.stepIdx];
        if (matchState.phase === "SHOT") {
          if (step.outcome === "GOAL") {
            matchState.phase = "GOAL";
            matchState.timer = 0;
            matchState.homeScore += 1;
            matchState.eventLabel = "¡GOOOL!";
            matchState.goalFlashTimer = 3.2;
            hudScoreEl.textContent = "RMA " + matchState.homeScore + " - " + matchState.awayScore + " RIV";
            hudMatchEvEl.textContent = "¡GOOOL DE REAL MADRID!";
            hudMatchPill.classList.add("goal");
            matchState.ballVel.set(-1.6, 0.0, (rand() - 0.5) * 1.4);
          } else {
            matchState.phase = "SAVE";
            matchState.timer = 0;
            matchState.eventLabel = "ATAJADA";
            hudMatchEvEl.textContent = "¡PARADÓN DEL PORTERO!";
            matchState.ballVel.set(-6.5, 2.8, matchState.keeperDiveDir * 5.2);
          }
        } else {
          matchState.carrierIdx = matchState.toIdx;
          if (matchState.stepIdx + 1 < play.length) startMatchStep(matchState.playIdx, matchState.stepIdx + 1);
        }
      }
    } else if (matchState.phase === "GOAL") {
      // Balón cae y se frena dentro de la red
      matchState.ballPos.x = clamp(matchState.ballPos.x + matchState.ballVel.x * dt, 52.8, 54.1);
      matchState.ballPos.z = clamp(matchState.ballPos.z + matchState.ballVel.z * dt, -3.2, 3.2);
      matchState.ballVel.y -= GRAVITY * dt;
      matchState.ballPos.y += matchState.ballVel.y * dt;
      if (matchState.ballPos.y < BALL_RADIUS) {
        matchState.ballPos.y = BALL_RADIUS;
        matchState.ballVel.y = Math.abs(matchState.ballVel.y) * 0.38;
        matchState.ballVel.x *= 0.86;
        matchState.ballVel.z *= 0.86;
      }
      if (matchState.timer >= 3.2) {
        matchState.phase = "RESET";
        matchState.timer = 0;
        matchState.eventLabel = "REINICIO";
        hudMatchEvEl.textContent = "SAQUE DE CENTRO";
        hudMatchPill.classList.remove("goal");
        resetBallTrailAt(0, BALL_RADIUS, 0);
      }
    } else if (matchState.phase === "SAVE") {
      matchState.ballVel.y -= GRAVITY * dt;
      matchState.ballPos.addScaledVector(matchState.ballVel, dt);
      if (matchState.ballPos.y < BALL_RADIUS) {
        matchState.ballPos.y = BALL_RADIUS;
        matchState.ballVel.y = Math.abs(matchState.ballVel.y) * 0.48;
        matchState.ballVel.x *= 0.92;
        matchState.ballVel.z *= 0.92;
      }
      if (matchState.timer >= 2.2) {
        matchState.phase = "RESET";
        matchState.timer = 0;
        matchState.eventLabel = "TRANSICIÓN";
        hudMatchEvEl.textContent = "REPOSICIÓN";
        resetBallTrailAt(0, BALL_RADIUS, 0);
      }
    } else if (matchState.phase === "RESET") {
      matchState.ballPos.set(0, BALL_RADIUS, 0);
      matchState.carrierIdx = 9;
      if (matchState.timer >= 2.0) {
        matchState.playIdx = (matchState.playIdx + 1) % MATCH_PLAYBOOK.length;
        startMatchStep(matchState.playIdx, 0);
      }
    }

    if (matchState.goalFlashTimer > 0) matchState.goalFlashTimer = Math.max(0, matchState.goalFlashTimer - dt);

    // Actualizar posición, sombra y rotación física del balón
    ballMesh.position.copy(matchState.ballPos);
    const dvx = matchState.ballPos.x - prevX;
    const dvy = matchState.ballPos.y - prevY;
    const dvz = matchState.ballPos.z - prevZ;
    const spdXZ = Math.hypot(dvx, dvz);
    if (spdXZ > 0.0005) {
      ballRollAxis.set(dvz, 0, -dvx).normalize();
      ballRollQuat.setFromAxisAngle(ballRollAxis, spdXZ / BALL_RADIUS);
      ballMesh.quaternion.premultiply(ballRollQuat);
    }

    if (ballShadowMesh) {
      ballShadowMesh.position.set(matchState.ballPos.x, 0.06, matchState.ballPos.z);
      const hNorm = clamp((matchState.ballPos.y - BALL_RADIUS) / 6.5, 0, 1);
      const shSc = 1.0 - hNorm * 0.55;
      ballShadowMesh.scale.set(shSc, shSc, 1);
      ballShadowMesh.material.opacity = 0.45 * (1.0 - hNorm * 0.65);
    }

    if (carrierRingMesh) {
      const showRing = (matchState.phase === "DRIBBLE" || matchState.phase === "KICKOFF");
      carrierRingMesh.visible = showRing;
      if (showRing) {
        const cp = playersAnim[matchState.carrierIdx];
        carrierRingMesh.position.set(cp.x, 0.07, cp.z);
        const pulse = 0.92 + 0.14 * Math.sin(t * 6.0);
        carrierRingMesh.scale.set(pulse, pulse, 1);
      }
    }

    if (ballTrailPositions && (matchState.phase === "FLIGHT" || matchState.phase === "SHOT" || matchState.phase === "DRIBBLE")) {
      for (let i = BALL_TRAIL_LEN - 1; i > 0; i--) {
        ballTrailPositions[i * 3] = ballTrailPositions[(i - 1) * 3];
        ballTrailPositions[i * 3 + 1] = ballTrailPositions[(i - 1) * 3 + 1];
        ballTrailPositions[i * 3 + 2] = ballTrailPositions[(i - 1) * 3 + 2];
      }
      ballTrailPositions[0] = matchState.ballPos.x;
      ballTrailPositions[1] = matchState.ballPos.y;
      ballTrailPositions[2] = matchState.ballPos.z;
      ballTrailLine.geometry.attributes.position.needsUpdate = true;
    }

    // IA de acompañamiento para los 22 jugadores + porteros
    const ballXShift = matchState.ballPos.x * 0.28;
    const ballZShift = matchState.ballPos.z * 0.16;
    playersAnim.forEach((p, idx) => {
      const isHome = p.team === "home";
      const isKeeper = (idx === 0 || idx === 11);
      const isActive = (matchState.phase === "DRIBBLE" && idx === matchState.carrierIdx) ||
                       (matchState.phase === "FLIGHT" && idx === matchState.toIdx);

      if (matchState.phase === "RESET") {
        const targetBase = isHome ? HOME_BASE[idx] : AWAY_BASE[idx - 11];
        const dx = targetBase[0] - p.x;
        const dz = targetBase[1] - p.z;
        const d = Math.hypot(dx, dz);
        if (d > 0.2) {
          const mv = Math.min(d, dt * 11.0);
          p.x += (dx / d) * mv; p.z += (dz / d) * mv;
          p.group.rotation.y = Math.atan2(-dz, dx);
          p.speed = 0.85;
        } else { p.speed = 0; }
      } else if (isKeeper) {
        p.x = isHome ? -48.5 : 49.0;
        const targetZ = clamp(matchState.ballPos.z * 0.42, -2.8, 2.8);
        p.z += (targetZ - p.z) * Math.min(1, dt * 4.2);
        p.group.rotation.y = isHome ? 0 : Math.PI;
        if (!isHome && (matchState.phase === "SHOT" || matchState.phase === "SAVE") && matchState.keeperDiveDir !== 0) {
          p.group.rotation.x = THREE.MathUtils.lerp(p.group.rotation.x, -matchState.keeperDiveDir * 0.92, Math.min(1, dt * 9));
          p.group.position.y = Math.sin(clamp(matchState.timer / 0.65, 0, 1) * Math.PI) * 0.7;
        } else {
          p.group.rotation.x = THREE.MathUtils.lerp(p.group.rotation.x, 0, Math.min(1, dt * 6));
          p.group.position.y = 0;
        }
        p.speed = 0.25;
      } else if (!isActive) {
        const base = isHome ? HOME_BASE[idx] : AWAY_BASE[idx - 11];
        let goalX = base[0] + (isHome ? Math.max(-6, ballXShift * 0.9) : ballXShift * 0.75);
        let goalZ = base[1] + ballZShift;
        if (!isHome && matchState.ballPos.x > 10 && Math.hypot(base[0] - matchState.ballPos.x, base[1] - matchState.ballPos.z) < 22) {
          goalX = (goalX * 0.6 + (matchState.ballPos.x + 2.8) * 0.4);
          goalZ = (goalZ * 0.6 + matchState.ballPos.z * 0.4);
        }
        goalX = clamp(goalX, -44, 44);
        goalZ = clamp(goalZ, -30, 30);
        const dx = goalX - p.x;
        const dz = goalZ - p.z;
        const d = Math.hypot(dx, dz);
        if (d > 0.35) {
          const mv = Math.min(d, dt * 6.8);
          p.x += (dx / d) * mv; p.z += (dz / d) * mv;
          p.speed = Math.min(1, d / 3.0);
        } else {
          p.speed = 0;
        }
        // Mirar siempre hacia el balón
        p.group.rotation.y = Math.atan2(-(matchState.ballPos.z - p.z), matchState.ballPos.x - p.x);
      }

      p.group.position.x = p.x;
      p.group.position.z = p.z;
      const stride = p.speed > 0.12 ? Math.sin(t * 10.5 + p.phase) * 0.42 * p.speed : 0;
      p.legL.rotation.z = stride;
      p.legR.rotation.z = -stride;
      if (matchState.phase === "GOAL" && isHome) {
        p.group.position.y = Math.abs(Math.sin(t * 8.5 + p.phase)) * 0.65;
      } else if (!isKeeper) {
        p.group.position.y = 0;
      }
    });

    // Árbitro y jueces de línea siguen la jugada real
    if (refObj) {
      const rtx = clamp(matchState.ballPos.x - 8, -38, 38);
      const rtz = clamp(matchState.ballPos.z + (matchState.ballPos.z >= 0 ? -9 : 9), -26, 26);
      refObj.x += (rtx - refObj.x) * Math.min(1, dt * 3.0);
      refObj.z += (rtz - refObj.z) * Math.min(1, dt * 3.0);
      refObj.group.position.set(refObj.x, 0, refObj.z);
      refObj.group.rotation.y = Math.atan2(-(matchState.ballPos.z - refObj.z), matchState.ballPos.x - refObj.x);
      const st = Math.sin(t * 8.0) * 0.25;
      refObj.legL.rotation.z = st; refObj.legR.rotation.z = -st;
    }
    linesmen.forEach(lm => {
      const ltx = clamp(matchState.ballPos.x + 8, -42, 42);
      lm.x += (ltx - lm.x) * Math.min(1, dt * 3.8);
      lm.group.position.set(lm.x, 0, lm.bz);
      lm.group.rotation.y = matchState.ballPos.z >= lm.bz ? -Math.PI / 2 : Math.PI / 2;
    });
  }

  applyHypogeumProgress(liveHypoPct);

  // Banquillos técnicos y túnel de vestuarios
  if (!CONFIG.showConcertStage) {
    const dugoutGlassMat = new THREE.MeshStandardMaterial({
      color: 0x93c5fd, transparent: true, opacity: 0.35, metalness: 0.3, roughness: 0.1
    });
    const dugoutFrameMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, metalness: 0.7, roughness: 0.35 });
    [-16, 16].forEach(dx => {
      const bench = new THREE.Mesh(new THREE.BoxGeometry(9.5, 0.7, 1.8), dugoutFrameMat);
      bench.position.set(dx, 0.35, -PITCH_WID / 2 - 4.2);
      scene.add(bench);
      const canopy = new THREE.Mesh(new THREE.BoxGeometry(9.8, 2.2, 2.0), dugoutGlassMat);
      canopy.position.set(dx, 1.15, -PITCH_WID / 2 - 4.3);
      scene.add(canopy);
    });
    const tunnel = new THREE.Mesh(new THREE.BoxGeometry(6.2, 3.2, 4.5), dugoutFrameMat);
    tunnel.position.set(0, 1.6, -PITCH_WID / 2 - 5.2);
    scene.add(tunnel);
  }

  const adRibbonTex = makeAdRibbonTexture();
  const adRibbonMat = new THREE.MeshBasicMaterial({ map: adRibbonTex });
  const adBack = new THREE.Mesh(new THREE.BoxGeometry(PITCH_LEN + 2, 1.05, 0.32), adRibbonMat);
  adBack.position.set(0, 0.52, -PITCH_WID / 2 - 2.2);
  scene.add(adBack);
  if (!isCutaway) {
    const adFront = adBack.clone();
    adFront.position.z = PITCH_WID / 2 + 2.2;
    scene.add(adFront);
  }

  // -----------------------------------------------------------------------
  // ESCENARIO DE CONCIERTO PREMIUM + DRONE SHOW (InstancedMesh)
  // -----------------------------------------------------------------------
  const concertBeams = [];
  let concertCrowdInst = null;
  let droneInst = null;
  const droneCount = 96;
  if (CONFIG.showConcertStage) {
    const stageGroup = new THREE.Group();
    stageGroup.position.set(-30, 0, 0);

    const deckMat = new THREE.MeshStandardMaterial({ color: 0x111827, roughness: 0.65, metalness: 0.35 });
    const deck = new THREE.Mesh(new THREE.BoxGeometry(16, 2.2, 34), deckMat);
    deck.position.y = 1.1; deck.castShadow = true; deck.receiveShadow = true;
    stageGroup.add(deck);

    const runway = new THREE.Mesh(new THREE.BoxGeometry(18, 1.9, 7), deckMat);
    runway.position.set(14, 0.95, 0);
    stageGroup.add(runway);

    const stripMat = new THREE.MeshBasicMaterial({ color: 0xf43f5e });
    [-3.55, 3.55].forEach(sz => {
      const s = new THREE.Mesh(new THREE.BoxGeometry(18, 0.25, 0.16), stripMat);
      s.position.set(14, 1.85, sz);
      stageGroup.add(s);
    });

    const trussBlack = new THREE.MeshStandardMaterial({ color: 0x1f2937, metalness: 0.85, roughness: 0.3 });
    [[-6.5, -15.5], [-6.5, 15.5], [6.5, -15.5], [6.5, 15.5]].forEach(tp => {
      const col = new THREE.Mesh(new THREE.BoxGeometry(1.1, 18.5, 1.1), trussBlack);
      col.position.set(tp[0], 11.2, tp[1]);
      stageGroup.add(col);
    });
    const canopy = new THREE.Mesh(new THREE.BoxGeometry(15.5, 1.3, 33.5), trussBlack);
    canopy.position.set(0, 20.6, 0);
    stageGroup.add(canopy);

    const screenTex = makeConcertScreenTexture();
    const screenMat = new THREE.MeshBasicMaterial({ map: screenTex });
    const screen = new THREE.Mesh(new THREE.PlaneGeometry(28, 14), screenMat);
    screen.rotation.y = Math.PI / 2;
    screen.position.set(-5.6, 11.5, 0);
    stageGroup.add(screen);

    [-19.5, 19.5].forEach(pz => {
      const pa = new THREE.Mesh(new THREE.BoxGeometry(2.6, 12.5, 3.2), deckMat);
      pa.position.set(3.5, 8.2, pz);
      stageGroup.add(pa);
      const sideLed = new THREE.Mesh(new THREE.PlaneGeometry(7.2, 10.5), screenMat);
      sideLed.rotation.y = Math.PI / 2;
      sideLed.position.set(4.9, 8.4, pz);
      stageGroup.add(sideLed);
    });

    const fohBase = new THREE.Mesh(new THREE.BoxGeometry(6.5, 4.2, 8.5), deckMat);
    fohBase.position.set(58, 2.1, 0);
    stageGroup.add(fohBase);
    const fohRoof = new THREE.Mesh(new THREE.BoxGeometry(7.5, 0.5, 9.5), trussBlack);
    fohRoof.position.set(58, 7.6, 0);
    stageGroup.add(fohRoof);

    const beamColors = [0xf43f5e, 0x38bdf8, 0xa855f7, 0xfbbf24];
    for (let bi = 0; bi < 4; bi++) {
      const bMat = new THREE.MeshBasicMaterial({
        color: beamColors[bi], transparent: true, opacity: 0.14,
        blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide
      });
      const cone = new THREE.Mesh(new THREE.ConeGeometry(7.5, 34, 16, 1, true), bMat);
      cone.position.set(6, 12, -10.5 + bi * 7);
      cone.rotation.z = -0.58;
      stageGroup.add(cone);
      concertBeams.push({ mesh: cone, phase: bi * 1.4 });
    }

    const count = 240;
    concertCrowdInst = new THREE.InstancedMesh(
      new THREE.SphereGeometry(0.42, 6, 6),
      new THREE.MeshBasicMaterial({ color: 0xffffff }),
      count
    );
    const wColors = [new THREE.Color(0xf43f5e), new THREE.Color(0x38bdf8), new THREE.Color(0xfbbf24), new THREE.Color(0xc084fc)];
    for (let k = 0; k < count; k++) {
      dummy.position.set(14 + rand() * 38, 1.0 + rand() * 0.4, (rand() - 0.5) * 44);
      dummy.scale.set(1, 1, 1);
      dummy.updateMatrix();
      concertCrowdInst.setMatrixAt(k, dummy.matrix);
      concertCrowdInst.setColorAt(k, wColors[k % wColors.length]);
    }
    concertCrowdInst.instanceMatrix.needsUpdate = true;
    if (concertCrowdInst.instanceColor) concertCrowdInst.instanceColor.needsUpdate = true;
    stageGroup.add(concertCrowdInst);
    scene.add(stageGroup);

    // Enjambre de drones luminosos formando coreografía sobre el estadio
    droneInst = new THREE.InstancedMesh(
      new THREE.SphereGeometry(0.82, 8, 8),
      new THREE.MeshBasicMaterial({ color: 0xffffff }),
      droneCount
    );
    const dColors = [new THREE.Color(0x38bdf8), new THREE.Color(0xf43f5e), new THREE.Color(0xfde047), new THREE.Color(0xc084fc)];
    for (let di = 0; di < droneCount; di++) {
      droneInst.setColorAt(di, dColors[di % dColors.length]);
    }
    if (droneInst.instanceColor) droneInst.instanceColor.needsUpdate = true;
    scene.add(droneInst);
  }

  // -----------------------------------------------------------------------
  // GRADERÍO MULTICAPA + AFICIÓN VIVA
  // -----------------------------------------------------------------------
  function buildBowlHalf(isFront) {
    const group = new THREE.Group();
    const startAngle = isFront ? 0.08 : Math.PI;
    const arcLen = isFront ? (Math.PI - 0.16) : Math.PI;

    const tiers = [
      { rInX: 56, rInZ: 38, rOutX: 67, rOutZ: 48, y0: 0.6, y1: 11.5, matIdx: 0 },
      { rInX: 66.5, rInZ: 47.5, rOutX: 79, rOutZ: 58, y0: 13.0, y1: 25.5, matIdx: 1 },
      { rInX: 78.5, rInZ: 57.5, rOutX: 90, rOutZ: 67.5, y0: 27.0, y1: 39.2, matIdx: 0 }
    ];

    const segs = 40;
    tiers.forEach(t => {
      const positions = [];
      const uvs = [];
      const indices = [];
      for (let i = 0; i <= segs; i++) {
        const u = i / segs;
        const ang = startAngle + u * arcLen;
        const c = Math.cos(ang), s = Math.sin(ang);
        positions.push(t.rInX * c, t.y0, t.rInZ * s); uvs.push(u, 0);
        positions.push(t.rOutX * c, t.y1, t.rOutZ * s); uvs.push(u, 1);
      }
      for (let i = 0; i < segs; i++) {
        const a = i * 2, b = a + 1, cc = a + 2, d = a + 3;
        indices.push(a, cc, b, b, cc, d);
      }
      const geo = new THREE.BufferGeometry();
      geo.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
      geo.setAttribute("uv", new THREE.Float32BufferAttribute(uvs, 2));
      geo.setIndex(indices);
      geo.computeVertexNormals();

      const seatMat = new THREE.MeshStandardMaterial({
        map: makeSeatingTexture(t.matIdx),
        roughness: 0.85,
        metalness: 0.08,
        side: THREE.DoubleSide,
        transparent: isFront && isCutaway,
        opacity: isFront && isCutaway ? Math.max(0.0, facadeAlpha * 0.28) : 1.0
      });
      const mesh = new THREE.Mesh(geo, seatMat);
      mesh.receiveShadow = true;
      if (!(isFront && isCutaway && facadeAlpha < 0.12)) group.add(mesh);
    });

    const vipColor = CONFIG.lighting === C.LIGHTING_DAY ? 0xffe4a3 : 0xfbbf24;
    const vipOpacity = isFront && isCutaway ? Math.max(0.0, facadeAlpha * 0.25) : 0.92;
    [{ rx: 66.8, rz: 47.8, y: 12.2 }, { rx: 78.8, rz: 57.8, y: 26.2 }].forEach(vr => {
      const pts = [];
      for (let i = 0; i <= segs; i++) {
        const ang = startAngle + (i / segs) * arcLen;
        pts.push(new THREE.Vector3(vr.rx * Math.cos(ang), vr.y, vr.rz * Math.sin(ang)));
      }
      const vipMesh = new THREE.Mesh(
        new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 36, 0.52, 6, false),
        new THREE.MeshBasicMaterial({ color: vipColor, transparent: vipOpacity < 0.99, opacity: vipOpacity })
      );
      if (vipOpacity > 0.05) group.add(vipMesh);
    });

    return group;
  }

  scene.add(buildBowlHalf(false));
  if (!isCutaway || facadeAlpha > 0.12) scene.add(buildBowlHalf(true));

  // -----------------------------------------------------------------------
  // GRADERÍO VIVO (~1.400 HINCHAS CON "LA OLA", BANDERAS, FLASHES,
  // GALERÍA INTERIOR DE LOCALES, PALCOS VIP, TIFOS Y SEÑALÉTICA INTERIOR)
  // -----------------------------------------------------------------------
  let crowdMesh = null;
  let crowdData = [];
  let intFlagInst = null;
  let intFlagData = [];
  let flashPoints = null;
  if (CONFIG.scenario !== C.SCENARIO_ENGINEERING) {
    const crowdCount = isCutaway ? 560 : 1280;
    crowdMesh = new THREE.InstancedMesh(
      new THREE.BoxGeometry(0.95, 1.58, 0.95),
      new THREE.MeshBasicMaterial({ color: 0xffffff }),
      crowdCount
    );
    const homeCols = [
      new THREE.Color(0xf8fafc), new THREE.Color(0xf8fafc), new THREE.Color(0xdbeafe),
      new THREE.Color(0x1d4ed8), new THREE.Color(0x0f2447), new THREE.Color(0xfbbf24)
    ];
    const awayCols = [new THREE.Color(0x2563eb), new THREE.Color(0x1e40af), new THREE.Color(0x60a5fa), new THREE.Color(0xf43f5e)];
    for (let i = 0; i < crowdCount; i++) {
      const tier = i % 3;
      const u = rand();
      const ang = isCutaway ? (Math.PI + u * Math.PI) : (u * Math.PI * 2);
      const f = 0.12 + rand() * 0.80;
      const rx = [56 + 11 * f, 66.5 + 12.5 * f, 78.5 + 11.5 * f][tier];
      const rz = [38 + 10 * f, 47.5 + 10.5 * f, 57.5 + 10 * f][tier];
      const y = [1.2 + 10.5 * f, 13.5 + 12 * f, 27.5 + 11.5 * f][tier];
      const scY = 0.82 + rand() * 0.36;
      const cx = rx * Math.cos(ang), cz = rz * Math.sin(ang);
      crowdData.push({ x: cx, y: y, z: cz, ang: ang, scY: scY, phase: rand() * 6.28 });
      dummy.position.set(cx, y, cz);
      dummy.rotation.set(0, -ang, 0);
      dummy.scale.set(1, scY, 1);
      dummy.updateMatrix();
      crowdMesh.setMatrixAt(i, dummy.matrix);
      // Sector visitante en una esquina alta
      const isAwaySec = (tier === 2 && ang > 0.25 && ang < 0.85);
      crowdMesh.setColorAt(i, isAwaySec ? awayCols[i % awayCols.length] : homeCols[i % homeCols.length]);
      if (i % 28 === 0 && intFlagData.length < 46) {
        intFlagData.push({ x: cx, y: y + 1.8, z: cz, ang: ang, phase: rand() * 6.28, col: i % 3 });
      }
    }
    crowdMesh.instanceMatrix.needsUpdate = true;
    if (crowdMesh.instanceColor) crowdMesh.instanceColor.needsUpdate = true;
    scene.add(crowdMesh);

    // Banderas ondeando dentro de la grada (Grada de Animación / Fondos)
    if (intFlagData.length > 0) {
      intFlagInst = new THREE.InstancedMesh(
        new THREE.PlaneGeometry(2.1, 1.3),
        new THREE.MeshBasicMaterial({ color: 0xffffff, side: THREE.DoubleSide }),
        intFlagData.length
      );
      const ifCols = [new THREE.Color(0xf8fafc), new THREE.Color(0xfbbf24), new THREE.Color(0x38bdf8)];
      intFlagData.forEach((fd, i) => intFlagInst.setColorAt(i, ifCols[fd.col % ifCols.length]));
      if (intFlagInst.instanceColor) intFlagInst.instanceColor.needsUpdate = true;
      scene.add(intFlagInst);
    }

    // Flashes de cámaras fotográficas en las gradas (especialmente al marcar gol)
    const flashCount = 85;
    const flashPos = new Float32Array(flashCount * 3);
    for (let i = 0; i < flashCount; i++) {
      const ang = isCutaway ? (Math.PI + rand() * Math.PI) : (rand() * Math.PI * 2);
      const rx = 62 + rand() * 22, rz = 44 + rand() * 18;
      flashPos[i * 3] = rx * Math.cos(ang);
      flashPos[i * 3 + 1] = 6 + rand() * 30;
      flashPos[i * 3 + 2] = rz * Math.sin(ang);
    }
    const fGeo = new THREE.BufferGeometry();
    fGeo.setAttribute("position", new THREE.BufferAttribute(flashPos, 3));
    flashPoints = new THREE.Points(
      fGeo,
      new THREE.PointsMaterial({ color: 0xffffff, size: 1.8, transparent: true, opacity: 0.0, blending: THREE.AdditiveBlending, depthWrite: false })
    );
    scene.add(flashPoints);
  }

  // Galería interior (locales/kioscos dentro del estadio, palcos VIP, maceteros, tifos y señalética)
  const intConcourseShops = [
    { label: "BAR NORTE · SNACKS", ang: Math.PI * 1.25, bg: "#7c2d12", acc: "#fbbf24" },
    { label: "TIENDA EXPRESS",     ang: Math.PI * 1.48, bg: "#0f2c66", acc: "#fde047" },
    { label: "BEBIDA · POPCORN",   ang: Math.PI * 1.72, bg: "#1e1b4b", acc: "#38bdf8" },
    { label: "MERCH · BUFANDAS",   ang: Math.PI * 1.90, bg: "#4c1d95", acc: "#e879f9" }
  ];
  if (!isCutaway) {
    intConcourseShops.push(
      { label: "BAR SUR · CAFÉ",   ang: Math.PI * 0.28, bg: "#14532d", acc: "#fde047" },
      { label: "SNACKS · ASEOS",   ang: Math.PI * 0.68, bg: "#1e293b", acc: "#38bdf8" }
    );
  }
  const intGlowMat = new THREE.MeshBasicMaterial({ color: 0xfde68a, transparent: true, opacity: 0.85 });
  intConcourseShops.forEach(ks => {
    const kg = new THREE.Group();
    const kx = 67.8 * Math.cos(ks.ang);
    const kz = 48.6 * Math.sin(ks.ang);
    const kiosk = new THREE.Mesh(new THREE.BoxGeometry(8.5, 2.2, 2.6), new THREE.MeshStandardMaterial({ color: 0x0f172a, roughness: 0.55 }));
    const counter = new THREE.Mesh(new THREE.PlaneGeometry(7.6, 1.1), intGlowMat);
    counter.position.set(0, -0.2, 1.35);
    const sign = new THREE.Mesh(
      new THREE.PlaneGeometry(8.4, 1.05),
      new THREE.MeshBasicMaterial({ map: makeShopSignTexture(ks.label, ks.bg, ks.acc) })
    );
    sign.position.set(0, 1.45, 1.35);
    kg.add(kiosk, counter, sign);
    kg.position.set(kx, 12.8, kz);
    kg.lookAt(0, 12.8, 0);
    scene.add(kg);

    // Mini fila de aficionados en el anillo interior
    for (let qi = -2; qi <= 2; qi += 1.3) {
      const fan = new THREE.Mesh(new THREE.CylinderGeometry(0.28, 0.30, 1.25, 6), new THREE.MeshBasicMaterial({ color: qi === 0 ? 0xf8fafc : 0x3b82f6 }));
      fan.position.set(kx * 0.96 + Math.sin(ks.ang) * qi, 12.2, kz * 0.96 - Math.cos(ks.ang) * qi);
      scene.add(fan);
    }
  });

  // Palcos VIP acristalados y cabina de prensa + maceteros decorativos interiores
  const skyboxAngs = [Math.PI * 1.32, Math.PI * 1.42, Math.PI * 1.52, Math.PI * 1.62, Math.PI * 1.72];
  skyboxAngs.forEach((sa, si) => {
    const sx = 79.6 * Math.cos(sa), sz = 58.6 * Math.sin(sa);
    const box = new THREE.Mesh(
      new THREE.BoxGeometry(10.2, 2.8, 3.0),
      new THREE.MeshStandardMaterial({ color: 0xfef08a, emissive: 0x78350f, emissiveIntensity: 0.55, transparent: true, opacity: 0.72, roughness: 0.25 })
    );
    box.position.set(sx, 27.6, sz);
    box.lookAt(0, 27.6, 0);
    scene.add(box);
    // Maceteros ornamentales en la terraza VIP
    const pot = new THREE.Mesh(new THREE.CylinderGeometry(0.65, 0.55, 0.9, 6), stoneCurbMat);
    pot.position.set(sx * 0.96, 26.8, sz * 0.96);
    const bush = new THREE.Mesh(new THREE.IcosahedronGeometry(0.85, 0), new THREE.MeshStandardMaterial({ color: 0x16a34a, roughness: 0.85 }));
    bush.position.set(sx * 0.96, 27.7, sz * 0.96);
    scene.add(pot, bush);
    if (si === 2) {
      const pressSign = new THREE.Mesh(
        new THREE.PlaneGeometry(9.6, 1.3),
        new THREE.MeshBasicMaterial({ map: makeShopSignTexture("PRENSA · PALCO VIP", "#0f172a", "#fbbf24") })
      );
      pressSign.position.set(sx * 0.96, 29.8, sz * 0.96);
      pressSign.lookAt(0, 29.8, 0);
      scene.add(pressSign);
    }
  });

  // Tifos / pancartas de hinchas y señalética de sectores + SALIDA emergencia
  const intBanners = [
    { text: "HALA MADRID  •  15 COPAS", ang: Math.PI * 1.5, rx: 56.2, rz: 38.2, y: 1.5, bg: "#0f2c66", fg: "#fde047", bd: "#f8fafc", w: 22 },
    { text: "FONDO NORTE · SECTOR 101–120", ang: Math.PI, rx: 66.2, rz: 47.2, y: 13.6, bg: "#1e293b", fg: "#f8fafc", bd: "#38bdf8", w: 20 },
    { text: "GRADA ESTE · SECTOR 201–224", ang: Math.PI * 1.82, rx: 66.2, rz: 47.2, y: 13.6, bg: "#0f172a", fg: "#fde047", bd: "#fbbf24", w: 18 },
    { text: "SALIDA ↑  ·  ASEOS / WC", ang: Math.PI * 1.15, rx: 78.2, rz: 57.2, y: 27.4, bg: "#14532d", fg: "#ffffff", bd: "#4ade80", w: 16 }
  ];
  if (!isCutaway) {
    intBanners.push(
      { text: "FONDO SUR · GRADA ANIMACIÓN", ang: 0.0, rx: 66.2, rz: 47.2, y: 13.6, bg: "#0f2c66", fg: "#ffffff", bd: "#fbbf24", w: 22 },
      { text: "REAL MADRID CF · BERNABÉU", ang: Math.PI * 0.5, rx: 56.2, rz: 38.2, y: 1.5, bg: "#f8fafc", fg: "#0f2c66", bd: "#1d4ed8", w: 24 }
    );
  }
  intBanners.forEach(bn => {
    const bm = new THREE.Mesh(
      new THREE.PlaneGeometry(bn.w, 2.2),
      new THREE.MeshBasicMaterial({ map: makeTifoBannerTexture(bn.text, bn.bg, bn.fg, bn.bd), side: THREE.DoubleSide })
    );
    bm.position.set(bn.rx * Math.cos(bn.ang), bn.y, bn.rz * Math.sin(bn.ang));
    bm.lookAt(0, bn.y, 0);
    scene.add(bm);
  });

  // -----------------------------------------------------------------------
  // FACHADA METÁLICA CON LAMAS HORIZONTALES (THREE.InstancedMesh + bumpMap)
  // -----------------------------------------------------------------------
  const metalTex = makeBrushedMetalTexture();
  const metalBump = makeNoiseBumpTexture(256, 64, true);
  function buildFacadeHeight(angle) {
    return 44.5 + 5.2 * Math.sin(angle * 2 - 0.35) + 2.4 * Math.cos(angle * 3 + 0.4);
  }
  function buildFacadeRadius(angle, yNorm) {
    const bulge = 1.0 + 0.085 * Math.sin(yNorm * Math.PI) + 0.03 * Math.cos(angle * 2);
    return { rx: 95 * bulge, rz: 72 * bulge };
  }

  function createLouverInstancedHalf(isFront, opacityVal) {
    const rings = 22, segs = 44;
    const total = rings * segs;
    const bladeMat = new THREE.MeshStandardMaterial({
      map: metalTex,
      bumpMap: metalBump,
      bumpScale: 0.08,
      color: CONFIG.lighting === C.LIGHTING_DAY ? 0xedf2f8 : (CONFIG.lighting === C.LIGHTING_SUNSET ? 0xf5d6c6 : 0xcad6e8),
      metalness: 0.90,
      roughness: 0.20,
      envMapIntensity: 1.25,
      transparent: opacityVal < 0.99,
      opacity: opacityVal
    });
    const inst = new THREE.InstancedMesh(new THREE.BoxGeometry(1.0, 0.62, 1.35), bladeMat, total);
    inst.castShadow = opacityVal > 0.5;
    inst.receiveShadow = true;

    const startAng = isFront ? 0.0 : Math.PI;
    const angSpan = Math.PI;
    let idx = 0;

    for (let r = 0; r < rings; r++) {
      const yNorm = (r + 0.5) / rings;
      for (let s = 0; s < segs; s++) {
        const ang = startAng + ((s + 0.5) / segs) * angSpan;
        const maxH = buildFacadeHeight(ang);
        const y = 1.6 + yNorm * (maxH - 1.6);
        const rad = buildFacadeRadius(ang, yNorm);
        const x = rad.rx * Math.cos(ang);
        const z = rad.rz * Math.sin(ang);
        const dAng = 0.02;
        const nx = rad.rx * Math.cos(ang + dAng);
        const nz = rad.rz * Math.sin(ang + dAng);
        const segLen = Math.hypot(nx - x, nz - z) * (angSpan / segs) / dAng * 1.04;

        dummy.position.set(x, y, z);
        dummy.lookAt(nx, y, nz);
        dummy.rotateY(Math.PI / 2);
        dummy.rotateX(0.18);
        dummy.scale.set(segLen, 1.0, 1.0);
        dummy.updateMatrix();
        inst.setMatrixAt(idx++, dummy.matrix);
      }
    }
    inst.instanceMatrix.needsUpdate = true;
    return inst;
  }

  scene.add(createLouverInstancedHalf(false, 1.0));
  const frontFacadeOpacity = isCutaway ? Math.min(facadeAlpha * 0.48, 0.45) : facadeAlpha;
  if (frontFacadeOpacity > 0.04) scene.add(createLouverInstancedHalf(true, frontFacadeOpacity));

  const ledStripMaterials = [];
  function buildLedRim(yNorm, isFront, opacityVal) {
    const pts = [];
    const startAng = isFront ? 0 : Math.PI;
    const steps = 40;
    for (let i = 0; i <= steps; i++) {
      const ang = startAng + (i / steps) * Math.PI;
      const rad = buildFacadeRadius(ang, yNorm);
      const y = 1.6 + yNorm * (buildFacadeHeight(ang) - 1.6);
      pts.push(new THREE.Vector3((rad.rx + 1.0) * Math.cos(ang), y, (rad.rz + 1.0) * Math.sin(ang)));
    }
    const mat = new THREE.MeshBasicMaterial({ color: 0x38bdf8, transparent: opacityVal < 0.99, opacity: opacityVal });
    ledStripMaterials.push(mat);
    return new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 44, 0.42, 6, false), mat);
  }
  scene.add(buildLedRim(0.96, false, 1.0));
  scene.add(buildLedRim(0.46, false, 0.85));
  if (frontFacadeOpacity > 0.08) scene.add(buildLedRim(0.96, true, frontFacadeOpacity));

  // -----------------------------------------------------------------------
  // CERCHAS PRINCIPALES Y TECHO RETRÁCTIL
  // -----------------------------------------------------------------------
  const trussMat = new THREE.MeshStandardMaterial({
    color: 0xdbe5f2, metalness: 0.82, roughness: 0.25, envMapIntensity: 1.15
  });
  [-24, 24].forEach(tz => {
    const topChord = new THREE.Mesh(new THREE.BoxGeometry(188, 1.9, 2.2), trussMat);
    topChord.position.set(0, 48.2, tz); topChord.castShadow = true;
    scene.add(topChord);
    const botChord = new THREE.Mesh(new THREE.BoxGeometry(180, 1.6, 2.0), trussMat);
    botChord.position.set(0, 44.6, tz);
    scene.add(botChord);
    for (let dx = -84; dx <= 84; dx += 12) {
      const diag = new THREE.Mesh(new THREE.BoxGeometry(0.9, 4.2, 0.9), trussMat);
      diag.position.set(dx, 46.4, tz);
      diag.rotation.z = ((dx / 12) % 2 === 0) ? 0.55 : -0.55;
      scene.add(diag);
    }
    const lightBar = new THREE.Mesh(
      new THREE.BoxGeometry(102, 0.65, 1.1),
      new THREE.MeshBasicMaterial({ color: CONFIG.lighting === C.LIGHTING_DAY ? 0xeef6ff : 0xffffff })
    );
    lightBar.position.set(0, 43.4, tz);
    scene.add(lightBar);
  });

  const roofOpenNorm = clamp(CONFIG.roofOpen / 100.0, 0, 1);
  const roofPanelMat = new THREE.MeshStandardMaterial({
    color: 0xeef4fc, metalness: 0.28, roughness: 0.38,
    transparent: true, opacity: isCutaway ? 0.48 : 0.88, side: THREE.DoubleSide
  });
  const roofGeo = new THREE.BoxGeometry(116, 0.8, 25.0);
  const roofNorth = new THREE.Mesh(roofGeo, roofPanelMat);
  const roofSouth = new THREE.Mesh(roofGeo, roofPanelMat);
  const slideOffset = roofOpenNorm * 27.5;
  roofNorth.position.set(0, 46.8, -12.6 - slideOffset);
  roofSouth.position.set(0, 46.8,  12.6 + slideOffset);
  roofNorth.castShadow = !isCutaway;
  roofSouth.castShadow = !isCutaway;
  scene.add(roofNorth, roofSouth);

  // -----------------------------------------------------------------------
  // VIDEOMARCADOR SUSPENDIDO 360° + glow sprites
  // -----------------------------------------------------------------------
  const boardCanvas = document.createElement("canvas");
  boardCanvas.width = 1024; boardCanvas.height = 128;
  const boardCtx = boardCanvas.getContext("2d");
  const boardTex = new THREE.CanvasTexture(boardCanvas);
  boardTex.wrapS = THREE.RepeatWrapping;
  boardTex.repeat.set(3, 1);
  boardTex.encoding = THREE.sRGBEncoding;

  function updateScoreboardCanvas(timeSec) {
    boardCtx.fillStyle = CONFIG.scenario === C.SCENARIO_CONCERT ? "#140724" : "#07142e";
    boardCtx.fillRect(0, 0, 1024, 128);
    boardCtx.fillStyle = CONFIG.scenario === C.SCENARIO_CONCERT ? "#ec4899" :
                         (CONFIG.scenario === C.SCENARIO_ENGINEERING ? "#a855f7" : "#fbbf24");
    boardCtx.fillRect(0, 0, 1024, 8);
    boardCtx.fillRect(0, 120, 1024, 8);
    boardCtx.textAlign = "center";
    boardCtx.textBaseline = "middle";

    if (CONFIG.scenario === C.SCENARIO_CONCERT) {
      for (let i = 0; i < 32; i++) {
        const bh = 18 + Math.abs(Math.sin(timeSec * 4.2 + i * 0.5)) * 78;
        boardCtx.fillStyle = i % 2 === 0 ? "rgba(236,72,153,0.45)" : "rgba(56,189,248,0.45)";
        boardCtx.fillRect(i * 32 + 4, 114 - bh, 24, bh);
      }
      boardCtx.fillStyle = "#ffffff";
      boardCtx.font = "bold 44px sans-serif";
      boardCtx.fillText("BERNABÉU LIVE  •  MADRID", 512, 66);
    } else if (CONFIG.scenario === C.SCENARIO_ENGINEERING) {
      boardCtx.fillStyle = "#e9d5ff";
      boardCtx.font = "bold 36px monospace";
      boardCtx.fillText("HIPOGEO 6 NIVELES  •  " + Math.round(liveHypoPct) + "%  •  UV ACTIVE", 512, 66);
    } else {
      const secs = Math.floor((timeSec + 42) % 60);
      const secStr = secs < 10 ? "0" + secs : "" + secs;
      const isGoal = matchState && matchState.goalFlashTimer > 0;
      if (isGoal) {
        boardCtx.fillStyle = "#b45309";
        boardCtx.fillRect(0, 0, 1024, 128);
        boardCtx.fillStyle = "#fef08a";
        boardCtx.font = "bold 52px sans-serif";
        boardCtx.fillText("¡GOOOL!  REAL MADRID " + matchState.homeScore + " - " + matchState.awayScore, 512, 66);
      } else {
        boardCtx.fillStyle = "#f8fafc";
        boardCtx.font = "bold 36px sans-serif";
        const sc = matchState ? (matchState.homeScore + " - " + matchState.awayScore) : "2 - 0";
        const ev = matchState ? matchState.eventLabel : "EN JUEGO";
        boardCtx.fillText("REAL MADRID  " + sc + "  RIVAL  •  78:" + secStr + "  •  " + ev, 512, 66);
      }
    }
    boardTex.needsUpdate = true;
  }
  updateScoreboardCanvas(0);

  const haloGeo = new THREE.CylinderGeometry(31, 31, 4.6, 64, 1, true);
  haloGeo.scale(1.62, 1.0, 1.0);
  const haloMesh = new THREE.Mesh(haloGeo, new THREE.MeshBasicMaterial({ map: boardTex, side: THREE.DoubleSide }));
  haloMesh.position.set(0, 34.5, 0);
  scene.add(haloMesh);

  if (CONFIG.lighting !== C.LIGHTING_DAY) {
    const scoreGlow = new THREE.Sprite(new THREE.SpriteMaterial({
      map: glowTex,
      color: CONFIG.scenario === C.SCENARIO_CONCERT ? 0xf472b6 : 0x38bdf8,
      transparent: true, opacity: 0.16, blending: THREE.AdditiveBlending, depthWrite: false
    }));
    scoreGlow.position.set(0, 34.5, 0);
    scoreGlow.scale.set(95, 34, 1);
    scene.add(scoreGlow);
  }

  const cableMat = new THREE.MeshBasicMaterial({ color: 0x94a3b8 });
  for (let ai = 0; ai < 8; ai++) {
    const ang = (ai / 8) * Math.PI * 2;
    const cable = new THREE.Mesh(new THREE.CylinderGeometry(0.12, 0.12, 9.5, 5), cableMat);
    cable.position.set(48 * Math.cos(ang), 39.8, 29 * Math.sin(ang));
    scene.add(cable);
  }

  // -----------------------------------------------------------------------
  // Mejora 3: Cotas / etiquetas 3D proyectadas a HTML
  // -----------------------------------------------------------------------
  const annoDefs = [
    { text: "Césped / Losa Y = 0 m", pos: new THREE.Vector3(0, 1.2, 0), cls: "" },
    { text: "Hipogeo N1–N6 (-6.5 a -27.5 m)", pos: new THREE.Vector3(0, -16, 18), cls: "uv" },
    { text: "Cercha Norte (+48 m)", pos: new THREE.Vector3(0, 49.5, -24), cls: "" },
    { text: "Cercha Sur (+48 m)", pos: new THREE.Vector3(0, 49.5, 24), cls: "" },
    { text: "Videomarcador 360°", pos: new THREE.Vector3(0, 36.8, -30), cls: "gold" },
    { text: "Metro Bernabéu L10", pos: new THREE.Vector3(-122, 10.5, -4), cls: "" },
    { text: "Tienda Oficial RM", pos: new THREE.Vector3(-108, 7.6, -56), cls: "gold" },
    { text: "Parque y Estanque (Patos)", pos: new THREE.Vector3(175, 7.2, 46), cls: "" },
    { text: "Galería Interior · Locales", pos: new THREE.Vector3(0, 16.0, -49), cls: "uv" }
  ];
  if (CONFIG.showConcertStage) {
    annoDefs.push({ text: "Escenario Principal", pos: new THREE.Vector3(-30, 22, 0), cls: "gold" });
  }
  const annoEls = annoDefs.map(d => {
    const el = document.createElement("div");
    el.className = "anno-label" + (d.cls ? " " + d.cls : "");
    el.textContent = d.text;
    el.style.display = "none";
    annotationsLayer.appendChild(el);
    return { el: el, pos: d.pos };
  });
  const projVec = new THREE.Vector3();

  function updateAnnotations() {
    if (!annotationsVisible) {
      annoEls.forEach(a => { a.el.style.display = "none"; });
      return;
    }
    const w = root.clientWidth || initW;
    const h = root.clientHeight || initH;
    annoEls.forEach(a => {
      projVec.copy(a.pos).project(camera);
      if (projVec.z > 1 || projVec.x < -1.05 || projVec.x > 1.05 || projVec.y < -1.05 || projVec.y > 1.05) {
        a.el.style.display = "none";
      } else {
        a.el.style.display = "block";
        a.el.style.left = ((projVec.x * 0.5 + 0.5) * w) + "px";
        a.el.style.top = ((-projVec.y * 0.5 + 0.5) * h) + "px";
      }
    });
  }

  // -----------------------------------------------------------------------
  // Botones interactivos del HUD
  // -----------------------------------------------------------------------
  btnOrbit.addEventListener("click", function () {
    controls.autoRotate = !controls.autoRotate;
    btnOrbit.classList.toggle("active", controls.autoRotate);
  });

  btnHypoPlay.addEventListener("click", function () {
    hypoAnimating = !hypoAnimating;
    btnHypoPlay.textContent = hypoAnimating ? "⏸ Pausar hipogeo" : "▶ Animar hipogeo";
    btnHypoPlay.classList.toggle("active-purple", hypoAnimating);
  });

  btnAnnotations.addEventListener("click", function () {
    annotationsVisible = !annotationsVisible;
    btnAnnotations.classList.toggle("active", annotationsVisible);
    updateAnnotations();
  });

  btnFollowBall.addEventListener("click", function () {
    followBall = !followBall;
    btnFollowBall.classList.toggle("active-gold", followBall);
    if (followBall) camTransition = null;
  });

  btnResetCam.addEventListener("click", function () {
    followBall = false;
    btnFollowBall.classList.remove("active-gold");
    camTransition = {
      startPos: camera.position.clone(),
      endPos: activePreset.pos.clone(),
      startTarget: controls.target.clone(),
      endTarget: activePreset.target.clone(),
      t: 0
    };
  });

  // -----------------------------------------------------------------------
  // Bucle de animación a 60 FPS + medidor FPS real
  // -----------------------------------------------------------------------
  const clock = new THREE.Clock();
  let lastTime = 0;
  let lastBoardUpdate = -1;
  let fpsFrames = 0;
  let fpsLastCheck = 0;

  function animate() {
    requestAnimationFrame(animate);
    const t = clock.getElapsedTime();
    const dt = Math.min(0.05, t - lastTime);
    lastTime = t;

    // Contador FPS real promediado cada 0.45s
    fpsFrames++;
    if (t - fpsLastCheck >= 0.45) {
      const fps = Math.round(fpsFrames / (t - fpsLastCheck));
      fpsEl.textContent = Math.min(144, Math.max(1, fps)) + " FPS";
      fpsFrames = 0;
      fpsLastCheck = t;
    }

    if (camTransition) {
      camTransition.t = Math.min(1, camTransition.t + dt * 1.9);
      const k = smoothstep(camTransition.t);
      camera.position.lerpVectors(camTransition.startPos, camTransition.endPos, k);
      controls.target.lerpVectors(camTransition.startTarget, camTransition.endTarget, k);
      if (camTransition.t >= 1) camTransition = null;
    }

    controls.update();

    if (hypoAnimating) {
      liveHypoPct += hypoDirection * dt * 16.0;
      if (liveHypoPct >= 100.0) { liveHypoPct = 100.0; hypoDirection = -1; }
      if (liveHypoPct <= 0.0) { liveHypoPct = 0.0; hypoDirection = 1; }
      applyHypogeumProgress(liveHypoPct);
    }

    // Tráfico urbano animado por las avenidas
    if (carBodyInst && trafficCars.length > 0) {
      for (let ti = 0; ti < trafficCars.length; ti++) {
        const tc = trafficCars[ti];
        tc.pos += tc.dir * tc.speed * dt;
        const limit = tc.axis === "x" ? 215 : 200;
        if (tc.pos > limit) tc.pos = -limit;
        if (tc.pos < -limit) tc.pos = limit;
        const cx = tc.axis === "x" ? tc.pos : tc.laneX;
        const cz = tc.axis === "z" ? tc.pos : tc.laneZ;
        placeCarInstance(carSpots.length + ti, cx, cz, tc.ry, null);
      }
      carBodyInst.instanceMatrix.needsUpdate = true;
      carCabinInst.instanceMatrix.needsUpdate = true;
      carHeadInst.instanceMatrix.needsUpdate = true;
      carTailInst.instanceMatrix.needsUpdate = true;
    }

    // Semáforos ciclando Verde → Ámbar → Rojo
    trafficLights.forEach(tl => {
      const cyc = (t * 0.45 + tl.phase) % 6.0;
      tl.gMat.color.setHex(cyc < 2.6 ? 0x22c55e : 0x14532d);
      tl.yMat.color.setHex((cyc >= 2.6 && cyc < 3.4) ? 0xfacc15 : 0x3f3f46);
      tl.rMat.color.setHex(cyc >= 3.4 ? 0xef4444 : 0x450a0a);
    });

    // Chorros de agua animados en Parque Bernabéu
    fountainJets.forEach(fj => {
      const sc = 0.8 + 0.35 * Math.sin(t * 4.5 + fj.phase);
      fj.mesh.scale.set(1, sc, 1);
    });

    // Oleada de hinchas y peatones exteriores (orientados hacia su marcha)
    if (pedBodyInst && pedHeadInst) {
      for (let i = 0; i < pedCount; i++) {
        const pd = pedData[i];
        let x = pd.bx, z = pd.bz, bob = 0, ry = 0;
        if (pd.isWalker) {
          const ph = t * pd.speed + pd.phase;
          const offset = Math.sin(ph) * pd.span;
          const dir = Math.cos(ph) >= 0 ? 1 : -1;
          if (pd.axis === 0) { z += offset; ry = dir > 0 ? Math.PI / 2 : -Math.PI / 2; }
          else { x += offset; ry = dir > 0 ? 0 : Math.PI; }
          bob = Math.abs(Math.sin(t * 5.2 + pd.phase)) * 0.14;
        } else if (pd.role === "cheering") {
          bob = Math.abs(Math.sin(t * 4.8 + pd.phase)) * 0.24;
        } else {
          bob = Math.sin(t * 2.1 + pd.phase) * 0.05;
        }
        dummy.position.set(x, 0.65 * pd.scale + bob, z);
        dummy.rotation.set(0, ry, 0);
        dummy.scale.set(pd.scale, pd.scale, pd.scale);
        dummy.updateMatrix();
        pedBodyInst.setMatrixAt(i, dummy.matrix);

        dummy.position.set(x, 1.54 * pd.scale + bob, z);
        dummy.updateMatrix();
        pedHeadInst.setMatrixAt(i, dummy.matrix);
      }
      pedBodyInst.instanceMatrix.needsUpdate = true;
      pedHeadInst.instanceMatrix.needsUpdate = true;
    }

    // Banderas exteriores en Fan Zone
    if (extFlagInst) {
      for (let i = 0; i < extFlagData.length; i++) {
        const fd = extFlagData[i];
        dummy.position.set(fd.x + 0.72, 2.75, fd.z);
        dummy.rotation.set(0, Math.sin(t * 4.2 + fd.phase) * 0.45, Math.sin(t * 3.1 + fd.phase) * 0.14);
        dummy.scale.set(1, 1, 1);
        dummy.updateMatrix();
        extFlagInst.setMatrixAt(i, dummy.matrix);
      }
      extFlagInst.instanceMatrix.needsUpdate = true;
    }

    // Animales: bandada de aves en vuelo con aleteo (rumbo tangente exacto)
    for (let i = 0; i < birdCount; i++) {
      const bd = birdData[i];
      const ang = t * bd.speed + bd.phase;
      const bx = bd.centerX + Math.cos(ang) * bd.radius;
      const bz = bd.centerZ + Math.sin(ang) * bd.radius * 0.78;
      const vx = -Math.sin(ang) * bd.radius * bd.speed;
      const vz = Math.cos(ang) * bd.radius * 0.78 * bd.speed;
      const by = bd.alt + Math.sin(t * 1.4 + bd.phase) * 2.8;
      const flap = Math.sin(t * bd.flapSpeed + bd.phase) * 0.52;
      const heading = Math.atan2(-vz, vx);
      const wingOffX = -Math.sin(heading) * 0.52;
      const wingOffZ = -Math.cos(heading) * 0.52;
      dummy.position.set(bx + wingOffX, by, bz + wingOffZ);
      dummy.rotation.set(flap, heading + Math.PI / 2, 0);
      dummy.scale.set(1, 1, 1);
      dummy.updateMatrix();
      birdWingL.setMatrixAt(i, dummy.matrix);

      dummy.position.set(bx - wingOffX, by, bz - wingOffZ);
      dummy.rotation.set(-flap, heading + Math.PI / 2, 0);
      dummy.updateMatrix();
      birdWingR.setMatrixAt(i, dummy.matrix);
    }
    birdWingL.instanceMatrix.needsUpdate = true;
    birdWingR.instanceMatrix.needsUpdate = true;

    // Palomas picoteando por la plaza
    for (let i = 0; i < pigeonData.length; i++) {
      const pg = pigeonData[i];
      const hop = Math.max(0, Math.sin(t * 4.2 + pg.phase)) * 0.14;
      dummy.position.set(pg.bx + Math.sin(t * 0.5 + pg.phase) * 0.8, 0.2 + hop, pg.bz + Math.cos(t * 0.4 + pg.phase) * 0.8);
      dummy.rotation.set(0, t * 0.6 + pg.phase, 0);
      dummy.scale.set(1, 1, 1);
      dummy.updateMatrix();
      pigeonInst.setMatrixAt(i, dummy.matrix);
    }
    pigeonInst.instanceMatrix.needsUpdate = true;

    // Patos nadando en el estanque de Parque Bernabéu (rumbo tangente exacto)
    for (let i = 0; i < duckCount; i++) {
      const dk = duckData[i];
      const a = t * dk.speed + dk.phase;
      const dx = parkCenter.x + Math.cos(a) * dk.rx;
      const dz = parkCenter.z + Math.sin(a) * dk.rz;
      const dvx = -Math.sin(a) * dk.rx * dk.speed;
      const dvz = Math.cos(a) * dk.rz * dk.speed;
      const ry = Math.atan2(-dvz, dvx);
      dummy.position.set(dx, 0.20, dz);
      dummy.rotation.set(0, ry, 0);
      dummy.scale.set(1, 1, 1);
      dummy.updateMatrix();
      duckBodyInst.setMatrixAt(i, dummy.matrix);

      dummy.position.set(dx + Math.cos(ry) * 0.42, 0.44, dz - Math.sin(ry) * 0.42);
      dummy.updateMatrix();
      duckHeadInst.setMatrixAt(i, dummy.matrix);
    }
    duckBodyInst.instanceMatrix.needsUpdate = true;
    duckHeadInst.instanceMatrix.needsUpdate = true;

    // Perros paseando con cola animada
    dogGroups.forEach(dg => {
      const dd = dg.data;
      const ph = t * dd.speed + dd.phase;
      const off = Math.sin(ph) * dd.span;
      const dir = Math.cos(ph) >= 0 ? 1 : -1;
      if (dd.axis === "z") {
        dg.group.position.set(dd.x, 0, dd.z + off);
        dg.group.rotation.y = dir > 0 ? -Math.PI / 2 : Math.PI / 2;
      } else {
        dg.group.position.set(dd.x + off, 0, dd.z);
        dg.group.rotation.y = dir > 0 ? 0 : Math.PI;
      }
      dg.tail.rotation.y = Math.sin(t * 11.0 + dd.phase) * 0.45;
    });

    // Ardillas saltando cerca de los árboles del parque
    for (let i = 0; i < squirrelData.length; i++) {
      const sq = squirrelData[i];
      const hop = Math.abs(Math.sin(t * 5.0 + sq.phase)) * 0.35;
      dummy.position.set(sq.bx + Math.sin(t * 1.1 + sq.phase) * 2.2, 0.16 + hop, sq.bz + Math.cos(t * 0.9 + sq.phase) * 2.0);
      dummy.rotation.set(0, t + sq.phase, 0);
      dummy.scale.set(1, 1, 1);
      dummy.updateMatrix();
      squirrelInst.setMatrixAt(i, dummy.matrix);
    }
    squirrelInst.instanceMatrix.needsUpdate = true;

    // Deriva sutil de partículas atmosféricas
    atmPoints.rotation.y = t * 0.015;
    atmPoints.position.y = Math.sin(t * 0.4) * 1.2;

    // Simulación realista de partido de fútbol
    updateMatchSimulation(dt, t);

    // Cámara seguimiento opcional de la pelota
    if (followBall && ballMesh && matchGroup && matchGroup.visible) {
      const targetLook = new THREE.Vector3(ballMesh.position.x, Math.max(1.2, ballMesh.position.y), ballMesh.position.z);
      const desiredCam = new THREE.Vector3(ballMesh.position.x - 24, 15.5, ballMesh.position.z + 28);
      controls.target.lerp(targetLook, Math.min(1, dt * 4.5));
      camera.position.lerp(desiredCam, Math.min(1, dt * 2.6));
    }

    // Drone show animado sobre el estadio en Concierto
    if (droneInst) {
      for (let di = 0; di < droneCount; di++) {
        const ring = di < 48 ? 0 : 1;
        const idx = ring === 0 ? di : di - 48;
        const totalInRing = 48;
        const ang = (idx / totalInRing) * Math.PI * 2 + t * (ring === 0 ? 0.35 : -0.24);
        const rad = ring === 0 ? (34 + Math.sin(t * 1.2 + idx * 0.5) * 4) : (52 + Math.cos(t * 0.9 + idx * 0.4) * 5);
        const y = (ring === 0 ? 64 : 74) + Math.sin(t * 2.0 + idx * 0.35) * 3.2;
        dummy.position.set(Math.cos(ang) * rad * 1.25, y, Math.sin(ang) * rad * 0.85);
        dummy.rotation.set(0, 0, 0);
        const sc = 0.8 + 0.35 * Math.sin(t * 3.5 + di);
        dummy.scale.set(sc, sc, sc);
        dummy.updateMatrix();
        droneInst.setMatrixAt(di, dummy.matrix);
      }
      droneInst.instanceMatrix.needsUpdate = true;
    }

    const isGoalCelebration = matchState && matchState.goalFlashTimer > 0;
    adRibbonTex.offset.x = (t * 0.06) % 1;
    if (isGoalCelebration) {
      adRibbonMat.color.setHSL(0.12, 0.95, 0.62 + 0.16 * Math.sin(t * 16));
    } else {
      adRibbonMat.color.setHex(0xffffff);
    }

    if (t - lastBoardUpdate > 0.12) {
      updateScoreboardCanvas(t);
      boardTex.offset.x = (t * 0.04) % 1;
      lastBoardUpdate = t;
    }

    const hueShift = isGoalCelebration
      ? 0.12
      : ((CONFIG.scenario === C.SCENARIO_CONCERT)
          ? (0.82 + Math.sin(t * 0.8) * 0.14)
          : (CONFIG.scenario === C.SCENARIO_ENGINEERING ? 0.77 : 0.58 + Math.sin(t * 0.45) * 0.04));
    const sat = CONFIG.lighting === C.LIGHTING_DAY ? 0.45 : 0.9;
    const lightVal = isGoalCelebration ? (0.62 + 0.18 * Math.sin(t * 14)) : (CONFIG.lighting === C.LIGHTING_DAY ? 0.72 : 0.62);
    ledStripMaterials.forEach((m, idx) => {
      m.color.setHSL((hueShift + idx * 0.03) % 1.0, sat, lightVal);
    });

    cornerFlags.forEach(cf => { cf.pennant.rotation.y = Math.sin(t * 4.5 + cf.phase) * 0.25; });
    if (crowdMesh && crowdData.length > 0) {
      // "La Ola" mexicana recorriendo el graderío + salto euforia en gol
      const waveAng = (t * 0.9) % (Math.PI * 2);
      for (let i = 0; i < crowdData.length; i++) {
        const cd = crowdData[i];
        let diff = Math.abs(cd.ang - waveAng);
        if (diff > Math.PI) diff = Math.PI * 2 - diff;
        const waveBoost = diff < 0.42 ? Math.cos((diff / 0.42) * Math.PI * 0.5) * 1.15 : 0;
        const goalJump = isGoalCelebration ? Math.abs(Math.sin(t * 9.0 + cd.phase)) * 1.45 : 0;
        dummy.position.set(cd.x, cd.y + waveBoost + goalJump, cd.z);
        dummy.rotation.set(0, -cd.ang, 0);
        dummy.scale.set(1, cd.scY + (waveBoost + goalJump) * 0.2, 1);
        dummy.updateMatrix();
        crowdMesh.setMatrixAt(i, dummy.matrix);
      }
      crowdMesh.instanceMatrix.needsUpdate = true;
    }
    if (intFlagInst) {
      for (let i = 0; i < intFlagData.length; i++) {
        const fd = intFlagData[i];
        const gAmp = isGoalCelebration ? 0.85 : 0.35;
        dummy.position.set(fd.x, fd.y + (isGoalCelebration ? Math.abs(Math.sin(t * 8 + fd.phase)) * 1.1 : 0), fd.z);
        dummy.rotation.set(0, -fd.ang + Math.sin(t * 4.5 + fd.phase) * gAmp, Math.sin(t * 3.8 + fd.phase) * 0.18);
        dummy.scale.set(1, 1, 1);
        dummy.updateMatrix();
        intFlagInst.setMatrixAt(i, dummy.matrix);
      }
      intFlagInst.instanceMatrix.needsUpdate = true;
    }
    if (flashPoints) {
      flashPoints.material.opacity = isGoalCelebration ? (0.45 + 0.5 * Math.abs(Math.sin(t * 16))) : (Math.sin(t * 9) > 0.92 ? 0.55 : 0.08);
    }
    if (concertCrowdInst) concertCrowdInst.position.y = Math.abs(Math.sin(t * 3.6)) * 0.28;

    concertBeams.forEach(b => {
      b.mesh.rotation.x = Math.sin(t * 0.9 + b.phase) * 0.22;
      b.mesh.rotation.z = -0.58 + Math.cos(t * 0.7 + b.phase) * 0.14;
    });

    trayUvMaterials.forEach((entry, idx) => {
      if (entry.active) {
        const pulse = 0.82 + 0.18 * Math.sin(t * 2.2 + idx * 0.7);
        entry.mat.color.setRGB(0.92 * pulse, 0.36 * pulse, 0.98 * pulse);
      }
    });

    updateAnnotations();
    renderer.render(scene, camera);
  }
  animate();

  function handleResize() {
    const w = Math.max(320, root.clientWidth || window.innerWidth || 960);
    const h = Math.max(320, root.clientHeight || window.innerHeight || 640);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    renderer.setSize(w, h);
  }
  window.addEventListener("resize", handleResize);
  if (typeof ResizeObserver !== "undefined") {
    const ro = new ResizeObserver(handleResize);
    ro.observe(root);
  }
})();
</script>
</body>
</html>
"""
