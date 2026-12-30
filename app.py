"""Aplicación web interactiva en Streamlit para visualizar el Estadio Santiago Bernabéu 3D."""

from __future__ import annotations

import html
from typing import Any

import streamlit as st
import streamlit.components.v1 as components

from stadium_3d import (
    CAMERA_AERIAL,
    CAMERA_HYPOGEUM,
    CAMERA_PITCH,
    CAMERA_TOP,
    LIGHTING_DAY,
    LIGHTING_NIGHT,
    LIGHTING_SUNSET,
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
    page_title="Estadio Santiago Bernabéu 3D",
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
]

SCENARIO_PRESETS: dict[str, dict[str, Any]] = {
    SCENARIO_FOOTBALL: {
        "hypogeum_progress": 0,
        "roof_open": 100,
        "facade_opacity": 100,
        "lighting": LIGHTING_NIGHT,
        "camera_preset": CAMERA_AERIAL,
    },
    SCENARIO_CONCERT: {
        "hypogeum_progress": 100,
        "roof_open": 20,
        "facade_opacity": 100,
        "camera_preset": CAMERA_AERIAL,
    },
    SCENARIO_ENGINEERING: {
        "hypogeum_progress": 65,
        "roof_open": 70,
        "facade_opacity": 30,
        "camera_preset": CAMERA_HYPOGEUM,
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

DEFAULT_VIEWER_HEIGHT = 640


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
# Estilos CSS arquitectónicos (tema oscuro Bernabéu: azul noche, plata, oro)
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
  background: radial-gradient(circle at 75% -10%, rgba(30, 58, 138, 0.28), transparent 46%),
              radial-gradient(circle at 12% 0%, rgba(212, 175, 55, 0.08), transparent 36%),
              linear-gradient(180deg, #070b14 0%, #05080f 100%);
  color: var(--text-primary);
}

.block-container {
  padding-top: 1.15rem !important;
  padding-bottom: 1.25rem !important;
  padding-left: 1.6rem !important;
  padding-right: 1.6rem !important;
  max-width: 100% !important;
}

header[data-testid="stHeader"] {
  background: rgba(6, 9, 17, 0.65);
  backdrop-filter: blur(8px);
}

section[data-testid="stSidebar"] {
  background: linear-gradient(180deg, #0a101d 0%, #070b14 100%);
  border-right: 1px solid var(--border-subtle);
}

section[data-testid="stSidebar"] .block-container {
  padding-top: 1.1rem !important;
  padding-left: 1.05rem !important;
  padding-right: 1.05rem !important;
}

.sb-brand {
  padding: 0.7rem 0.85rem;
  border-radius: 12px;
  border: 1px solid var(--border-gold);
  background: linear-gradient(135deg, rgba(15, 23, 42, 0.92), rgba(23, 37, 84, 0.45));
  margin-bottom: 0.85rem;
}

.sb-brand-eyebrow {
  font-size: 0.66rem;
  letter-spacing: 0.14em;
  text-transform: uppercase;
  color: var(--gold-soft);
  font-weight: 700;
  margin-bottom: 0.18rem;
}

.sb-brand-title {
  font-size: 1.02rem;
  font-weight: 700;
  color: var(--text-primary);
  line-height: 1.25;
}

.sb-brand-sub {
  font-size: 0.74rem;
  color: var(--text-secondary);
  margin-top: 0.18rem;
}

.sb-section-label {
  font-size: 0.68rem;
  letter-spacing: 0.11em;
  text-transform: uppercase;
  color: var(--silver);
  font-weight: 700;
  margin: 0.75rem 0 0.3rem 0;
  padding-bottom: 0.25rem;
  border-bottom: 1px solid var(--border-subtle);
}

.sb-hint {
  margin-top: 0.75rem;
  padding: 0.62rem 0.75rem;
  border-radius: 10px;
  border: 1px solid var(--border-subtle);
  background: rgba(15, 23, 42, 0.55);
  font-size: 0.72rem;
  color: var(--text-secondary);
  line-height: 1.48;
}

.sb-hint strong {
  color: var(--silver);
}

.bernabeu-header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.9rem;
  padding: 0.78rem 1.08rem;
  border-radius: 14px;
  border: 1px solid var(--border-subtle);
  border-left: 3px solid var(--gold);
  background: linear-gradient(120deg, rgba(15, 23, 42, 0.92) 0%, rgba(12, 20, 38, 0.84) 60%, rgba(30, 58, 138, 0.30) 100%);
  margin-bottom: 0.7rem;
  box-shadow: 0 10px 28px rgba(0, 0, 0, 0.32);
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
  gap: 0.55rem;
}

.header-title {
  font-size: 1.28rem;
  font-weight: 800;
  letter-spacing: -0.015em;
  color: var(--text-primary);
  margin: 0;
  line-height: 1.15;
}

.scenario-chip {
  font-size: 0.66rem;
  font-weight: 700;
  letter-spacing: 0.09em;
  text-transform: uppercase;
  padding: 0.2rem 0.55rem;
  border-radius: 999px;
  border: 1px solid rgba(212, 175, 55, 0.45);
  background: rgba(15, 23, 42, 0.75);
  color: var(--gold-soft);
}

.header-sub {
  font-size: 0.8rem;
  color: var(--text-secondary);
  margin: 0;
}

.kpi-strip {
  display: flex;
  flex-wrap: wrap;
  align-items: stretch;
  gap: 0.55rem;
}

.kpi-box {
  min-width: 108px;
  padding: 0.42rem 0.72rem;
  border-radius: 10px;
  border: 1px solid var(--border-subtle);
  background: rgba(6, 9, 17, 0.62);
  display: flex;
  flex-direction: column;
  justify-content: center;
}

.kpi-label {
  font-size: 0.64rem;
  text-transform: uppercase;
  letter-spacing: 0.09em;
  color: var(--text-secondary);
  font-weight: 600;
}

.kpi-value {
  font-size: 1.08rem;
  font-weight: 800;
  color: var(--text-primary);
  line-height: 1.2;
  margin-top: 0.1rem;
}

.kpi-value.gold {
  color: var(--gold-soft);
}

.kpi-trays {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  margin-top: 0.16rem;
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

/* Panel de telemetría de las 6 bandejas */
.telemetry-wrap {
  margin-top: 0.8rem;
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
  margin-bottom: 0.72rem;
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
  .tray-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}

@media (max-width: 760px) {
  .tray-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 480px) {
  .tray-grid {
    grid-template-columns: 1fr;
  }
}

.tray-card {
  padding: 0.66rem 0.74rem;
  border-radius: 11px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-card);
  display: flex;
  flex-direction: column;
  gap: 0.45rem;
  transition: border-color 0.2s ease, transform 0.2s ease;
}

.tray-card:hover {
  border-color: rgba(212, 175, 55, 0.45);
  transform: translateY(-1px);
}

.section-svg-wrap {
  margin-bottom: 0.78rem;
  padding: 0.56rem 0.68rem 0.46rem 0.68rem;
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
  margin-bottom: 0.36rem;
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
  min-height: 2.35rem !important;
  line-height: 1.15 !important;
}
</style>
        """,
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# Renderizado de la barra lateral
# ---------------------------------------------------------------------------
def _render_sidebar() -> tuple[str, int, int, int, str, str, int]:
    """Construye los controles interactivos en st.sidebar y devuelve su estado actual."""
    with st.sidebar:
        st.markdown(
            """
<div class="sb-brand">
  <div class="sb-brand-eyebrow">Real Madrid · Arquitectura 3D</div>
  <div class="sb-brand-title">🏟️ Santiago Bernabéu</div>
  <div class="sb-brand-sub">Gemelo digital interactivo e hipogeo de 6 niveles</div>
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
        int(viewer_height),
    )


# ---------------------------------------------------------------------------
# Renderizado de cabecera y telemetría
# ---------------------------------------------------------------------------
def _render_header(
    scenario: str,
    hypogeum_progress: int,
    roof_open: int,
    facade_opacity: int,
    lighting: str,
    counts: dict[str, int],
) -> None:
    """Muestra el banner compacto con título, estado del escenario y KPIs."""
    meta = SCENARIO_META.get(scenario, SCENARIO_META[SCENARIO_FOOTBALL])
    badge_text = html.escape(meta["badge"])
    desc_text = html.escape(meta["desc"])
    accent = meta["accent"]
    lighting_esc = html.escape(lighting)

    header_html = f"""
<div class="bernabeu-header">
  <div class="header-left">
    <div class="header-title-row">
      <div class="header-title">Estadio Santiago Bernabéu 3D</div>
      <span class="scenario-chip" style="border-color:{accent};color:{accent};">{badge_text}</span>
      <span class="scenario-chip">☀ {lighting_esc}</span>
    </div>
    <div class="header-sub">{desc_text}</div>
  </div>
  <div class="kpi-strip">
    <div class="kpi-box">
      <span class="kpi-label">Hipogeo</span>
      <span class="kpi-value gold">{hypogeum_progress}%</span>
    </div>
    <div class="kpi-box">
      <span class="kpi-label">Techo</span>
      <span class="kpi-value">{roof_open}%</span>
    </div>
    <div class="kpi-box">
      <span class="kpi-label">Fachada</span>
      <span class="kpi-value">{facade_opacity}%</span>
    </div>
    <div class="kpi-box">
      <span class="kpi-label">Bandejas (S · T · H)</span>
      <div class="kpi-trays">
        <span style="color:#4ade80;"><span class="dot" style="background:#22c55e;"></span>{counts["surface"]}</span>
        <span style="color:#fbbf24;"><span class="dot" style="background:#f59e0b;"></span>{counts["transit"]}</span>
        <span style="color:#e879f9;"><span class="dot" style="background:#d946ef;"></span>{counts["hypogeum"]}</span>
      </div>
    </div>
  </div>
</div>
"""
    st.markdown(header_html, unsafe_allow_html=True)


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

    # Guías horizontales N6 (arriba) a N1 (abajo) sincronizadas con stadium_3d.py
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

    # Elemento superior sobre la losa Y=0 m según el escenario activo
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

    # Renderizar cada una de las 6 bandejas en su profundidad real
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

        # Guía hidráulica vertical por columna
        rail_left = cx - tray_w * 0.36
        rail_right = cx + tray_w * 0.36
        trays_svg_parts.append(
            f'<line x1="{rail_left:.1f}" y1="{surface_y:.1f}" x2="{rail_left:.1f}" y2="{vault_bottom:.1f}" '
            f'stroke="rgba(148,163,184,0.2)" stroke-width="1.3"/>'
            f'<line x1="{rail_right:.1f}" y1="{surface_y:.1f}" x2="{rail_right:.1f}" y2="{vault_bottom:.1f}" '
            f'stroke="rgba(148,163,184,0.2)" stroke-width="1.3"/>'
        )

        # Halo UV violeta/magenta si las luces de crecimiento están encendidas
        if uv_active:
            trays_svg_parts.append(
                f'<rect x="{tx - 2:.1f}" y="{ty - 8.5:.1f}" width="{tray_w + 4:.1f}" height="8.5" '
                f'rx="2" fill="url(#uvGlow)" opacity="0.88"/>'
                f'<line x1="{tx + 8:.1f}" y1="{ty - 6.0:.1f}" x2="{tx + tray_w - 8:.1f}" y2="{ty - 6.0:.1f}" '
                f'stroke="#f0abfc" stroke-width="1.6" stroke-linecap="round"/>'
            )

        # Rectángulo de la bandeja +tooltip interactivo <title>
        tooltip = f"{name} · {status_esc} · Prof. {depth_label} · {progress:.0f}% · UV {'ON' if uv_active else 'OFF'}"
        trays_svg_parts.append(
            f'<g>'
            f'<title>{tooltip}</title>'
            f'<rect x="{tx:.1f}" y="{ty - tray_h / 2.0:.1f}" width="{tray_w:.1f}" height="{tray_h:.1f}" '
            f'rx="2.5" fill="{style["bg"]}" stroke="{accent}" stroke-width="1.6"/>'
            f'<rect x="{tx + 1.5:.1f}" y="{ty - tray_h / 2.0 + 1.0:.1f}" width="{tray_w - 3.0:.1f}" height="3.2" '
            f'rx="1.2" fill="{accent}"/>'
            f'<circle cx="{cx:.1f}" cy="{ty + 1.8:.1f}" r="1.4" fill="{text_color}"/>'
            f'</g>'
        )

        # Etiqueta compacta por columna en la base del foso
        trays_svg_parts.append(
            f'<text x="{cx:.1f}" y="{vault_bottom + 15:.1f}" text-anchor="middle" fill="{text_color}" '
            f'font-size="9.5" font-family="ui-sans-serif,system-ui,sans-serif" font-weight="700">'
            f'B{idx + 1} · {depth_label}</text>'
        )

    svg_markup = (
        '<svg viewBox="0 0 936 232" role="img" aria-label="Corte transversal en vivo del hipogeo de 6 bandejas">'
        '<defs>'
        '<linearGradient id="vaultBg" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0%" stop-color="#0b1224"/>'
        '<stop offset="100%" stop-color="#060912"/>'
        '</linearGradient>'
        '<linearGradient id="uvGlow" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0%" stop-color="#d946ef" stop-opacity="0.72"/>'
        '<stop offset="100%" stop-color="#9333ea" stop-opacity="0.06"/>'
        '</linearGradient>'
        '<linearGradient id="concertBeam" x1="0.5" y1="0" x2="0.5" y2="1">'
        '<stop offset="0%" stop-color="#e879f9" stop-opacity="0.65"/>'
        '<stop offset="100%" stop-color="#7c3aed" stop-opacity="0.0"/>'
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


def _render_telemetry_panel(
    trays: list[dict[str, Any]],
    counts: dict[str, int],
    scenario: str,
    hypogeum_progress: int,
) -> None:
    """Muestra el corte SVG en vivo y las 6 bandejas del hipogeo con estado, barra, profundidad y UV."""
    uv_on_count = sum(1 for tray in trays if tray.get("uv_active"))
    section_svg_html = _build_cross_section_svg(
        trays=trays,
        scenario=scenario,
        hypogeum_progress=hypogeum_progress,
    )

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

        # Evitar "-0.0 m" cuando la profundidad es exactamente cero
        depth_display = "0.0 m" if abs(depth_m) < 0.05 else f"{depth_m:.1f} m"

        cards_parts.append(
            f'<div class="tray-card">'
            f'<div class="tray-top">'
            f'<span class="tray-name">{name}</span>'
            f'<span class="tray-uv {uv_class}">{uv_label}</span>'
            f'</div>'
            f'<span class="tray-badge" style="background:{style["bg"]};border:1px solid {style["border"]};color:{style["text"]};">{status_esc}</span>'
            f'<div class="tray-progress-track">'
            f'<div class="tray-progress-fill" style="width:{progress:.1f}%;background:{style["bar"]};"></div>'
            f'</div>'
            f'<div class="tray-metrics">'
            f'<span>Prof. <strong>{depth_display}</strong></span>'
            f'<strong>{progress:.0f}%</strong>'
            f'</div>'
            f'</div>'
        )

    cards_html = "".join(cards_parts)

    panel_html = (
        '<div class="telemetry-wrap">'
        '<div class="telemetry-head">'
        '<div>'
        '<span class="telemetry-title">Telemetría en vivo · Sistema de 6 Bandejas del Hipogeo</span>'
        f'<span class="telemetry-sub">Iluminación UV activa: {uv_on_count}/6 bandejas</span>'
        '</div>'
        '<div class="telemetry-legend">'
        f'<span class="legend-pill" style="color:#4ade80;"><span class="dot" style="background:#22c55e;"></span>En superficie: {counts["surface"]}</span>'
        f'<span class="legend-pill" style="color:#fbbf24;"><span class="dot" style="background:#f59e0b;"></span>En tránsito: {counts["transit"]}</span>'
        f'<span class="legend-pill" style="color:#e879f9;"><span class="dot" style="background:#d946ef;"></span>En hipogeo: {counts["hypogeum"]}</span>'
        '</div>'
        '</div>'
        + section_svg_html
        + f'<div class="tray-grid">{cards_html}</div>'
        '</div>'
    )
    st.markdown(panel_html, unsafe_allow_html=True)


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
        viewer_height,
    ) = _render_sidebar()

    # Calcular estado sincronizado de las 6 bandejas del hipogeo
    trays = compute_tray_states(float(hypogeum_progress))
    counts = {
        "surface": sum(1 for t in trays if t.get("status") == "EN SUPERFICIE"),
        "transit": sum(1 for t in trays if t.get("status") == "EN TRÁNSITO"),
        "hypogeum": sum(1 for t in trays if t.get("status") == "EN HIPOGEO"),
    }

    _render_header(
        scenario=scenario,
        hypogeum_progress=hypogeum_progress,
        roof_open=roof_open,
        facade_opacity=facade_opacity,
        lighting=lighting,
        counts=counts,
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
    )
    components.html(stadium_html, height=int(viewer_height), scrolling=False)

    _render_telemetry_panel(
        trays=trays,
        counts=counts,
        scenario=scenario,
        hypogeum_progress=hypogeum_progress,
    )


if __name__ == "__main__":
    main()
