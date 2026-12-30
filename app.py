"""Aplicación web Command Center 2026 en Streamlit para el Estadio Santiago Bernabéu 3D."""

from __future__ import annotations

import csv
import html
import importlib
import io
import json
from typing import Any

import streamlit as st
import streamlit.components.v1 as components

import stadium_3d as _stadium_3d

# En recargas en caliente de Streamlit Cloud, sys.modules puede retener una
# versión anterior de stadium_3d sin las constantes nuevas (p. ej. CAMERA_CITY).
_REQUIRED_STADIUM_EXPORTS = (
    "ANALYTICS_OVERLAYS",
    "CAMERA_AERIAL",
    "CAMERA_CITY",
    "CAMERA_HYPOGEUM",
    "CAMERA_PITCH",
    "CAMERA_TOP",
    "LIGHTING_DAY",
    "LIGHTING_NIGHT",
    "LIGHTING_SUNSET",
    "OVERLAY_HEATMAP",
    "OVERLAY_NONE",
    "OVERLAY_PASSING",
    "OVERLAY_UV",
    "SCENARIO_CONCERT",
    "SCENARIO_ENGINEERING",
    "SCENARIO_FOOTBALL",
    "build_stadium_html",
    "compute_tray_states",
)
if any(not hasattr(_stadium_3d, _name) for _name in _REQUIRED_STADIUM_EXPORTS):
    importlib.invalidate_caches()
    _stadium_3d = importlib.reload(_stadium_3d)

from stadium_3d import (
    ANALYTICS_OVERLAYS,
    CAMERA_AERIAL,
    CAMERA_CITY,
    CAMERA_HYPOGEUM,
    CAMERA_PITCH,
    CAMERA_TOP,
    LIGHTING_DAY,
    LIGHTING_NIGHT,
    LIGHTING_SUNSET,
    OVERLAY_HEATMAP,
    OVERLAY_NONE,
    OVERLAY_PASSING,
    OVERLAY_UV,
    SCENARIO_CONCERT,
    SCENARIO_ENGINEERING,
    SCENARIO_FOOTBALL,
    build_stadium_html,
    compute_tray_states,
)

# ---------------------------------------------------------------------------
# Configuración global de la página
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="Estadio Santiago Bernabéu 3D · Digital Twin",
    page_icon="🏟️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# Catálogos de opciones y presets por escenario
# ---------------------------------------------------------------------------
SCENARIO_OPTIONS = [
    SCENARIO_FOOTBALL,
    SCENARIO_CONCERT,
    SCENARIO_ENGINEERING,
]

LIGHTING_OPTIONS = [
    LIGHTING_DAY,
    LIGHTING_SUNSET,
    LIGHTING_NIGHT,
]

CAMERA_OPTIONS = [
    CAMERA_AERIAL,
    CAMERA_PITCH,
    CAMERA_HYPOGEUM,
    CAMERA_TOP,
    CAMERA_CITY,
]

SCENARIO_PRESETS: dict[str, dict[str, Any]] = {
    SCENARIO_FOOTBALL: {
        "hypogeum_progress": 0,
        "roof_open": 100,
        "facade_opacity": 100,
        "lighting": LIGHTING_NIGHT,
        "camera_preset": CAMERA_AERIAL,
        "analytics_overlay": OVERLAY_NONE,
        "show_annotations": False,
    },
    SCENARIO_CONCERT: {
        "hypogeum_progress": 100,
        "roof_open": 20,
        "facade_opacity": 100,
        "camera_preset": CAMERA_AERIAL,
        "analytics_overlay": OVERLAY_NONE,
        "show_annotations": False,
    },
    SCENARIO_ENGINEERING: {
        "hypogeum_progress": 65,
        "roof_open": 70,
        "facade_opacity": 30,
        "camera_preset": CAMERA_HYPOGEUM,
        "analytics_overlay": OVERLAY_UV,
        "show_annotations": True,
    },
}

SCENARIO_META: dict[str, dict[str, str]] = {
    SCENARIO_FOOTBALL: {
        "badge": "DÍA DE PARTIDO",
        "desc": "Césped reglamentario FIFA desplegado a cota 0,0 m con techo retráctil abierto.",
        "accent": "#22c55e",
    },
    SCENARIO_CONCERT: {
        "badge": "MODO EVENTO",
        "desc": "Las 6 bandejas descansan en el hipogeo iluminadas por LED UV; losa de conciertos activa.",
        "accent": "#d946ef",
    },
    SCENARIO_ENGINEERING: {
        "badge": "CORTE TRANSVERSAL",
        "desc": "Fachada translúcida para inspeccionar el mecanismo hidráulico y los 6 niveles subterráneos.",
        "accent": "#f59e0b",
    },
}

STATUS_STYLE: dict[str, dict[str, str]] = {
    "EN SUPERFICIE": {
        "bg": "rgba(34, 197, 94, 0.14)",
        "border": "rgba(34, 197, 94, 0.48)",
        "text": "#4ade80",
        "bar": "linear-gradient(90deg, #16a34a, #4ade80)",
        "dot": "#22c55e",
    },
    "EN TRÁNSITO": {
        "bg": "rgba(245, 158, 11, 0.16)",
        "border": "rgba(245, 158, 11, 0.52)",
        "text": "#fbbf24",
        "bar": "linear-gradient(90deg, #d97706, #fbbf24)",
        "dot": "#f59e0b",
    },
    "EN HIPOGEO": {
        "bg": "rgba(192, 132, 252, 0.16)",
        "border": "rgba(217, 70, 239, 0.52)",
        "text": "#e879f9",
        "bar": "linear-gradient(90deg, #9333ea, #e879f9)",
        "dot": "#d946ef",
    },
}

DEFAULT_VIEWER_HEIGHT = 620
NOMINAL_CYCLE_MINUTES = 12.0


# ---------------------------------------------------------------------------
# Gestión de estado inicial y callbacks de presets
# ---------------------------------------------------------------------------
def _init_session_state() -> None:
    """Inicializa los valores por defecto en st.session_state una sola vez."""
    defaults: dict[str, Any] = {
        "scenario": SCENARIO_FOOTBALL,
        "hypogeum_progress": 0,
        "roof_open": 100,
        "facade_opacity": 100,
        "lighting": LIGHTING_NIGHT,
        "camera_preset": CAMERA_AERIAL,
        "analytics_overlay": OVERLAY_NONE,
        "show_annotations": False,
        "viewer_height": DEFAULT_VIEWER_HEIGHT,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def _on_scenario_change() -> None:
    """Aplica el preset recomendado al cambiar de modo de escenario."""
    selected = st.session_state.get("scenario", SCENARIO_FOOTBALL)
    preset = SCENARIO_PRESETS.get(selected, {})
    for key, value in preset.items():
        st.session_state[key] = value


def _set_camera_preset(preset: str) -> None:
    """Actualiza el preset de cámara activo desde los botones rápidos."""
    st.session_state["camera_preset"] = preset


# ---------------------------------------------------------------------------
# Motor analítico puro Python: energía, ciclo y cargas por nivel
# ---------------------------------------------------------------------------
def _estimate_power_components(
    trays: list[dict[str, Any]],
    roof_open: float,
    lighting: str,
    scenario: str,
) -> dict[str, float]:
    """Calcula el desglose instantáneo estimado de potencia eléctrica (kW)."""
    transit_count = sum(1 for t in trays if t.get("status") == "EN TRÁNSITO")
    hypogeum_count = sum(1 for t in trays if t.get("status") == "EN HIPOGEO")
    uv_count = sum(1 for t in trays if t.get("uv_active"))

    # Elevadores hidráulicos: pico de carga durante el descenso/ascenso
    hydraulics_kw = 18.0 + transit_count * 145.0
    # Iluminación LED UV de crecimiento agronómico por bandeja activa
    uv_kw = uv_count * 42.0
    # Climatización/ventilación subterránea + renovación de aire
    hvac_kw = 38.0 + hypogeum_count * 26.0 + transit_count * 14.0 + (100.0 - roof_open) * 0.45
    # Iluminación principal del estadio, videomarcador 360° y sistemas de evento
    lighting_factor = {
        LIGHTING_DAY: 0.32,
        LIGHTING_SUNSET: 0.72,
        LIGHTING_NIGHT: 1.0,
    }.get(lighting, 0.85)
    base_stadium_kw = 285.0 * lighting_factor + 36.0
    if scenario == SCENARIO_CONCERT:
        base_stadium_kw += 195.0  # Torres PA, pantalla LED gigante, FOH y haces
    elif scenario == SCENARIO_ENGINEERING:
        base_stadium_kw *= 0.82

    total_kw = hydraulics_kw + uv_kw + hvac_kw + base_stadium_kw
    return {
        "hydraulics_kw": round(hydraulics_kw, 1),
        "uv_kw": round(uv_kw, 1),
        "hvac_kw": round(hvac_kw, 1),
        "stadium_led_kw": round(base_stadium_kw, 1),
        "total_kw": round(total_kw, 1),
    }


def compute_engineering_metrics(
    trays: list[dict[str, Any]],
    hypogeum_progress: float,
    roof_open: float,
    facade_opacity: float,
    lighting: str,
    scenario: str,
) -> dict[str, Any]:
    """Calcula telemetría energética, tiempo restante de ciclo y cargas N1–N6."""
    progress = max(0.0, min(100.0, float(hypogeum_progress)))
    power = _estimate_power_components(trays, roof_open, lighting, scenario)

    # Tiempo estimado restante para completar el ciclo de ocultamiento (0% → 100%)
    remaining_cycle_min = round(((100.0 - progress) / 100.0) * NOMINAL_CYCLE_MINUTES, 1)

    # Eficiencia energética relativa (penaliza picos simultáneos de hidráulica/UV)
    peak_ref_kw = 1280.0
    raw_eff = 96.5 - (power["total_kw"] / peak_ref_kw) * 18.0
    if lighting == LIGHTING_DAY:
        raw_eff += 2.2
    efficiency_pct = round(max(62.0, min(98.5, raw_eff)), 1)

    # Carga estimada por nivel N1 (más profundo) a N6 (superior)
    # En compute_tray_states, Bandeja 1 desciende a N1 (-27.5m) y Bandeja 6 a N6 (-6.5m)
    level_loads: list[dict[str, Any]] = []
    for idx, tray in enumerate(trays):
        status = str(tray.get("status", "EN SUPERFICIE"))
        t_prog = float(tray.get("progress", 0.0))
        uv_on = bool(tray.get("uv_active", False))
        load_kw = 3.0
        if status == "EN TRÁNSITO":
            load_kw += 145.0
        if uv_on:
            load_kw += 42.0
        if status == "EN HIPOGEO":
            load_kw += 26.0
        level_loads.append(
            {
                "level": f"N{idx + 1}",
                "tray_name": str(tray.get("name", f"Bandeja {idx + 1}")),
                "depth_m": float(tray.get("depth_m", 0.0)),
                "status": status,
                "progress": t_prog,
                "uv_active": uv_on,
                "load_kw": round(load_kw, 1),
            }
        )

    # Curva simulada de potencia total (kW) a lo largo de 0%..100%
    curve_points: list[tuple[int, float]] = []
    for pct in range(0, 101, 5):
        sim_trays = compute_tray_states(float(pct))
        sim_power = _estimate_power_components(sim_trays, roof_open, lighting, scenario)
        curve_points.append((pct, sim_power["total_kw"]))

    return {
        **power,
        "remaining_cycle_min": remaining_cycle_min,
        "efficiency_pct": efficiency_pct,
        "facade_cutaway": facade_opacity < 95.0,
        "level_loads": level_loads,
        "curve_points": curve_points,
    }


def _build_export_payload(
    scenario: str,
    hypogeum_progress: int,
    roof_open: int,
    facade_opacity: int,
    lighting: str,
    camera_preset: str,
    analytics_overlay: str,
    show_annotations: bool,
    trays: list[dict[str, Any]],
    metrics: dict[str, Any],
) -> tuple[str, str]:
    """Genera cadenas CSV y JSON listas para descarga instantánea."""
    data = {
        "estadio": "Estadio Santiago Bernabéu",
        "escenario": scenario,
        "parametros": {
            "hipogeo_pct": hypogeum_progress,
            "techo_abierto_pct": roof_open,
            "fachada_opacidad_pct": facade_opacity,
            "iluminacion": lighting,
            "camara": camera_preset,
            "capa_analitica_3d": analytics_overlay,
            "cotas_3d_activas": show_annotations,
        },
        "energia_y_ciclo": {
            "potencia_total_kw": metrics["total_kw"],
            "elevadores_hidraulicos_kw": metrics["hydraulics_kw"],
            "iluminacion_uv_kw": metrics["uv_kw"],
            "hvac_climatizacion_kw": metrics["hvac_kw"],
            "estadio_leds_evento_kw": metrics["stadium_led_kw"],
            "tiempo_ciclo_restante_min": metrics["remaining_cycle_min"],
            "eficiencia_energetica_pct": metrics["efficiency_pct"],
        },
        "bandejas": trays,
    }
    json_str = json.dumps(data, ensure_ascii=False, indent=2)

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "bandeja_id",
            "bandeja",
            "estado",
            "progreso_pct",
            "profundidad_m",
            "uv_activa",
            "carga_estimada_kw",
            "escenario",
            "potencia_total_estadio_kw",
            "iluminacion",
        ]
    )
    level_by_name = {item["tray_name"]: item["load_kw"] for item in metrics["level_loads"]}
    for tray in trays:
        name = str(tray.get("name", ""))
        writer.writerow(
            [
                tray.get("id"),
                name,
                tray.get("status"),
                f"{float(tray.get('progress', 0.0)):.1f}",
                f"{float(tray.get('depth_m', 0.0)):.2f}",
                "SI" if tray.get("uv_active") else "NO",
                f"{level_by_name.get(name, 0.0):.1f}",
                scenario,
                f"{metrics['total_kw']:.1f}",
                lighting,
            ]
        )
    return buf.getvalue(), json_str


# ---------------------------------------------------------------------------
# Estilos CSS arquitectónicos (Command Center 2026: azul noche, plata, oro)
# ---------------------------------------------------------------------------
def _inject_custom_css() -> None:
    """Inyecta estilos refinados compatibles con Streamlit moderno."""
    st.markdown(
        """
<style>
:root {
  --bg-obsidian: #060911;
  --bg-surface: #0b1120;
  --bg-card: rgba(15, 23, 42, 0.78);
  --border-subtle: rgba(148, 163, 184, 0.18);
  --border-gold: rgba(212, 175, 55, 0.36);
  --text-primary: #f1f5f9;
  --text-secondary: #94a3b8;
  --gold: #d4af37;
  --gold-soft: #f5d061;
  --silver: #cbd5e1;
}

.stApp {
  background: radial-gradient(circle at 75% -10%, rgba(30, 58, 138, 0.30), transparent 46%),
              radial-gradient(circle at 12% 0%, rgba(212, 175, 55, 0.09), transparent 36%),
              linear-gradient(180deg, #070b14 0%, #05080f 100%);
  color: var(--text-primary);
}

div[data-testid="stMainBlockContainer"],
.block-container {
  padding-top: 4.25rem !important;
  padding-bottom: 1.25rem !important;
  padding-left: 1.5rem !important;
  padding-right: 1.5rem !important;
  max-width: 100% !important;
}

header[data-testid="stHeader"] {
  background: rgba(6, 9, 17, 0.88);
  backdrop-filter: blur(10px);
  border-bottom: 1px solid rgba(148, 163, 184, 0.14);
}

section[data-testid="stSidebar"] {
  background: linear-gradient(180deg, #0a101d 0%, #070b14 100%);
  border-right: 1px solid var(--border-subtle);
}

section[data-testid="stSidebar"] .block-container {
  padding-top: 1.05rem !important;
  padding-left: 1.02rem !important;
  padding-right: 1.02rem !important;
}

.sb-brand {
  padding: 0.68rem 0.85rem;
  border-radius: 12px;
  border: 1px solid var(--border-gold);
  background: linear-gradient(135deg, rgba(15, 23, 42, 0.94), rgba(23, 37, 84, 0.48));
  margin-bottom: 0.78rem;
}

.sb-brand-eyebrow {
  font-size: 0.64rem;
  letter-spacing: 0.14em;
  text-transform: uppercase;
  color: var(--gold-soft);
  font-weight: 700;
  margin-bottom: 0.16rem;
}

.sb-brand-title {
  font-size: 1.01rem;
  font-weight: 700;
  color: var(--text-primary);
  line-height: 1.25;
}

.sb-brand-sub {
  font-size: 0.73rem;
  color: var(--text-secondary);
  margin-top: 0.16rem;
}

.sb-section-label {
  font-size: 0.67rem;
  letter-spacing: 0.11em;
  text-transform: uppercase;
  color: var(--silver);
  font-weight: 700;
  margin: 0.7rem 0 0.28rem 0;
  padding-bottom: 0.22rem;
  border-bottom: 1px solid var(--border-subtle);
}

.sb-hint {
  margin-top: 0.68rem;
  padding: 0.58rem 0.72rem;
  border-radius: 10px;
  border: 1px solid var(--border-subtle);
  background: rgba(15, 23, 42, 0.55);
  font-size: 0.71rem;
  color: var(--text-secondary);
  line-height: 1.46;
}

.sb-hint strong {
  color: var(--silver);
}

@keyframes livePulse {
  0%, 100% { opacity: 1; box-shadow: 0 0 0 0 rgba(34, 197, 94, 0.65); }
  50% { opacity: 0.65; box-shadow: 0 0 0 5px rgba(34, 197, 94, 0.0); }
}

.live-dot {
  display: inline-block;
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #22c55e;
  margin-right: 5px;
  vertical-align: middle;
  animation: livePulse 2s ease-in-out infinite;
}

.bernabeu-header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.85rem;
  padding: 0.74rem 1.05rem;
  border-radius: 14px;
  border: 1px solid var(--border-subtle);
  border-left: 3px solid var(--gold);
  background: linear-gradient(120deg, rgba(15, 23, 42, 0.94) 0%, rgba(12, 20, 38, 0.86) 60%, rgba(30, 58, 138, 0.32) 100%);
  margin-bottom: 0.68rem;
  box-shadow: 0 10px 28px rgba(0, 0, 0, 0.34);
}

.header-left {
  display: flex;
  flex-direction: column;
  gap: 0.22rem;
  min-width: 260px;
}

.header-title-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 0.48rem;
}

.header-title {
  font-size: 1.24rem;
  font-weight: 800;
  letter-spacing: -0.015em;
  color: var(--text-primary);
  margin: 0;
  line-height: 1.15;
}

.scenario-chip {
  font-size: 0.64rem;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  padding: 0.18rem 0.52rem;
  border-radius: 999px;
  border: 1px solid rgba(212, 175, 55, 0.42);
  background: rgba(15, 23, 42, 0.78);
  color: var(--gold-soft);
}

.live-chip {
  font-size: 0.62rem;
  font-weight: 800;
  letter-spacing: 0.09em;
  text-transform: uppercase;
  padding: 0.18rem 0.52rem;
  border-radius: 999px;
  border: 1px solid rgba(34, 197, 94, 0.45);
  background: rgba(20, 83, 45, 0.32);
  color: #4ade80;
}

.header-sub {
  font-size: 0.79rem;
  color: var(--text-secondary);
  margin: 0;
}

.kpi-strip {
  display: flex;
  flex-wrap: wrap;
  align-items: stretch;
  gap: 0.5rem;
}

.kpi-box {
  min-width: 98px;
  padding: 0.38rem 0.68rem;
  border-radius: 10px;
  border: 1px solid var(--border-subtle);
  background: rgba(6, 9, 17, 0.66);
  display: flex;
  flex-direction: column;
  justify-content: center;
}

.kpi-label {
  font-size: 0.61rem;
  text-transform: uppercase;
  letter-spacing: 0.09em;
  color: var(--text-secondary);
  font-weight: 600;
}

.kpi-value {
  font-size: 1.03rem;
  font-weight: 800;
  color: var(--text-primary);
  line-height: 1.2;
  margin-top: 0.08rem;
  font-variant-numeric: tabular-nums;
}

.kpi-value.gold { color: var(--gold-soft); }
.kpi-value.cyan { color: #38bdf8; }

.kpi-trays {
  display: flex;
  align-items: center;
  gap: 0.48rem;
  margin-top: 0.14rem;
  font-size: 0.82rem;
  font-weight: 700;
}

.dot {
  display: inline-block;
  width: 7px;
  height: 7px;
  border-radius: 50%;
  margin-right: 3px;
  vertical-align: middle;
}

/* Marco del visor 3D */
div[data-testid="stCustomComponentV1"] {
  border-radius: 14px;
  overflow: hidden;
  border: 1px solid rgba(148, 163, 184, 0.24);
  box-shadow: 0 18px 42px rgba(0, 0, 0, 0.45);
  background: #05080f;
}

/* Estilo refinado para pestañas */
.stTabs [data-baseweb="tab-list"] {
  gap: 0.45rem;
  margin-top: 0.55rem;
  border-bottom: 1px solid var(--border-subtle);
  padding-bottom: 0.2rem;
}

.stTabs [data-baseweb="tab"] {
  background: rgba(15, 23, 42, 0.62);
  border: 1px solid var(--border-subtle);
  border-radius: 9px 9px 0 0;
  padding: 0.46rem 0.92rem;
  font-size: 0.82rem;
  font-weight: 600;
  color: var(--text-secondary);
}

.stTabs [aria-selected="true"] {
  background: linear-gradient(180deg, rgba(30, 58, 138, 0.45), rgba(15, 23, 42, 0.95)) !important;
  border-color: rgba(212, 175, 55, 0.48) !important;
  color: var(--gold-soft) !important;
}

/* Panel de telemetría de las 6 bandejas */
.telemetry-wrap {
  margin-top: 0.35rem;
  padding: 0.82rem 0.96rem 0.92rem 0.96rem;
  border-radius: 14px;
  border: 1px solid var(--border-subtle);
  background: linear-gradient(180deg, rgba(11, 17, 32, 0.92) 0%, rgba(7, 11, 20, 0.95) 100%);
}

.telemetry-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.6rem;
  margin-bottom: 0.68rem;
}

.telemetry-title {
  font-size: 0.86rem;
  font-weight: 700;
  color: var(--text-primary);
  letter-spacing: 0.02em;
}

.telemetry-sub {
  font-size: 0.73rem;
  color: var(--text-secondary);
  margin-left: 0.45rem;
  font-weight: 400;
}

.telemetry-legend {
  display: flex;
  flex-wrap: wrap;
  gap: 0.48rem;
  font-size: 0.71rem;
  font-weight: 600;
}

.legend-pill {
  padding: 0.16rem 0.52rem;
  border-radius: 999px;
  border: 1px solid var(--border-subtle);
  background: rgba(15, 23, 42, 0.72);
  color: var(--silver);
}

.tray-grid {
  display: grid;
  grid-template-columns: repeat(6, minmax(0, 1fr));
  gap: 0.62rem;
}

@media (max-width: 1320px) {
  .tray-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); }
}

@media (max-width: 760px) {
  .tray-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}

@media (max-width: 480px) {
  .tray-grid { grid-template-columns: 1fr; }
}

.tray-card {
  padding: 0.66rem 0.74rem;
  border-radius: 11px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-card);
  display: flex;
  flex-direction: column;
  gap: 0.44rem;
  transition: border-color 0.2s ease, transform 0.2s ease;
}

.tray-card:hover {
  border-color: rgba(212, 175, 55, 0.45);
  transform: translateY(-1px);
}

.section-svg-wrap {
  margin-bottom: 0.74rem;
  padding: 0.54rem 0.68rem 0.44rem 0.68rem;
  border-radius: 11px;
  border: 1px solid rgba(148, 163, 184, 0.16);
  background: linear-gradient(180deg, rgba(6, 10, 19, 0.92) 0%, rgba(11, 17, 32, 0.86) 100%);
}

.section-svg-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.45rem;
  margin-bottom: 0.34rem;
  font-size: 0.72rem;
  color: var(--text-secondary);
}

.section-svg-title {
  font-weight: 700;
  color: var(--silver);
  letter-spacing: 0.04em;
  text-transform: uppercase;
  font-size: 0.67rem;
}

.section-svg-wrap svg {
  display: block;
  width: 100%;
  height: auto;
  max-height: 225px;
}

.tray-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.35rem;
}

.tray-name {
  font-size: 0.84rem;
  font-weight: 700;
  color: var(--text-primary);
}

.tray-uv {
  font-size: 0.63rem;
  font-weight: 700;
  letter-spacing: 0.06em;
  padding: 0.14rem 0.42rem;
  border-radius: 999px;
  white-space: nowrap;
}

.tray-uv.on {
  color: #f0abfc;
  background: rgba(192, 38, 211, 0.2);
  border: 1px solid rgba(232, 121, 249, 0.55);
  box-shadow: 0 0 10px rgba(217, 70, 239, 0.28);
}

.tray-uv.off {
  color: #64748b;
  background: rgba(30, 41, 59, 0.5);
  border: 1px solid rgba(100, 116, 139, 0.28);
}

.tray-badge {
  display: inline-block;
  width: fit-content;
  font-size: 0.63rem;
  font-weight: 800;
  letter-spacing: 0.06em;
  padding: 0.17rem 0.48rem;
  border-radius: 6px;
}

.tray-progress-track {
  width: 100%;
  height: 7px;
  border-radius: 999px;
  background: rgba(30, 41, 59, 0.9);
  overflow: hidden;
}

.tray-progress-fill {
  height: 100%;
  border-radius: 999px;
}

.tray-metrics {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 0.74rem;
  color: var(--text-secondary);
  font-variant-numeric: tabular-nums;
}

.tray-metrics strong {
  color: var(--text-primary);
  font-weight: 700;
}

/* Tarjetas de analítica energética */
.energy-kpi-grid {
  display: grid;
  grid-template-columns: repeat(6, minmax(0, 1fr));
  gap: 0.58rem;
  margin-bottom: 0.78rem;
}

@media (max-width: 1200px) {
  .energy-kpi-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); }
}

@media (max-width: 680px) {
  .energy-kpi-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}

.energy-card {
  padding: 0.62rem 0.76rem;
  border-radius: 10px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-card);
}

.energy-card-label {
  font-size: 0.64rem;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  color: var(--text-secondary);
  font-weight: 600;
}

.energy-card-val {
  font-size: 1.18rem;
  font-weight: 800;
  margin-top: 0.14rem;
  color: var(--text-primary);
  font-variant-numeric: tabular-nums;
}

.energy-card-sub {
  font-size: 0.68rem;
  color: var(--text-secondary);
  margin-top: 0.08rem;
}

.charts-two-col {
  display: grid;
  grid-template-columns: 1.45fr 1fr;
  gap: 0.78rem;
}

@media (max-width: 980px) {
  .charts-two-col { grid-template-columns: 1fr; }
}

/* Tabla comparativa ejecutiva */
.comp-table-wrap {
  overflow-x: auto;
  border-radius: 12px;
  border: 1px solid var(--border-subtle);
  background: rgba(6, 10, 19, 0.85);
  margin-bottom: 0.75rem;
}

.comp-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.82rem;
}

.comp-table th {
  text-align: left;
  padding: 0.68rem 0.82rem;
  font-size: 0.68rem;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--gold-soft);
  border-bottom: 1px solid var(--border-subtle);
  background: rgba(15, 23, 42, 0.9);
}

.comp-table td {
  padding: 0.66rem 0.82rem;
  border-bottom: 1px solid rgba(148, 163, 184, 0.1);
  color: var(--text-primary);
}

.comp-table tr.active-row td {
  background: rgba(30, 58, 138, 0.24);
  border-bottom-color: rgba(212, 175, 55, 0.35);
}

/* Ajuste sutil para los botones de cámara en barra lateral */
section[data-testid="stSidebar"] button[kind="primary"] {
  background: linear-gradient(135deg, #1d4ed8 0%, #1e3a8a 100%) !important;
  border: 1px solid rgba(245, 208, 97, 0.6) !important;
  color: #ffffff !important;
  font-weight: 600 !important;
}

section[data-testid="stSidebar"] button[kind="secondary"] {
  border: 1px solid rgba(148, 163, 184, 0.25) !important;
  background: rgba(15, 23, 42, 0.65) !important;
  color: #e2e8f0 !important;
}

section[data-testid="stSidebar"] button {
  font-size: 0.76rem !important;
  padding: 0.35rem 0.45rem !important;
  min-height: 2.3rem !important;
  line-height: 1.15 !important;
}
</style>
        """,
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# Renderizado de la barra lateral
# ---------------------------------------------------------------------------
def _render_sidebar() -> tuple[str, int, int, int, str, str, str, bool, int]:
    """Construye los controles interactivos en st.sidebar y devuelve su estado actual."""
    with st.sidebar:
        st.markdown(
            """
<div class="sb-brand">
  <div class="sb-brand-eyebrow">Real Madrid · Command Center 2026</div>
  <div class="sb-brand-title">🏟️ Santiago Bernabéu</div>
  <div class="sb-brand-sub">Gemelo digital 3D e hipogeo de 6 niveles</div>
</div>
            """,
            unsafe_allow_html=True,
        )

        st.markdown('<div class="sb-section-label">Modo de Escenario</div>', unsafe_allow_html=True)
        scenario = st.radio(
            "Selecciona el escenario operativo",
            options=SCENARIO_OPTIONS,
            key="scenario",
            on_change=_on_scenario_change,
            label_visibility="collapsed",
        )

        st.markdown('<div class="sb-section-label">Controles en Tiempo Real</div>', unsafe_allow_html=True)
        hypogeum_progress = st.slider(
            "Ocultamiento del césped / Hipogeo",
            min_value=0,
            max_value=100,
            step=1,
            format="%d%%",
            key="hypogeum_progress",
            help="Desciende secuencialmente las 6 bandejas de césped hasta el hipogeo subterráneo.",
        )

        roof_open = st.slider(
            "Apertura del techo retráctil",
            min_value=0,
            max_value=100,
            step=1,
            format="%d%%",
            key="roof_open",
            help="0% cerrado por completo · 100% apertura máxima.",
        )

        facade_opacity = st.slider(
            "Opacidad de la fachada / Corte",
            min_value=0,
            max_value=100,
            step=1,
            format="%d%%",
            key="facade_opacity",
            help="Reduce la opacidad para activar la vista en corte transversal del estadio.",
        )

        st.markdown('<div class="sb-section-label">Analítica Espacial 3D</div>', unsafe_allow_html=True)
        analytics_overlay = st.selectbox(
            "Capa de analítica espacial 3D",
            options=ANALYTICS_OVERLAYS,
            key="analytics_overlay",
            help="Superpone mapas tácticos xG, red de pases o radiación térmica UV en 3D.",
        )
        show_annotations = st.toggle(
            "Mostrar etiquetas / cotas 3D",
            key="show_annotations",
            help="Proyecta etiquetas de cota sobre el estadio y el hipogeo.",
        )

        st.markdown('<div class="sb-section-label">Iluminación</div>', unsafe_allow_html=True)
        lighting = st.radio(
            "Ambiente lumínico",
            options=LIGHTING_OPTIONS,
            key="lighting",
            horizontal=True,
            label_visibility="collapsed",
        )

        st.markdown('<div class="sb-section-label">Presets de Cámara</div>', unsafe_allow_html=True)
        active_camera = st.session_state["camera_preset"]
        short_labels = {
            CAMERA_AERIAL: "🦅 Aérea",
            CAMERA_PITCH: "⚽ A ras de césped",
            CAMERA_HYPOGEUM: "🏗️ Hipogeo (6 niv.)",
            CAMERA_TOP: "🛰️ Cenital",
            CAMERA_CITY: "🏙️ Plaza / Ciudad",
        }
        col_a, col_b = st.columns(2)
        with col_a:
            st.button(
                short_labels[CAMERA_AERIAL],
                key="cam_btn_aerial",
                use_container_width=True,
                type="primary" if active_camera == CAMERA_AERIAL else "secondary",
                on_click=_set_camera_preset,
                args=(CAMERA_AERIAL,),
            )
            st.button(
                short_labels[CAMERA_HYPOGEUM],
                key="cam_btn_hypogeum",
                use_container_width=True,
                type="primary" if active_camera == CAMERA_HYPOGEUM else "secondary",
                on_click=_set_camera_preset,
                args=(CAMERA_HYPOGEUM,),
            )
        with col_b:
            st.button(
                short_labels[CAMERA_PITCH],
                key="cam_btn_pitch",
                use_container_width=True,
                type="primary" if active_camera == CAMERA_PITCH else "secondary",
                on_click=_set_camera_preset,
                args=(CAMERA_PITCH,),
            )
            st.button(
                short_labels[CAMERA_TOP],
                key="cam_btn_top",
                use_container_width=True,
                type="primary" if active_camera == CAMERA_TOP else "secondary",
                on_click=_set_camera_preset,
                args=(CAMERA_TOP,),
            )
        st.button(
            short_labels[CAMERA_CITY],
            key="cam_btn_city",
            use_container_width=True,
            type="primary" if active_camera == CAMERA_CITY else "secondary",
            on_click=_set_camera_preset,
            args=(CAMERA_CITY,),
        )

        with st.expander("Ajustes de visor", expanded=False):
            viewer_height = int(
                st.slider(
                    "Altura del lienzo 3D (px)",
                    min_value=500,
                    max_value=820,
                    step=20,
                    key="viewer_height",
                )
            )

        st.button(
            "↺ Restablecer vista del escenario",
            key="reset_scenario_btn",
            use_container_width=True,
            type="secondary",
            on_click=_on_scenario_change,
            help="Vuelve a los valores recomendados del escenario activo.",
        )

        st.markdown(
            """
<div class="sb-hint">
  <strong>Controles de cámara 3D</strong><br/>
  • Arrastrar izq.: Orbitar vista<br/>
  • Rueda: Acercar / alejar<br/>
  • Arrastrar der.: Desplazar (Pan)<br/><br/>
  <strong>Botones integrados en el visor</strong><br/>
  • <strong>Auto-órbita</strong>: Tour suave 360°<br/>
  • <strong>Play / Pause</strong>: Anima hipogeo 0–100%<br/>
  • <strong>Cotas 3D</strong>: Activa etiquetas espaciales<br/>
  • <strong>Reiniciar</strong>: Vuelve al preset activo
</div>
            """,
            unsafe_allow_html=True,
        )

    return (
        scenario,
        int(hypogeum_progress),
        int(roof_open),
        int(facade_opacity),
        lighting,
        str(st.session_state["camera_preset"]),
        str(analytics_overlay),
        bool(show_annotations),
        int(viewer_height),
    )


# ---------------------------------------------------------------------------
# Cabecera Command Center
# ---------------------------------------------------------------------------
def _render_header(
    scenario: str,
    hypogeum_progress: int,
    roof_open: int,
    facade_opacity: int,
    lighting: str,
    analytics_overlay: str,
    counts: dict[str, int],
    total_kw: float,
) -> None:
    """Muestra el banner compacto de Command Center con estado en vivo y KPIs."""
    meta = SCENARIO_META.get(scenario, SCENARIO_META[SCENARIO_FOOTBALL])
    badge_text = html.escape(meta["badge"])
    desc_text = html.escape(meta["desc"])
    accent = meta["accent"]
    lighting_esc = html.escape(lighting)

    overlay_chip = ""
    if analytics_overlay != OVERLAY_NONE:
        overlay_chip = (
            f'<span class="scenario-chip" style="border-color:rgba(56,189,248,0.55);color:#38bdf8;">'
            f'◉ {html.escape(analytics_overlay)}</span>'
        )

    header_html = (
        '<div class="bernabeu-header">'
        '<div class="header-left">'
        '<div class="header-title-row">'
        '<div class="header-title">Estadio Santiago Bernabéu 3D</div>'
        '<span class="live-chip"><span class="live-dot"></span>EN VIVO · DIGITAL TWIN</span>'
        f'<span class="scenario-chip" style="border-color:{accent};color:{accent};">{badge_text}</span>'
        f'<span class="scenario-chip">☀ {lighting_esc}</span>'
        f'{overlay_chip}'
        '</div>'
        f'<div class="header-sub">{desc_text}</div>'
        '</div>'
        '<div class="kpi-strip">'
        f'<div class="kpi-box"><span class="kpi-label">Hipogeo</span><span class="kpi-value gold">{hypogeum_progress}%</span></div>'
        f'<div class="kpi-box"><span class="kpi-label">Techo</span><span class="kpi-value">{roof_open}%</span></div>'
        f'<div class="kpi-box"><span class="kpi-label">Fachada</span><span class="kpi-value">{facade_opacity}%</span></div>'
        f'<div class="kpi-box"><span class="kpi-label">Potencia</span><span class="kpi-value cyan">{total_kw:.0f} kW</span></div>'
        '<div class="kpi-box"><span class="kpi-label">Bandejas (S · T · H)</span>'
        '<div class="kpi-trays">'
        f'<span style="color:#4ade80;"><span class="dot" style="background:#22c55e;"></span>{counts["surface"]}</span>'
        f'<span style="color:#fbbf24;"><span class="dot" style="background:#f59e0b;"></span>{counts["transit"]}</span>'
        f'<span style="color:#e879f9;"><span class="dot" style="background:#d946ef;"></span>{counts["hypogeum"]}</span>'
        '</div></div>'
        '</div>'
        '</div>'
    )
    st.markdown(header_html, unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Pestaña 1: Corte transversal SVG en vivo + tarjetas de las 6 bandejas
# ---------------------------------------------------------------------------
def _build_cross_section_svg(
    trays: list[dict[str, Any]],
    scenario: str,
    hypogeum_progress: int,
) -> str:
    """Genera el diagrama SVG de corte transversal en vivo del hipogeo (6 niveles)."""
    surface_y = 48.0
    max_depth = 29.5
    vault_h = 158.0

    def depth_to_y(depth_m: float) -> float:
        clamped = max(-max_depth, min(0.0, float(depth_m)))
        return surface_y + (-clamped / max_depth) * vault_h

    vault_left = 76.0
    vault_right = 844.0
    vault_w = vault_right - vault_left
    vault_bottom = surface_y + vault_h

    levels = [
        ("N6", -6.5),
        ("N5", -10.7),
        ("N4", -14.9),
        ("N3", -19.1),
        ("N2", -23.3),
        ("N1", -27.5),
    ]
    level_lines_parts: list[str] = []
    for label, depth in levels:
        ly = depth_to_y(depth)
        level_lines_parts.append(
            f'<line x1="{vault_left:.1f}" y1="{ly:.1f}" x2="{vault_right:.1f}" y2="{ly:.1f}" '
            f'stroke="rgba(148,163,184,0.18)" stroke-width="1" stroke-dasharray="4 4"/>'
            f'<text x="{vault_right + 8:.1f}" y="{ly + 3.5:.1f}" fill="#94a3b8" '
            f'font-size="9.5" font-family="ui-sans-serif,system-ui,sans-serif" font-weight="600">'
            f'{label} · {depth:.1f}m</text>'
        )

    if scenario == SCENARIO_CONCERT:
        surface_scene = (
            '<polygon points="150,48 215,10 280,48" fill="url(#concertBeam)" opacity="0.55"/>'
            '<polygon points="210,48 265,8 320,48" fill="url(#concertBeam)" opacity="0.45"/>'
            '<rect x="136" y="25" width="96" height="23" rx="2" fill="#1e1b4b" stroke="#c084fc" stroke-width="1.2"/>'
            '<rect x="148" y="29" width="72" height="12" rx="1.5" fill="#d946ef" opacity="0.65"/>'
            '<rect x="232" y="42" width="128" height="6" rx="1" fill="#334155" stroke="#a855f7" stroke-width="0.9"/>'
            '<text x="460" y="22" text-anchor="middle" fill="#e879f9" font-size="10" '
            'font-family="ui-sans-serif,system-ui,sans-serif" font-weight="700" letter-spacing="0.08em">'
            'LOSA DE CONCIERTOS ACTIVA · ESCENARIO Y PASARELA</text>'
        )
    else:
        surface_scene = (
            '<rect x="92" y="34" width="10" height="14" fill="none" stroke="#cbd5e1" stroke-width="1.1" opacity="0.8"/>'
            '<rect x="818" y="34" width="10" height="14" fill="none" stroke="#cbd5e1" stroke-width="1.1" opacity="0.8"/>'
            '<line x1="460" y1="36" x2="460" y2="48" stroke="#cbd5e1" stroke-width="1.1" stroke-dasharray="2 2" opacity="0.7"/>'
            '<text x="460" y="22" text-anchor="middle" fill="#cbd5e1" font-size="10" '
            'font-family="ui-sans-serif,system-ui,sans-serif" font-weight="700" letter-spacing="0.08em">'
            'TERRENO DE JUEGO FIFA · COTA 0,0 m</text>'
        )

    slot_w = vault_w / 6.0
    tray_w = min(104.0, slot_w - 22.0)
    tray_h = 10.5
    trays_svg_parts: list[str] = []

    for idx, tray in enumerate(trays):
        name = html.escape(str(tray.get("name", f"Bandeja {idx + 1}")))
        status = str(tray.get("status", "EN SUPERFICIE"))
        status_esc = html.escape(status)
        progress = max(0.0, min(100.0, float(tray.get("progress", 0.0))))
        depth_m = float(tray.get("depth_m", 0.0))
        uv_active = bool(tray.get("uv_active", False))

        style = STATUS_STYLE.get(status, STATUS_STYLE["EN SUPERFICIE"])
        accent = style["dot"]
        text_color = style["text"]
        cx = vault_left + slot_w * (idx + 0.5)
        tx = cx - tray_w / 2.0
        ty = depth_to_y(depth_m)
        depth_label = "0.0m" if abs(depth_m) < 0.05 else f"{depth_m:.1f}m"

        rail_left = cx - tray_w * 0.36
        rail_right = cx + tray_w * 0.36
        trays_svg_parts.append(
            f'<line x1="{rail_left:.1f}" y1="{surface_y:.1f}" x2="{rail_left:.1f}" y2="{vault_bottom:.1f}" '
            f'stroke="rgba(148,163,184,0.2)" stroke-width="1.3"/>'
            f'<line x1="{rail_right:.1f}" y1="{surface_y:.1f}" x2="{rail_right:.1f}" y2="{vault_bottom:.1f}" '
            f'stroke="rgba(148,163,184,0.2)" stroke-width="1.3"/>'
        )

        if uv_active:
            trays_svg_parts.append(
                f'<rect x="{tx - 2:.1f}" y="{ty - 8.5:.1f}" width="{tray_w + 4:.1f}" height="8.5" '
                f'rx="2" fill="url(#uvGlow)" opacity="0.88"/>'
                f'<line x1="{tx + 8:.1f}" y1="{ty - 6.0:.1f}" x2="{tx + tray_w - 8:.1f}" y2="{ty - 6.0:.1f}" '
                f'stroke="#f0abfc" stroke-width="1.6" stroke-linecap="round"/>'
            )

        tooltip = f"{name} · {status_esc} · Prof. {depth_label} · {progress:.0f}% · UV {'ON' if uv_active else 'OFF'}"
        trays_svg_parts.append(
            f'<g><title>{tooltip}</title>'
            f'<rect x="{tx:.1f}" y="{ty - tray_h / 2.0:.1f}" width="{tray_w:.1f}" height="{tray_h:.1f}" '
            f'rx="2.5" fill="{style["bg"]}" stroke="{accent}" stroke-width="1.6"/>'
            f'<rect x="{tx + 1.5:.1f}" y="{ty - tray_h / 2.0 + 1.0:.1f}" width="{tray_w - 3.0:.1f}" height="3.2" '
            f'rx="1.2" fill="{accent}"/>'
            f'<circle cx="{cx:.1f}" cy="{ty + 1.8:.1f}" r="1.4" fill="{text_color}"/>'
            f'</g>'
        )

        trays_svg_parts.append(
            f'<text x="{cx:.1f}" y="{vault_bottom + 15:.1f}" text-anchor="middle" fill="{text_color}" '
            f'font-size="9.5" font-family="ui-sans-serif,system-ui,sans-serif" font-weight="700">'
            f'B{idx + 1} · {depth_label}</text>'
        )

    svg_markup = (
        '<svg viewBox="0 0 936 232" role="img" aria-label="Corte transversal en vivo del hipogeo de 6 bandejas">'
        '<defs>'
        '<linearGradient id="vaultBg" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0%" stop-color="#0b1224"/><stop offset="100%" stop-color="#060912"/>'
        '</linearGradient>'
        '<linearGradient id="uvGlow" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0%" stop-color="#d946ef" stop-opacity="0.72"/><stop offset="100%" stop-color="#9333ea" stop-opacity="0.06"/>'
        '</linearGradient>'
        '<linearGradient id="concertBeam" x1="0.5" y1="0" x2="0.5" y2="1">'
        '<stop offset="0%" stop-color="#e879f9" stop-opacity="0.65"/><stop offset="100%" stop-color="#7c3aed" stop-opacity="0.0"/>'
        '</linearGradient>'
        '</defs>'
        f'<rect x="{vault_left:.1f}" y="{surface_y:.1f}" width="{vault_w:.1f}" height="{vault_h:.1f}" '
        'rx="4" fill="url(#vaultBg)" stroke="rgba(148,163,184,0.38)" stroke-width="1.4"/>'
        f'<line x1="60" y1="{surface_y:.1f}" x2="{vault_right + 4:.1f}" y2="{surface_y:.1f}" '
        'stroke="#d4af37" stroke-width="2"/>'
        '<text x="68" y="51.5" text-anchor="end" fill="#f5d061" font-size="9.5" '
        'font-family="ui-sans-serif,system-ui,sans-serif" font-weight="700">0.0 m</text>'
        '<text x="68" y="209" text-anchor="end" fill="#64748b" font-size="9" '
        'font-family="ui-sans-serif,system-ui,sans-serif">-29.5 m</text>'
        + "".join(level_lines_parts)
        + surface_scene
        + "".join(trays_svg_parts)
        + '</svg>'
    )

    return (
        '<div class="section-svg-wrap">'
        '<div class="section-svg-head">'
        '<span class="section-svg-title">Corte transversal en vivo · Foso del Hipogeo (N1–N6)</span>'
        f'<span>Progreso global: <strong style="color:#f5d061;">{hypogeum_progress}%</strong> · Pasa el cursor sobre cada bandeja para ver detalles</span>'
        '</div>'
        + svg_markup
        + '</div>'
    )


def _render_hypogeum_tab(
    trays: list[dict[str, Any]],
    counts: dict[str, int],
    scenario: str,
    hypogeum_progress: int,
) -> None:
    """Renderiza el diagrama SVG en vivo y las 6 tarjetas de estado de las bandejas."""
    uv_on_count = sum(1 for tray in trays if tray.get("uv_active"))
    section_svg_html = _build_cross_section_svg(trays, scenario, hypogeum_progress)

    cards_parts: list[str] = []
    for tray in trays:
        name = html.escape(str(tray.get("name", f"Bandeja {tray.get('id', '?')}")))
        status = str(tray.get("status", "EN SUPERFICIE"))
        status_esc = html.escape(status)
        progress = max(0.0, min(100.0, float(tray.get("progress", 0.0))))
        depth_m = float(tray.get("depth_m", 0.0))
        uv_active = bool(tray.get("uv_active", False))

        style = STATUS_STYLE.get(status, STATUS_STYLE["EN SUPERFICIE"])
        uv_class = "on" if uv_active else "off"
        uv_label = "UV ON" if uv_active else "UV OFF"
        depth_display = "0.0 m" if abs(depth_m) < 0.05 else f"{depth_m:.1f} m"

        cards_parts.append(
            f'<div class="tray-card">'
            f'<div class="tray-top"><span class="tray-name">{name}</span>'
            f'<span class="tray-uv {uv_class}">{uv_label}</span></div>'
            f'<span class="tray-badge" style="background:{style["bg"]};border:1px solid {style["border"]};color:{style["text"]};">{status_esc}</span>'
            f'<div class="tray-progress-track"><div class="tray-progress-fill" style="width:{progress:.1f}%;background:{style["bar"]};"></div></div>'
            f'<div class="tray-metrics"><span>Prof. <strong>{depth_display}</strong></span><strong>{progress:.0f}%</strong></div>'
            f'</div>'
        )

    panel_html = (
        '<div class="telemetry-wrap">'
        '<div class="telemetry-head">'
        '<div><span class="telemetry-title">Telemetría en vivo · Sistema de 6 Bandejas del Hipogeo</span>'
        f'<span class="telemetry-sub">Iluminación UV activa: {uv_on_count}/6 bandejas</span></div>'
        '<div class="telemetry-legend">'
        f'<span class="legend-pill" style="color:#4ade80;"><span class="dot" style="background:#22c55e;"></span>En superficie: {counts["surface"]}</span>'
        f'<span class="legend-pill" style="color:#fbbf24;"><span class="dot" style="background:#f59e0b;"></span>En tránsito: {counts["transit"]}</span>'
        f'<span class="legend-pill" style="color:#e879f9;"><span class="dot" style="background:#d946ef;"></span>En hipogeo: {counts["hypogeum"]}</span>'
        '</div></div>'
        + section_svg_html
        + f'<div class="tray-grid">{"".join(cards_parts)}</div>'
        '</div>'
    )
    st.markdown(panel_html, unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Pestaña 2: Energía y Ciclo (gráficos SVG nativos)
# ---------------------------------------------------------------------------
def _build_power_curve_svg(
    curve_points: list[tuple[int, float]],
    current_progress: int,
    current_kw: float,
) -> str:
    """Construye la curva SVG Potencia (kW) vs. Progreso (0%–100%)."""
    w, h = 560.0, 210.0
    pad_l, pad_r, pad_t, pad_b = 52.0, 18.0, 18.0, 32.0
    pw = w - pad_l - pad_r
    ph = h - pad_t - pad_b

    max_kw = max((kw for _, kw in curve_points), default=600.0)
    max_kw = max(600.0, round(max_kw / 100.0) * 100.0 + 120.0)
    min_kw = 0.0

    def x_of(pct: float) -> float:
        return pad_l + (pct / 100.0) * pw

    def y_of(kw: float) -> float:
        return pad_t + (1.0 - (kw - min_kw) / (max_kw - min_kw)) * ph

    pts = [f"{x_of(p):.1f},{y_of(kw):.1f}" for p, kw in curve_points]
    line_d = "M " + " L ".join(pts)
    area_d = f"{line_d} L {x_of(100):.1f},{pad_t + ph:.1f} L {x_of(0):.1f},{pad_t + ph:.1f} Z"

    grid_parts: list[str] = []
    for step in range(0, 5):
        val = (max_kw / 4.0) * step
        gy = y_of(val)
        grid_parts.append(
            f'<line x1="{pad_l:.1f}" y1="{gy:.1f}" x2="{pad_l + pw:.1f}" y2="{gy:.1f}" '
            f'stroke="rgba(148,163,184,0.16)" stroke-dasharray="3 4"/>'
            f'<text x="{pad_l - 8:.1f}" y="{gy + 3.5:.1f}" text-anchor="end" fill="#94a3b8" '
            f'font-size="9.5" font-family="ui-sans-serif,system-ui,sans-serif">{val:.0f}</text>'
        )
    for pct in (0, 25, 50, 75, 100):
        gx = x_of(pct)
        grid_parts.append(
            f'<text x="{gx:.1f}" y="{pad_t + ph + 16:.1f}" text-anchor="middle" fill="#94a3b8" '
            f'font-size="9.5" font-family="ui-sans-serif,system-ui,sans-serif">{pct}%</text>'
        )

    cx = x_of(current_progress)
    cy = y_of(current_kw)

    return (
        '<div class="section-svg-wrap" style="margin-bottom:0;">'
        '<div class="section-svg-head">'
        '<span class="section-svg-title">Curva de demanda · Potencia (kW) vs. Progreso (0%–100%)</span>'
        f'<span>Punto actual: <strong style="color:#f5d061;">{current_progress}% · {current_kw:.0f} kW</strong></span>'
        '</div>'
        f'<svg viewBox="0 0 {w:.0f} {h:.0f}" role="img" aria-label="Curva de potencia en función del progreso del hipogeo">'
        '<defs>'
        '<linearGradient id="powerArea" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0%" stop-color="#38bdf8" stop-opacity="0.48"/>'
        '<stop offset="100%" stop-color="#0284c7" stop-opacity="0.02"/>'
        '</linearGradient>'
        '</defs>'
        + "".join(grid_parts)
        + f'<path d="{area_d}" fill="url(#powerArea)"/>'
        f'<path d="{line_d}" fill="none" stroke="#38bdf8" stroke-width="2.2" stroke-linejoin="round"/>'
        f'<line x1="{cx:.1f}" y1="{pad_t:.1f}" x2="{cx:.1f}" y2="{pad_t + ph:.1f}" stroke="#f5d061" stroke-width="1.6" stroke-dasharray="4 3"/>'
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="5" fill="#f5d061" stroke="#060911" stroke-width="1.8"/>'
        f'<text x="{pad_l:.1f}" y="{pad_t - 5:.1f}" fill="#64748b" font-size="9" font-family="ui-sans-serif,system-ui,sans-serif">kW</text>'
        '</svg></div>'
    )


def _build_level_load_svg(level_loads: list[dict[str, Any]]) -> str:
    """Construye barras SVG horizontales de carga eléctrica por nivel N1–N6."""
    w, h = 400.0, 210.0
    max_load = max((item["load_kw"] for item in level_loads), default=220.0)
    max_load = max(220.0, max_load)
    row_h = 28.0
    top = 18.0
    bar_x = 86.0
    max_bar_w = 248.0

    rows: list[str] = []
    for idx, item in enumerate(level_loads):
        y = top + idx * row_h
        status = item["status"]
        style = STATUS_STYLE.get(status, STATUS_STYLE["EN SUPERFICIE"])
        bw = (item["load_kw"] / max_load) * max_bar_w
        uv_tag = " · UV" if item["uv_active"] else ""
        rows.append(
            f'<text x="10" y="{y + 13:.1f}" fill="#e2e8f0" font-size="10.5" font-weight="700" '
            f'font-family="ui-sans-serif,system-ui,sans-serif">{item["level"]} (B{idx + 1})</text>'
            f'<rect x="{bar_x:.1f}" y="{y + 3:.1f}" width="{max_bar_w:.1f}" height="14" rx="4" fill="rgba(30,41,59,0.85)"/>'
            f'<rect x="{bar_x:.1f}" y="{y + 3:.1f}" width="{bw:.1f}" height="14" rx="4" fill="{style["dot"]}" opacity="0.88"/>'
            f'<text x="{bar_x + max_bar_w + 8:.1f}" y="{y + 13.5:.1f}" fill="{style["text"]}" '
            f'font-size="9.5" font-weight="700" font-family="ui-sans-serif,system-ui,sans-serif">'
            f'{item["load_kw"]:.0f} kW{uv_tag}</text>'
        )

    return (
        '<div class="section-svg-wrap" style="margin-bottom:0;">'
        '<div class="section-svg-head">'
        '<span class="section-svg-title">Carga instantánea por nivel (N1–N6)</span>'
        '<span>Hidráulica + UV + HVAC</span>'
        '</div>'
        f'<svg viewBox="0 0 {w:.0f} {h:.0f}" role="img" aria-label="Carga eléctrica estimada por nivel del hipogeo">'
        + "".join(rows)
        + '</svg></div>'
    )


def _render_energy_tab(metrics: dict[str, Any], hypogeum_progress: int) -> None:
    """Renderiza KPIs energéticos, curva SVG de potencia y carga por nivel."""
    kpi_html = (
        '<div class="energy-kpi-grid">'
        f'<div class="energy-card"><div class="energy-card-label">Potencia Total</div>'
        f'<div class="energy-card-val" style="color:#f5d061;">{metrics["total_kw"]:.1f} kW</div>'
        '<div class="energy-card-sub">Demanda instantánea</div></div>'
        f'<div class="energy-card"><div class="energy-card-label">Elevadores Hidr.</div>'
        f'<div class="energy-card-val" style="color:#fbbf24;">{metrics["hydraulics_kw"]:.1f} kW</div>'
        '<div class="energy-card-sub">Tracción de bandejas</div></div>'
        f'<div class="energy-card"><div class="energy-card-label">Iluminación UV</div>'
        f'<div class="energy-card-val" style="color:#e879f9;">{metrics["uv_kw"]:.1f} kW</div>'
        '<div class="energy-card-sub">Crecimiento agronómico</div></div>'
        f'<div class="energy-card"><div class="energy-card-label">HVAC / Clima</div>'
        f'<div class="energy-card-val" style="color:#38bdf8;">{metrics["hvac_kw"]:.1f} kW</div>'
        '<div class="energy-card-sub">Ventilación subterránea</div></div>'
        f'<div class="energy-card"><div class="energy-card-label">Estadio / LEDs</div>'
        f'<div class="energy-card-val">{metrics["stadium_led_kw"]:.1f} kW</div>'
        '<div class="energy-card-sub">Focos, halo y evento</div></div>'
        f'<div class="energy-card"><div class="energy-card-label">Ciclo · Eficiencia</div>'
        f'<div class="energy-card-val" style="color:#4ade80;">{metrics["remaining_cycle_min"]:.1f} min</div>'
        f'<div class="energy-card-sub">Efic.: {metrics["efficiency_pct"]:.1f}%</div></div>'
        '</div>'
    )
    curve_svg = _build_power_curve_svg(
        curve_points=metrics["curve_points"],
        current_progress=hypogeum_progress,
        current_kw=metrics["total_kw"],
    )
    levels_svg = _build_level_load_svg(metrics["level_loads"])

    st.markdown(
        '<div class="telemetry-wrap">'
        + kpi_html
        + f'<div class="charts-two-col">{curve_svg}{levels_svg}</div>'
        '</div>',
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# Pestaña 3: Comparativa ejecutiva y exportación CSV / JSON
# ---------------------------------------------------------------------------
def _render_comparison_export_tab(
    scenario: str,
    hypogeum_progress: int,
    roof_open: int,
    facade_opacity: int,
    lighting: str,
    camera_preset: str,
    analytics_overlay: str,
    show_annotations: bool,
    trays: list[dict[str, Any]],
    metrics: dict[str, Any],
) -> None:
    """Muestra la tabla comparativa entre escenarios y botones de descarga CSV/JSON."""
    rows_spec = [
        (
            SCENARIO_FOOTBALL,
            "~85 000 espectadores",
            "Césped FIFA desplegado (0,0 m)",
            "Base (0 min)",
            "100% abierto",
            "~580 kW",
        ),
        (
            SCENARIO_CONCERT,
            "~65 000 – 75 000 (con pista)",
            "Losa de hormigón + escenario",
            "~12 min retracción + montaje",
            "20% (acústica)",
            "~985 kW",
        ),
        (
            SCENARIO_ENGINEERING,
            "Inspección técnica",
            "Corte mixto (N1–N6 visibles)",
            "~12 min ciclo completo",
            "70% abierto",
            "~740 kW",
        ),
    ]

    tr_parts: list[str] = []
    for name, cap, slab, conv, roof, power in rows_spec:
        is_active = name == scenario
        row_cls = ' class="active-row"' if is_active else ""
        active_tag = ' <strong style="color:#f5d061;">(Activo)</strong>' if is_active else ""
        tr_parts.append(
            f'<tr{row_cls}>'
            f'<td><strong>{html.escape(name)}</strong>{active_tag}</td>'
            f'<td>{html.escape(cap)}</td>'
            f'<td>{html.escape(slab)}</td>'
            f'<td>{html.escape(conv)}</td>'
            f'<td>{html.escape(roof)}</td>'
            f'<td style="color:#38bdf8;font-weight:700;">{html.escape(power)}</td>'
            f'</tr>'
        )

    table_html = (
        '<div class="telemetry-wrap">'
        '<div class="telemetry-head">'
        '<div><span class="telemetry-title">Comparativa ejecutiva de modos operativos</span>'
        '<span class="telemetry-sub">Estadio Santiago Bernabéu · Estimaciones de referencia</span></div>'
        '</div>'
        '<div class="comp-table-wrap"><table class="comp-table">'
        '<thead><tr><th>Escenario</th><th>Capacidad</th><th>Estado de losa / césped</th>'
        '<th>Conversión</th><th>Techo sugerido</th><th>Potencia est.</th></tr></thead>'
        f'<tbody>{"".join(tr_parts)}</tbody>'
        '</table></div>'
        '</div>'
    )
    st.markdown(table_html, unsafe_allow_html=True)

    csv_data, json_data = _build_export_payload(
        scenario=scenario,
        hypogeum_progress=hypogeum_progress,
        roof_open=roof_open,
        facade_opacity=facade_opacity,
        lighting=lighting,
        camera_preset=camera_preset,
        analytics_overlay=analytics_overlay,
        show_annotations=show_annotations,
        trays=trays,
        metrics=metrics,
    )

    col_csv, col_json, col_info = st.columns([1, 1, 2])
    with col_csv:
        st.download_button(
            "⬇ Descargar telemetría (CSV)",
            data=csv_data.encode("utf-8"),
            file_name=f"bernabeu_telemetria_{hypogeum_progress}pct.csv",
            mime="text/csv",
            use_container_width=True,
        )
    with col_json:
        st.download_button(
            "⬇ Descargar telemetría (JSON)",
            data=json_data.encode("utf-8"),
            file_name=f"bernabeu_telemetria_{hypogeum_progress}pct.json",
            mime="application/json",
            use_container_width=True,
        )
    with col_info:
        st.caption(
            "Incluye los parámetros activos del estadio, el desglose de potencia energética (kW) "
            "y el estado sincronizado de las 6 bandejas del hipogeo."
        )


# ---------------------------------------------------------------------------
# Punto de entrada principal
# ---------------------------------------------------------------------------
def main() -> None:
    _init_session_state()
    _inject_custom_css()

    (
        scenario,
        hypogeum_progress,
        roof_open,
        facade_opacity,
        lighting,
        camera_preset,
        analytics_overlay,
        show_annotations,
        viewer_height,
    ) = _render_sidebar()

    # Calcular estado sincronizado de las 6 bandejas y métricas energéticas
    trays = compute_tray_states(float(hypogeum_progress))
    counts = {
        "surface": sum(1 for t in trays if t.get("status") == "EN SUPERFICIE"),
        "transit": sum(1 for t in trays if t.get("status") == "EN TRÁNSITO"),
        "hypogeum": sum(1 for t in trays if t.get("status") == "EN HIPOGEO"),
    }
    metrics = compute_engineering_metrics(
        trays=trays,
        hypogeum_progress=float(hypogeum_progress),
        roof_open=float(roof_open),
        facade_opacity=float(facade_opacity),
        lighting=lighting,
        scenario=scenario,
    )

    _render_header(
        scenario=scenario,
        hypogeum_progress=hypogeum_progress,
        roof_open=roof_open,
        facade_opacity=facade_opacity,
        lighting=lighting,
        analytics_overlay=analytics_overlay,
        counts=counts,
        total_kw=metrics["total_kw"],
    )

    # Generar e incrustar el visor 3D interactivo de Three.js
    stadium_html = build_stadium_html(
        scenario=scenario,
        hypogeum_progress=float(hypogeum_progress),
        roof_open=float(roof_open),
        facade_opacity=float(facade_opacity),
        lighting=lighting,
        camera_preset=camera_preset,
        height_px=int(viewer_height),
        show_concert_stage=(scenario == SCENARIO_CONCERT),
        analytics_overlay=analytics_overlay,
        show_annotations=show_annotations,
    )
    components.html(stadium_html, height=int(viewer_height), scrolling=False)

    tab_hypo, tab_energy, tab_comp = st.tabs(
        [
            "⚙️ Operación del Hipogeo",
            "📊 Energía y Ciclo (Telemetría)",
            "🏟️ Comparativa y Exportación",
        ]
    )
    with tab_hypo:
        _render_hypogeum_tab(
            trays=trays,
            counts=counts,
            scenario=scenario,
            hypogeum_progress=hypogeum_progress,
        )
    with tab_energy:
        _render_energy_tab(metrics=metrics, hypogeum_progress=hypogeum_progress)
    with tab_comp:
        _render_comparison_export_tab(
            scenario=scenario,
            hypogeum_progress=hypogeum_progress,
            roof_open=roof_open,
            facade_opacity=facade_opacity,
            lighting=lighting,
            camera_preset=camera_preset,
            analytics_overlay=analytics_overlay,
            show_annotations=show_annotations,
            trays=trays,
            metrics=metrics,
        )


if __name__ == "__main__":
    main()
