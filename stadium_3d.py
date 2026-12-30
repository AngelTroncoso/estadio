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
      <button type="button" class="hud-btn" id="btn-reset-cam" title="Volver al encuadre recomendado">⌂ Reiniciar cámara</button>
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
  const btnResetCam = document.getElementById("btn-reset-cam");
  const annotationsLayer = document.getElementById("annotations-layer");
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

  function makeShopSignTexture(label, bgHex, accentHex) {
    const c = document.createElement("canvas");
    c.width = 512; c.height = 96;
    const ctx = c.getContext("2d");
    ctx.fillStyle = bgHex;
    ctx.fillRect(0, 0, 512, 96);
    ctx.fillStyle = accentHex;
    ctx.fillRect(0, 0, 512, 8);
    ctx.fillRect(0, 88, 512, 8);
    ctx.fillStyle = "#f8fafc";
    ctx.font = "bold 40px sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(label, 256, 50);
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

  const roadMat = new THREE.MeshStandardMaterial({
    color: CONFIG.lighting === C.LIGHTING_DAY ? 0x4b5563 : 0x1f2937,
    roughness: 0.92,
    metalness: 0.04
  });
  const castellana = new THREE.Mesh(new THREE.PlaneGeometry(34, 420), roadMat);
  castellana.rotation.x = -Math.PI / 2;
  castellana.position.set(-148, -0.26, 0);
  castellana.receiveShadow = true;
  scene.add(castellana);

  const laneMat = new THREE.MeshBasicMaterial({ color: 0xe2e8f0, transparent: true, opacity: 0.55 });
  for (let lz = -190; lz <= 190; lz += 22) {
    const dash = new THREE.Mesh(new THREE.PlaneGeometry(0.6, 10), laneMat);
    dash.rotation.x = -Math.PI / 2;
    dash.position.set(-148, -0.22, lz);
    scene.add(dash);
  }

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

  // Arbolado perimetral en THREE.InstancedMesh
  const treeCoords = [];
  for (let tz = -155; tz <= 155; tz += 22) {
    treeCoords.push([-125, tz]);
    treeCoords.push([-172, tz]);
    if (Math.abs(tz) > 48) treeCoords.push([126, tz]);
  }
  for (let tx = -95; tx <= 95; tx += 24) {
    treeCoords.push([tx, -108]);
    if (!isCutaway || Math.abs(tx) > 80) treeCoords.push([tx, 108]);
  }
  const trunkInst = new THREE.InstancedMesh(
    new THREE.CylinderGeometry(0.45, 0.65, 5.2, 6),
    new THREE.MeshStandardMaterial({ color: 0x5c4033, roughness: 0.95 }),
    treeCoords.length
  );
  const crownInst = new THREE.InstancedMesh(
    new THREE.IcosahedronGeometry(3.6, 1),
    new THREE.MeshStandardMaterial({
      color: CONFIG.lighting === C.LIGHTING_DAY ? 0x2f7d47 : (CONFIG.lighting === C.LIGHTING_SUNSET ? 0x3b623b : 0x1d4a33),
      roughness: 0.88
    }),
    treeCoords.length
  );
  const dummy = new THREE.Object3D();
  treeCoords.forEach((tc, idx) => {
    const sc = 0.85 + rand() * 0.45;
    dummy.position.set(tc[0], 2.2 * sc, tc[1]);
    dummy.scale.set(sc, sc, sc);
    dummy.rotation.set(0, rand() * Math.PI, 0);
    dummy.updateMatrix();
    trunkInst.setMatrixAt(idx, dummy.matrix);

    dummy.position.set(tc[0], 6.0 * sc, tc[1]);
    dummy.scale.set(sc, sc * (0.9 + rand() * 0.3), sc);
    dummy.updateMatrix();
    crownInst.setMatrixAt(idx, dummy.matrix);
  });
  trunkInst.instanceMatrix.needsUpdate = true;
  crownInst.instanceMatrix.needsUpdate = true;
  scene.add(trunkInst, crownInst);

  // Farolas con halos suaves
  const lampPositions = [];
  for (let i = 0; i < 16; i++) {
    const ang = (i / 16) * Math.PI * 2;
    const lx = 118 * Math.cos(ang);
    const lz = 96 * Math.sin(ang);
    if (isCutaway && lz > 38 && Math.abs(lx) < 88) continue;
    lampPositions.push([lx, lz]);
  }
  const poleMat = new THREE.MeshStandardMaterial({ color: 0x334155, metalness: 0.8, roughness: 0.35 });
  const bulbMat = new THREE.MeshBasicMaterial({ color: CONFIG.lighting === C.LIGHTING_DAY ? 0xf8fafc : 0xfde68a });
  const haloSpriteMat = new THREE.MeshBasicMaterial({
    color: 0xfef08a,
    transparent: true,
    opacity: CONFIG.lighting === C.LIGHTING_NIGHT ? 0.22 : (CONFIG.lighting === C.LIGHTING_SUNSET ? 0.14 : 0.0),
    blending: THREE.AdditiveBlending,
    depthWrite: false
  });
  lampPositions.forEach(lp => {
    const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.18, 0.24, 7.2, 6), poleMat);
    pole.position.set(lp[0], 3.3, lp[1]);
    scene.add(pole);
    const bulb = new THREE.Mesh(new THREE.SphereGeometry(0.55, 8, 8), bulbMat);
    bulb.position.set(lp[0], 7.1, lp[1]);
    scene.add(bulb);
    if (CONFIG.lighting !== C.LIGHTING_DAY) {
      const halo = new THREE.Mesh(new THREE.SphereGeometry(2.6, 8, 8), haloSpriteMat);
      halo.position.set(lp[0], 7.1, lp[1]);
      scene.add(halo);
    }
  });

  // Silueta urbana
  const bldgTex = makeBuildingFacadeTexture(CONFIG.lighting);
  const bldgMat = new THREE.MeshStandardMaterial({ map: bldgTex, roughness: 0.78, metalness: 0.22 });
  [
    [-225, -110, 32, 82, 26], [-230, -52, 28, 108, 30], [-228, 18, 34, 74, 28],
    [-224, 88, 30, 96, 26], [-210, 152, 36, 62, 28],
    [-115, -185, 42, 68, 28], [-45, -195, 38, 88, 30], [25, -192, 46, 58, 26],
    [102, -182, 34, 92, 28], [185, -145, 36, 64, 30],
    [220, -68, 30, 78, 28], [225, 10, 34, 56, 30], [218, 84, 32, 70, 26]
  ].forEach(bp => {
    const bm = new THREE.Mesh(new THREE.BoxGeometry(bp[2], bp[3], bp[4]), bldgMat);
    bm.position.set(bp[0], bp[3] / 2 - 0.5, bp[1]);
    scene.add(bm);
  });

  // -----------------------------------------------------------------------
  // ENTORNO VIVO REAL: Parkings con autos/autobuses, locales y peatones
  // (Todo ubicado en laterales/trasera para no tapar el corte del hipogeo)
  // -----------------------------------------------------------------------
  const parkTex = makeParkingLotTexture();
  const parkMat = new THREE.MeshStandardMaterial({
    map: parkTex, roughness: 0.9, metalness: 0.05
  });
  const lotConfigs = [
    { x: 158, z: -26, w: 46, d: 88, ry: Math.PI / 2 },  // Lateral Este
    { x: -18, z: -136, w: 96, d: 40, ry: 0 }             // Zona Norte/Trasera
  ];
  const carSpots = [];
  lotConfigs.forEach(lot => {
    const asphalt = new THREE.Mesh(new THREE.PlaneGeometry(lot.w, lot.d), parkMat);
    asphalt.rotation.x = -Math.PI / 2;
    asphalt.rotation.z = lot.ry;
    asphalt.position.set(lot.x, -0.22, lot.z);
    asphalt.receiveShadow = true;
    scene.add(asphalt);

    // Caseta y barrera de control de acceso
    const boothX = lot.ry === 0 ? lot.x - lot.w / 2 + 3.5 : lot.x - 19;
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

    // Coordenadas ordenadas de autos en dos filas
    const isRot = lot.ry !== 0;
    const rows = [-1, 1];
    const countAlong = 11;
    for (let rIdx = 0; rIdx < rows.length; rIdx++) {
      for (let k = 0; k < countAlong; k++) {
        if (rand() < 0.12) continue; // algunas plazas libres realistas
        const offAlong = -0.41 + (k / (countAlong - 1)) * 0.82;
        if (isRot) {
          carSpots.push({
            x: lot.x + rows[rIdx] * 13.5,
            z: lot.z + offAlong * lot.d,
            ry: rows[rIdx] < 0 ? 0 : Math.PI
          });
        } else {
          carSpots.push({
            x: lot.x + offAlong * lot.w,
            z: lot.z + rows[rIdx] * 11.8,
            ry: rows[rIdx] < 0 ? Math.PI / 2 : -Math.PI / 2
          });
        }
      }
    }
  });

  // Flota de autos estilizados en THREE.InstancedMesh (~75–85 vehículos)
  const carCount = carSpots.length;
  if (carCount > 0) {
    const carBodyInst = new THREE.InstancedMesh(
      new THREE.BoxGeometry(4.4, 1.05, 2.0),
      new THREE.MeshStandardMaterial({ color: 0xffffff, metalness: 0.6, roughness: 0.35 }),
      carCount
    );
    const carCabinInst = new THREE.InstancedMesh(
      new THREE.BoxGeometry(2.35, 0.85, 1.75),
      new THREE.MeshStandardMaterial({ color: 0x111827, metalness: 0.7, roughness: 0.2 }),
      carCount
    );
    const carHeadInst = new THREE.InstancedMesh(
      new THREE.BoxGeometry(0.18, 0.25, 1.55),
      new THREE.MeshBasicMaterial({ color: CONFIG.lighting === C.LIGHTING_DAY ? 0xe2e8f0 : 0xfef08a }),
      carCount
    );
    const carTailInst = new THREE.InstancedMesh(
      new THREE.BoxGeometry(0.18, 0.24, 1.55),
      new THREE.MeshBasicMaterial({ color: CONFIG.lighting === C.LIGHTING_DAY ? 0x991b1b : 0xef4444 }),
      carCount
    );
    const carColors = [
      new THREE.Color(0xf8fafc), new THREE.Color(0x1f2937), new THREE.Color(0x3b82f6),
      new THREE.Color(0x94a3b8), new THREE.Color(0xdc2626), new THREE.Color(0x475569),
      new THREE.Color(0x0f172a), new THREE.Color(0xca8a04)
    ];
    carSpots.forEach((sp, i) => {
      dummy.position.set(sp.x, 0.45, sp.z);
      dummy.rotation.set(0, sp.ry, 0);
      dummy.scale.set(1, 1, 1);
      dummy.updateMatrix();
      carBodyInst.setMatrixAt(i, dummy.matrix);
      carBodyInst.setColorAt(i, carColors[i % carColors.length]);

      dummy.position.set(sp.x - Math.cos(sp.ry) * 0.25, 1.3, sp.z + Math.sin(sp.ry) * 0.25);
      dummy.updateMatrix();
      carCabinInst.setMatrixAt(i, dummy.matrix);

      dummy.position.set(sp.x + Math.cos(sp.ry) * 2.22, 0.48, sp.z - Math.sin(sp.ry) * 2.22);
      dummy.updateMatrix();
      carHeadInst.setMatrixAt(i, dummy.matrix);

      dummy.position.set(sp.x - Math.cos(sp.ry) * 2.22, 0.48, sp.z + Math.sin(sp.ry) * 2.22);
      dummy.updateMatrix();
      carTailInst.setMatrixAt(i, dummy.matrix);
    });
    carBodyInst.instanceMatrix.needsUpdate = true;
    if (carBodyInst.instanceColor) carBodyInst.instanceColor.needsUpdate = true;
    carCabinInst.instanceMatrix.needsUpdate = true;
    carHeadInst.instanceMatrix.needsUpdate = true;
    carTailInst.instanceMatrix.needsUpdate = true;
    scene.add(carBodyInst, carCabinInst, carHeadInst, carTailInst);
  }

  // Autobuses de equipos / tour cerca del acceso principal (Castellana)
  [
    { x: -120, z: -62, color: 0xf8fafc, stripe: 0xfbbf24 },
    { x: -120, z: -84, color: 0x1e3a8a, stripe: 0x38bdf8 },
    { x:  142, z:  42, color: 0xe2e8f0, stripe: 0x1d4ed8 }
  ].forEach(bs => {
    const bus = new THREE.Group();
    const body = new THREE.Mesh(
      new THREE.BoxGeometry(3.2, 3.6, 12.2),
      new THREE.MeshStandardMaterial({ color: bs.color, metalness: 0.45, roughness: 0.38 })
    );
    body.position.y = 1.85;
    const stripe = new THREE.Mesh(
      new THREE.BoxGeometry(3.28, 0.5, 11.8),
      new THREE.MeshBasicMaterial({ color: bs.stripe })
    );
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

  // Locales comerciales, tiendas y kioscos en la explanada perimetral
  const shops = [
    { name: "TIENDA OFICIAL", x: -108, z: -56, w: 18, d: 8, ry: Math.PI / 2, bg: "#0f2c66", acc: "#fbbf24", umbrellas: false },
    { name: "TAQUILLAS",      x: -108, z:  54, w: 16, d: 7, ry: Math.PI / 2, bg: "#1e293b", acc: "#38bdf8", umbrellas: false },
    { name: "FOOD MARKET",    x:   56, z: -96, w: 20, d: 8, ry: 0,           bg: "#7c2d12", acc: "#f59e0b", umbrellas: true },
    { name: "CAFÉ BERNABÉU",  x:  -52, z: -96, w: 16, d: 8, ry: 0,           bg: "#14532d", acc: "#fde047", umbrellas: true },
    { name: "MERCHANDISING",  x:  114, z: -52, w: 16, d: 7, ry: -Math.PI / 2, bg: "#4c1d95", acc: "#e879f9", umbrellas: false }
  ];
  const shopWallMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.65, metalness: 0.35 });
  const glassGlowMat = new THREE.MeshBasicMaterial({
    color: CONFIG.lighting === C.LIGHTING_DAY ? 0xcbe3f7 : 0xfde68a,
    transparent: true, opacity: CONFIG.lighting === C.LIGHTING_DAY ? 0.65 : 0.78
  });
  const awningMat = new THREE.MeshStandardMaterial({ color: 0x0f172a, roughness: 0.7 });
  const umbrellaMat = new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.8 });

  shops.forEach(sh => {
    const sg = new THREE.Group();
    const body = new THREE.Mesh(new THREE.BoxGeometry(sh.w, 5.2, sh.d), shopWallMat);
    body.position.y = 2.6;
    body.castShadow = true; body.receiveShadow = true;
    sg.add(body);

    const win = new THREE.Mesh(new THREE.PlaneGeometry(sh.w - 2.2, 2.8), glassGlowMat);
    win.position.set(0, 2.0, sh.d / 2 + 0.06);
    sg.add(win);

    const awning = new THREE.Mesh(new THREE.BoxGeometry(sh.w + 0.6, 0.35, 2.8), awningMat);
    awning.position.set(0, 3.65, sh.d / 2 + 1.1);
    awning.rotation.x = 0.22;
    sg.add(awning);

    const signMat = new THREE.MeshBasicMaterial({ map: makeShopSignTexture(sh.name, sh.bg, sh.acc) });
    const sign = new THREE.Mesh(new THREE.PlaneGeometry(sh.w - 1.2, 1.55), signMat);
    sign.position.set(0, 4.75, sh.d / 2 + 0.08);
    sg.add(sign);

    if (sh.umbrellas) {
      [-5.5, 0, 5.5].forEach(ux => {
        const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.1, 0.1, 2.8, 6), poleMat);
        pole.position.set(ux, 1.4, sh.d / 2 + 5.2);
        const top = new THREE.Mesh(new THREE.ConeGeometry(2.1, 0.85, 8), umbrellaMat);
        top.position.set(ux, 2.85, sh.d / 2 + 5.2);
        sg.add(pole, top);
      });
    }

    sg.position.set(sh.x, -0.25, sh.z);
    sg.rotation.y = sh.ry;
    scene.add(sg);
  });

  // Público y peatones animados en la plaza exterior (THREE.InstancedMesh)
  const pedData = [];
  const targetPeds = isCutaway ? 150 : 220;
  for (let i = 0; i < targetPeds; i++) {
    let px = 0, pz = 0, isWalker = false, axis = 0, span = 0, speed = 0;
    if (i < 95) {
      // Caminando por el Paseo de la Castellana y aceras perimetrales
      isWalker = true;
      axis = i % 2;
      if (axis === 0) {
        px = -128 + (rand() - 0.5) * 8;
        pz = -125 + rand() * 250;
        span = 36 + rand() * 28;
      } else {
        px = -95 + rand() * 190;
        pz = -92 + (rand() - 0.5) * 10;
        span = 26 + rand() * 24;
      }
      speed = (rand() > 0.5 ? 1 : -1) * (2.2 + rand() * 2.4);
    } else if (i < 165) {
      // Agrupados frente a las tiendas, kioscos y terrazas
      const sh = shops[i % shops.length];
      const ang = rand() * Math.PI * 2;
      const rad = 5.5 + rand() * 8.5;
      px = sh.x + Math.cos(ang) * rad;
      pz = sh.z + Math.sin(ang) * rad;
      isWalker = false;
    } else {
      // Flujo alrededor de las puertas del estadio (respetando el hueco frontal)
      const u = rand();
      const ang = isCutaway ? (Math.PI + u * Math.PI) : (u * Math.PI * 2);
      const rx = 101 + rand() * 12;
      const rz = 78 + rand() * 11;
      px = rx * Math.cos(ang);
      pz = rz * Math.sin(ang);
      isWalker = false;
    }
    if (isCutaway && pz > 34 && Math.abs(px) < 92) continue;
    pedData.push({
      bx: px, bz: pz, isWalker: isWalker, axis: axis,
      span: span, speed: speed, phase: rand() * Math.PI * 2,
      scale: 0.88 + rand() * 0.24
    });
  }

  const pedCount = pedData.length;
  let pedBodyInst = null;
  let pedHeadInst = null;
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
      new THREE.Color(0xf8fafc), new THREE.Color(0x1d4ed8), new THREE.Color(0x0f172a),
      new THREE.Color(0xe11d48), new THREE.Color(0xfbbf24), new THREE.Color(0x64748b),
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

    // Mostrar jugadores solo cuando el césped está en superficie
    if (matchGroup) {
      matchGroup.visible = p < 8.0;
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
  // Mejora 4: Cinemática de Partido (Fútbol: 22 jugadores + balón animado)
  // -----------------------------------------------------------------------
  let matchGroup = null;
  let ballMesh = null;
  const playersAnim = [];
  if (CONFIG.scenario === C.SCENARIO_FOOTBALL && !CONFIG.showConcertStage) {
    matchGroup = new THREE.Group();
    const homeKit = new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.55 });
    const awayKit = new THREE.MeshStandardMaterial({ color: 0x1d4ed8, roughness: 0.55 });
    const skinMat = new THREE.MeshStandardMaterial({ color: 0xe5b899, roughness: 0.7 });
    const shadowDiscMat = new THREE.MeshBasicMaterial({ color: 0x052e16, transparent: true, opacity: 0.38 });

    const homeForm = [
      [-46, 0], [-30, -18], [-32, -6], [-32, 6], [-30, 18],
      [-12, -14], [-14, 0], [-12, 14], [12, -16], [16, 0], [12, 16]
    ];
    const awayForm = [
      [46, 0], [30, -18], [32, -6], [32, 6], [30, 18],
      [14, -18], [10, -5], [10, 5], [14, 18], [-6, -8], [-6, 8]
    ];

    function spawnPlayer(px, pz, kitMat, phase) {
      const pg = new THREE.Group();
      const body = new THREE.Mesh(new THREE.CylinderGeometry(0.42, 0.36, 1.35, 8), kitMat);
      body.position.y = 0.85;
      const head = new THREE.Mesh(new THREE.SphereGeometry(0.28, 8, 8), skinMat);
      head.position.y = 1.78;
      const sh = new THREE.Mesh(new THREE.CircleGeometry(0.62, 10), shadowDiscMat);
      sh.rotation.x = -Math.PI / 2; sh.position.y = 0.05;
      pg.add(body, head, sh);
      pg.position.set(px, 0, pz);
      matchGroup.add(pg);
      playersAnim.push({ group: pg, bx: px, bz: pz, phase: phase });
    }
    homeForm.forEach((p, idx) => spawnPlayer(p[0], p[1], homeKit, idx * 0.7));
    awayForm.forEach((p, idx) => spawnPlayer(p[0], p[1], awayKit, idx * 0.8 + 1.5));

    ballMesh = new THREE.Mesh(
      new THREE.SphereGeometry(0.32, 12, 12),
      new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.35 })
    );
    ballMesh.position.set(0, 0.34, 0);
    matchGroup.add(ballMesh);

    scene.add(matchGroup);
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

  let crowdMesh = null;
  if (CONFIG.scenario !== C.SCENARIO_ENGINEERING) {
    const crowdCount = isCutaway ? 280 : 520;
    crowdMesh = new THREE.InstancedMesh(
      new THREE.BoxGeometry(0.95, 1.55, 0.95),
      new THREE.MeshBasicMaterial({ color: 0xffffff }),
      crowdCount
    );
    const cPalette = [
      new THREE.Color(0xf8fafc), new THREE.Color(0xdbeafe),
      new THREE.Color(0x1d4ed8), new THREE.Color(0x0f2447), new THREE.Color(0xfbbf24)
    ];
    for (let i = 0; i < crowdCount; i++) {
      const tier = i % 3;
      const u = rand();
      const ang = isCutaway ? (Math.PI + u * Math.PI) : (u * Math.PI * 2);
      const f = 0.15 + rand() * 0.78;
      const rx = [56 + 11 * f, 66.5 + 12.5 * f, 78.5 + 11.5 * f][tier];
      const rz = [38 + 10 * f, 47.5 + 10.5 * f, 57.5 + 10 * f][tier];
      const y = [1.2 + 10.5 * f, 13.5 + 12 * f, 27.5 + 11.5 * f][tier];
      dummy.position.set(rx * Math.cos(ang), y, rz * Math.sin(ang));
      dummy.rotation.set(0, -ang, 0);
      dummy.scale.set(1, 0.85 + rand() * 0.35, 1);
      dummy.updateMatrix();
      crowdMesh.setMatrixAt(i, dummy.matrix);
      crowdMesh.setColorAt(i, cPalette[Math.floor(rand() * cPalette.length)]);
    }
    crowdMesh.instanceMatrix.needsUpdate = true;
    if (crowdMesh.instanceColor) crowdMesh.instanceColor.needsUpdate = true;
    scene.add(crowdMesh);
  }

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
      boardCtx.fillStyle = "#f8fafc";
      boardCtx.font = "bold 40px sans-serif";
      boardCtx.fillText("REAL MADRID  2 - 0  RIVAL   •   78:" + secStr, 512, 66);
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
    { text: "Videomarcador 360°", pos: new THREE.Vector3(0, 36.8, -30), cls: "gold" }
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

  btnResetCam.addEventListener("click", function () {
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

    // Oleada de público exterior y peatones caminando (InstancedMesh)
    if (pedBodyInst && pedHeadInst) {
      for (let i = 0; i < pedCount; i++) {
        const pd = pedData[i];
        let x = pd.bx, z = pd.bz, bob = 0;
        if (pd.isWalker) {
          const offset = Math.sin(t * 0.22 + pd.phase) * pd.span;
          if (pd.axis === 0) z += offset;
          else x += offset;
          bob = Math.abs(Math.sin(t * 5.2 + pd.phase)) * 0.14;
        } else {
          bob = Math.sin(t * 2.2 + pd.phase) * 0.05;
        }
        dummy.position.set(x, 0.65 * pd.scale + bob, z);
        dummy.rotation.set(0, 0, 0);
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

    // Deriva sutil de partículas atmosféricas
    atmPoints.rotation.y = t * 0.015;
    atmPoints.position.y = Math.sin(t * 0.4) * 1.2;

    // Cinemática de partido (jugadores + balón)
    if (matchGroup && matchGroup.visible) {
      playersAnim.forEach(p => {
        p.group.position.x = p.bx + Math.sin(t * 0.7 + p.phase) * 2.2;
        p.group.position.z = p.bz + Math.cos(t * 0.6 + p.phase) * 1.6;
      });
      if (ballMesh) {
        ballMesh.position.x = Math.sin(t * 1.1) * 22;
        ballMesh.position.z = Math.sin(t * 2.2) * 11;
        ballMesh.position.y = 0.34 + Math.abs(Math.sin(t * 3.8)) * 0.75;
      }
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

    adRibbonTex.offset.x = (t * 0.06) % 1;

    if (t - lastBoardUpdate > 0.12) {
      updateScoreboardCanvas(t);
      boardTex.offset.x = (t * 0.04) % 1;
      lastBoardUpdate = t;
    }

    const hueShift = (CONFIG.scenario === C.SCENARIO_CONCERT)
      ? (0.82 + Math.sin(t * 0.8) * 0.14)
      : (CONFIG.scenario === C.SCENARIO_ENGINEERING ? 0.77 : 0.58 + Math.sin(t * 0.45) * 0.04);
    const sat = CONFIG.lighting === C.LIGHTING_DAY ? 0.45 : 0.9;
    const lightVal = CONFIG.lighting === C.LIGHTING_DAY ? 0.72 : 0.62;
    ledStripMaterials.forEach((m, idx) => {
      m.color.setHSL((hueShift + idx * 0.03) % 1.0, sat, lightVal);
    });

    cornerFlags.forEach(cf => { cf.pennant.rotation.y = Math.sin(t * 4.5 + cf.phase) * 0.25; });
    if (crowdMesh) crowdMesh.position.y = Math.sin(t * 2.1) * 0.14;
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
