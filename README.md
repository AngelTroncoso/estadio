<div align="center">

# 🏟️ Estadio Santiago Bernabéu 3D · Digital Twin

**Aplicación web interactiva en Streamlit y Three.js para explorar en tiempo real el nuevo Estadio Santiago Bernabéu, su entorno urbano de Madrid, un partido de fútbol simulado y el hipogeo subterráneo de 6 bandejas retráctiles.**

<br/>

[![Python](https://img.shields.io/badge/Python-3.9%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/Streamlit-%E2%89%A5%201.32-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white)](https://streamlit.io/)
[![Three.js](https://img.shields.io/badge/Three.js-r128%20WebGL-000000?style=for-the-badge&logo=threedotjs&logoColor=white)](https://threejs.org/)
[![ACES PBR](https://img.shields.io/badge/Render-ACES%20Filmic%20PBR-D4AF37?style=for-the-badge&logoColor=white)](#-digital-twin--analítica-2026)

[![Hipogeo](https://img.shields.io/badge/Hipogeo-6%20Bandejas%20UV-9333EA?style=flat-square)](#-controles-y-telemetría)
[![Entorno Ciudad](https://img.shields.io/badge/Entorno-Madrid%20%2B%20Ciudad%20Viva-0EA5E9?style=flat-square)](#-características-principales)
[![Partido AI](https://img.shields.io/badge/F%C3%BAtbol-IA%20T%C3%A1ctica%20%2B%20F%C3%ADsica%20Bal%C3%B3n-16A34A?style=flat-square)](#-características-principales)
[![Exportación](https://img.shields.io/badge/Telemetr%C3%ADa-CSV%20%2F%20JSON-F59E0B?style=flat-square)](#-controles-y-telemetría)
[![GitHub last commit](https://img.shields.io/github/last-commit/AngelTroncoso/estadio?style=flat-square&color=22C55E&label=Último%20commit)](https://github.com/AngelTroncoso/estadio/commits/main)
[![GitHub repo size](https://img.shields.io/github/repo-size/AngelTroncoso/estadio?style=flat-square&color=6366F1&label=Tamaño)](https://github.com/AngelTroncoso/estadio)
[![Deploy on Streamlit](https://img.shields.io/badge/Deploy-Streamlit%20Cloud-FF4B4B?style=flat-square&logo=streamlit&logoColor=white)](https://share.streamlit.io/)

<br/>

<img src="assets/bernabeu_hero.jpg" alt="Ilustración conceptual del Gemelo Digital 3D del Estadio Santiago Bernabéu con su hipogeo subterráneo iluminado en UV y entorno urbano de Madrid" width="100%" />

<sub><em>Ilustración conceptual representativa del Gemelo Digital 3D: fachada metálica de lamas, cubierta retráctil, videomarcador 360°, corte transversal del hipogeo con iluminación UV y entorno urbano del Paseo de la Castellana.</em></sub>

<br/>

[Características](#-características-principales) •
[Digital Twin 2026](#-digital-twin--analítica-2026) •
[Controles y Telemetría](#-controles-y-telemetría) •
[Estructura](#-estructura-del-proyecto) •
[Historial](#-historial-de-mejoras) •
[Ejecución local](#-ejecución-local) •
[Despliegue](#-guía-de-despliegue-gratuito)

</div>

---

## ✨ Características principales

| Área | Descripción |
| :--- | :--- |
| ![WebGL](https://img.shields.io/badge/Motor%203D-WebGL-0F172A?style=flat-square) | **Three.js + OrbitControls** autocontenido (sin servidores locales ni texturas externas), con controles integrados en el HUD: *Auto-órbita*, *Play/Pause* del hipogeo, *Cotas 3D*, *Seguir balón* y *Reiniciar cámara*. |
| ![Ciudad](https://img.shields.io/badge/Ciudad-Madrid-0284C7?style=flat-square) | **Entorno urbano completo:** *Paseo de la Castellana*, *Av. de Concha Espina*, *Calle de Padre Damián* y *Rafael Salgado*, carril bici verde, pasos de cebra, semáforos animados (rojo/ámbar/verde), tráfico móvil (coches, taxis y autobuses EMT), arquitectura variada con vallas luminosas y **Parque Bernabéu** con estanque y chorros de agua animados. |
| ![Comercios](https://img.shields.io/badge/Locales-Exterior%20%2B%20Interior-EA580C?style=flat-square) | **11 locales exteriores** con toldos a rayas y terrazas (*Tienda Oficial RM*, *Taquillas*, *Food Market*, *Café Bernabéu*, *Tapas & Sky Bar*, *Merchandising*, *Museo Tour*, *Farmacia 24H*, *Heladería*, *Fan Zone Pub*, *Kiosco Prensa*), estación **Metro Bernabéu L10**, marquesina EMT y **galería interior** con kioscos, palcos VIP acristalados y cabina de prensa. |
| ![Hinchas](https://img.shields.io/badge/Hinchas-~1600%20Animados-1D4ED8?style=flat-square) | Hasta **~320 peatones y aficionados exteriores** (colas, *Fan Zones* con banderas, paseantes orientados) y **~1.280 hinchas en las gradas** (`InstancedMesh`) con sector visitante, **La Ola mexicana**, banderas, tifos (*HALA MADRID*, *15 COPAS*), flashes de cámaras y celebración en gol. |
| ![Naturaleza](https://img.shields.io/badge/Vegetaci%C3%B3n-5%20Especies-16A34A?style=flat-square) | **5 tipos de árboles y vegetación:** plátanos/robles de doble copa, pinos mediterráneos/cipreses cónicos, palmeras con frondas arqueadas, jacarandas en flor lila/rosa y setos recortados con parterres florales (además de maceteros ornamentales en la zona VIP interior). |
| ![Fauna](https://img.shields.io/badge/Fauna-Urbana-65A30D?style=flat-square) | **Animales animados:** bandada de aves en vuelo con aleteo y rumbo tangente, palomas picoteando en la plaza, patos nadando en el estanque del parque, perros paseando con cola animada y ardillas saltando cerca de los árboles. |
| ![Señalética](https://img.shields.io/badge/Se%C3%B1al%C3%A9tica-Integral-EAB308?style=flat-square) | Pórtico vial sobre la Castellana, rombo de *Metro*, tótems `P` de parking con plazas libres, mupis informativos con mini-plano, arcos *Puerta 1–4*, sectores interiores (*Fondo Norte/Sur*, *Grada Este*), carteles `SALIDA ↑ / ASEOS / WC`, *PRENSA · PALCO VIP* y mesa del cuarto árbitro. |
| ![Fútbol](https://img.shields.io/badge/Partido-F%C3%ADsica%20%2B%20IA-DC2626?style=flat-square) | **Simulación realista de fútbol:** 22 jugadores articulados (4-3-3 vs. 4-4-2), árbitro, 2 jueces de línea con banderín, stewards y fotógrafos; **pelota hexagonal con rotación física**, sombra dinámica, estela y jugadas tácticas (conducción, pase raso, balón filtrado, centro al área, remate, atajada en estirada y **¡GOOOL!** con celebración en gradas, LEDs y videomarcador 360°), más botón HUD **`⚽ Seguir balón`**. |
| ![Hipogeo](https://img.shields.io/badge/Hipogeo-N1%E2%80%93N6%20UV-9333EA?style=flat-square) | **Hipogeo mecánico ultradetallado:** descenso y apilamiento secuencial de las 6 bandejas de césped con cilindros hidráulicos cromados, vigas de celosía, conductos HVAC, pasarelas amarillas, tuberías de riego/drenaje, iluminación LED UV violeta/magenta y balizas de estado por nivel (`N1`–`N6`). |
| ![PBR](https://img.shields.io/badge/Fachada-Metal%20PBR-64748B?style=flat-square) | Cubierta retráctil móvil y lamas metálicas optimizadas con `InstancedMesh`, reflejos procedurales equirectangulares (`CanvasTexture`) calibrados para *Día*, *Atardecer* y *Noche*, haces volumétricos y videomarcador 360° dinámico. En modo *Concierto* incluye escenario, torre FOH, pantallas laterales y público con pulseras LED. |

---

## 📊 Digital Twin & Analítica 2026

1. **Capas de analítica espacial 3D:** *Mapa de calor (xG / Presión)*, *Red de pases táctica* y *Mapa térmico UV (Hipogeo)* proyectados sobre el terreno de juego o las bandejas.
2. **ACES Filmic, sky dome y partículas 3D:** tone mapping cinematográfico `ACESFilmicToneMapping`, cúpula celeste con gradiente, estrellas nocturnas y partículas atmosféricas sutiles.
3. **HUD de Gemelo Digital en vivo:** contador **FPS** real, progreso `%` instantáneo del hipogeo, mini-indicador `B1`–`B6`, **`⌖ Cotas 3D`** proyectadas sobre hitos clave y botón **`⚽ Seguir balón`**.
4. **Partido en vivo y show de drones:** en *Fútbol*, jugada táctica continua con marcador dinámico; en *Concierto*, coreografía de **96 drones luminosos** (`InstancedMesh`) sobre la cubierta.
5. **Materiales PBR avanzados y halos luminosos:** `bumpMap` / `roughnessMap` procedurales en hormigón, lamas metálicas y franjas de césped, junto con *glow sprites* (`AdditiveBlending`) en reflectores y videomarcador 360°.
6. **Command Center energético:** 3 pestañas (*Operación del Hipogeo*, *Energía y Ciclo* y *Comparativa y Exportación*) con potencia instantánea (kW), curva SVG `kW vs. Progreso 0%–100%` y barras de carga `N1`–`N6`.
7. **Exportación instantánea:** descarga directa de la telemetría completa en **CSV** y **JSON**.

---

## 📁 Estructura del proyecto

```text
estadio/
├── app.py                   # Command Center Streamlit: controles, KPIs, SVG, tabs energéticas y exportación
├── stadium_3d.py            # Motor 3D Three.js autocontenido, ciudad viva, partido AI, PBR/ACES e hipogeo
├── assets/
│   └── bernabeu_hero.jpg    # Imagen representativa del proyecto para el README
├── requirements.txt         # Dependencia mínima (streamlit)
└── README.md                # Documentación, historial de mejoras y guía de despliegue
```

---

## 🎛️ Controles y telemetría

Desde la barra lateral de `app.py` puedes controlar en tiempo real:

- **Modo de escenario** (aplica presets editables):
  - `Fútbol (Césped activo)`: hipogeo `0%`, techo `100%`, fachada `100%`, iluminación *Noche*.
  - `Concierto (Escenario + Pista oculta)`: hipogeo `100%`, losa de conciertos con escenario y techo `20%`.
  - `Ingeniería (Corte transversal)`: hipogeo `65%`, fachada `30%`, mapa térmico UV y cotas 3D activas.
- **Sliders en tiempo real:** *Ocultamiento del césped / Hipogeo* (`0–100%`), *Apertura del techo retráctil* (`0–100%`) y *Opacidad de la fachada / Corte* (`0–100%`).
- **Analítica Espacial 3D:** `Ninguno`, `Mapa de calor (xG / Presión)`, `Red de pases táctica` y `Mapa térmico UV (Hipogeo)`, más toggle de **Etiquetas / cotas 3D**.
- **Iluminación:** `Día`, `Atardecer` y `Noche`.
- **Presets de cámara:** `Aérea`, `A ras de césped`, `Corte del hipogeo (6 niveles)`, `Cenital` y **`Plaza / Ciudad`**.
- **Controles en el HUD del visor 3D:** **FPS**, mini-estado `B1`–`B6`, **Auto-órbita**, **Play/Pause** del hipogeo, **`⌖ Cotas 3D`**, **`⚽ Seguir balón`** (en modo *Fútbol*) y **Reiniciar cámara**.

Debajo del visor, el **Command Center** organiza la telemetría en 3 pestañas:

- **⚙️ Operación del Hipogeo:** diagrama SVG de corte transversal en vivo (`Y = 0 m`, `N1`–`N6` de `-6.5 m` a `-27.5 m`) + 6 tarjetas de estado (`EN SUPERFICIE`, `EN TRÁNSITO`, `EN HIPOGEO`, profundidad y `UV ON/OFF`).
- **📊 Energía y Ciclo (Telemetría):** desglose en kW (*Hidráulica*, *UV*, *HVAC* y *Estadio/LEDs*), tiempo restante de ciclo, eficiencia, curva SVG `kW vs. Progreso` y barras de carga `N1`–`N6`.
- **🏟️ Comparativa y Exportación:** tabla comparativa de escenarios y botones de descarga en **CSV** y **JSON**.

---

## 🕒 Historial de mejoras

| Commit | Versión | Hito | Resumen |
| :--- | :---: | :--- | :--- |
| `4246679` | ![v1.0](https://img.shields.io/badge/v1.0-Base-64748B?style=flat-square) | **Visor 3D + Hipogeo** | Escena Three.js + OrbitControls, hipogeo de 6 bandejas, techo retráctil, videomarcador 360° y telemetría Streamlit. |
| `c97a443` | ![v2.0](https://img.shields.io/badge/v2.0-Realismo%203D-2563EB?style=flat-square) | **Entorno urbano + SVG** | Paseo de la Castellana, reflejos equirectangulares, afición animada, detalles FIFA/Concierto, hipogeo detallado, HUD y corte SVG. |
| `c0b9cea` | ![v3.0](https://img.shields.io/badge/v3.0-Digital%20Twin-D4AF37?style=flat-square) | **Analítica 2026** | Overlays espaciales (xG, pases, UV), ACES Filmic, cielo estrellado, partículas, FPS, cotas 3D, drones, PBR, tabs kW y CSV/JSON. |
| `a3b2c91` | ![v3.1](https://img.shields.io/badge/v3.1-Plaza%20Viva-0EA5E9?style=flat-square) | **Parking y locales** | Estacionamientos con autos y autobuses (`InstancedMesh`), 5 locales/kioscos y ~220 peatones animados en la plaza. |
| `599e9f1` | ![v3.2](https://img.shields.io/badge/v3.2-UI%20Cloud-6366F1?style=flat-square) | **Ajuste Streamlit Cloud** | Espaciado superior (`padding-top: 4.25rem`) y contraste de `stHeader` para despejar el banner y los KPIs. |
| `93a256e` | ![v4.0](https://img.shields.io/badge/v4.0-Ciudad%20%2B%20IA-16A34A?style=flat-square) | **Ciudad viva y partido real** | Red viaria, tráfico, semáforos, Parque Bernabéu con estanque y patos, 11 locales + galería interior y palcos VIP, 5 especies de árboles, fauna urbana, señalética integral, *La Ola* y partido realista con física del balón, goles y *Seguir balón*. |
| `6156325` | ![v4.1](https://img.shields.io/badge/v4.1-Hotfix-EF4444?style=flat-square) | **Recarga segura en Cloud** | Detección de caché obsoleto en `sys.modules["stadium_3d"]` con `importlib.reload` automático para evitar `ImportError` en recargas en caliente. |

---

## 💻 Ejecución local

Requisitos: **Python 3.9+** y conexión a internet (para cargar Three.js desde CDN).

```bash
pip install -r requirements.txt
streamlit run app.py
```

Al ejecutarse, Streamlit abrirá la aplicación en tu navegador (normalmente en `http://localhost:8501`).

---

## ☁️ Guía de despliegue gratuito

### Opción 1: Streamlit Community Cloud

1. Sube este proyecto (`app.py`, `stadium_3d.py`, `requirements.txt`, `assets/` y `README.md`) a un repositorio en **GitHub**.
2. Accede a [share.streamlit.io](https://share.streamlit.io/) e inicia sesión con tu cuenta de GitHub.
3. Haz clic en **Create app** / **New app**.
4. Selecciona tu repositorio, la rama principal (`main`) y establece `app.py` como archivo principal (**Main file path**).
5. Haz clic en **Deploy** y espera a que termine la instalación de `requirements.txt`.

### Opción 2: Hugging Face Spaces (SDK Streamlit)

1. Crea una cuenta gratuita en [huggingface.co](https://huggingface.co/) y ve a **Spaces** → **Create new Space**.
2. Asigna un nombre al Space y configura:
   - **Space SDK:** `Streamlit`
   - **Space hardware:** `CPU basic · Free`
   - **Visibility:** `Public` (o `Private` según prefieras)
3. Sube `app.py`, `stadium_3d.py`, `requirements.txt` y `assets/` mediante la interfaz web o `git push`.
4. Si reemplazas el `README.md` generado por Hugging Face Spaces, conserva su encabezado YAML inicial:

   ```yaml
   ---
   title: Estadio Santiago Bernabeu 3D
   emoji: 🏟️
   colorFrom: blue
   colorTo: indigo
   sdk: streamlit
   app_file: app.py
   pinned: false
   ---
   ```

5. Hugging Face construirá el contenedor e iniciará la aplicación automáticamente en unos minutos.
