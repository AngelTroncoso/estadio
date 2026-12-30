# Estadio Santiago Bernabéu 3D

Aplicación web interactiva en **Streamlit** y **Three.js** para explorar el nuevo **Estadio Santiago Bernabéu** en 3D en tiempo real, incluyendo su sistema de hipogeo subterráneo de 6 bandejas retráctiles, cubierta móvil y videomarcador 360°.

## Características principales

- **Motor 3D interactivo (Three.js + OrbitControls):** navegación fluida (orbitar, zoom y paneo) directamente en el navegador dentro de un contenedor autocontenido sin servidores locales adicionales ni archivos de textura externos, con **controles en vivo integrados en el HUD** (Auto-órbita, Play/Pause del hipogeo y Reiniciar cámara).
- **Entorno urbano del Paseo de la Castellana:** arbolado perimetral en `InstancedMesh`, farolas y bolardos con halos nocturnos, accesos de la plaza y silueta urbana en el horizonte respetando el corte transversal del hipogeo.
- **Realismo metálico y fachada envolvente:** cubierta retráctil móvil y lamas metálicas exteriores optimizadas con `InstancedMesh` con reflejos procedurales equirectangulares (`CanvasTexture`) calibrados para Día, Atardecer y Noche, además de corte transversal mediante opacidad.
- **Graderío vivo y detalle FIFA / Concierto:** afición procedural animada (`InstancedMesh`), banquillos técnicos, túnel de vestuarios, vallas LED perimetrales dinámicas, redes de portería translúcidas y banderines de córner. En modo Concierto se añaden torre FOH, pantallas LED laterales y público en pista con pulseras LED luminosas.
- **Hipogeo mecánico ultradetallado (6 niveles):** descenso y apilamiento secuencial de las 6 bandejas de césped con cilindros hidráulicos telescópicos cromados, vigas de celosía, conductos HVAC, pasarelas de mantenimiento amarillas con barandillas, tuberías de riego/drenaje, luces LED UV violeta/magenta y balizas LED de estado por nivel (`N1`–`N6`).
- **Iluminación cinematográfica y videomarcador 360°:** modos de *Día*, *Atardecer* y *Noche* con haces de luz volumétrica desde los reflectores de las cerchas y halo atmosférico en el horizonte, junto a un marcador 360° dinámico adaptado al escenario.
- **Texturas procedurales (`CanvasTexture`):** césped rayado con líneas reglamentarias alineadas entre las 6 bandejas, acero cepillado, entorno equirectangular de reflejos, graderío azul marino y blanco, hormigón arquitectónico, vallas publicitarias y marcador 360°.

## Digital Twin & Analítica 2026 (7 nuevas mejoras)

1. **Capa de analítica espacial 3D:** superposición translúcida sobre el terreno de juego o las bandejas del hipogeo seleccionable desde la barra lateral: *Mapa de calor (xG / Presión)*, *Red de pases táctica* y *Mapa térmico UV (Hipogeo)*.
2. **ACES Filmic, sky dome y partículas 3D:** tone mapping cinematográfico `ACESFilmicToneMapping` calibrado por iluminación, cúpula celeste con gradiente atmosférico y campo de estrellas nocturno, además de partículas atmosféricas 3D sutiles.
3. **HUD de Gemelo Digital en vivo:** contador **FPS** real, progreso instantáneo del hipogeo sincronizado con *Play/Pause*, mini-indicador de las 6 bandejas y botón **Cotas 3D** para proyectar etiquetas sobre el modelo (`Y = 0 m`, `Hipogeo N1–N6`, cerchas, videomarcador 360° y escenario).
4. **Cinemática de partido y show de drones:** en *Fútbol*, jugadores estilizados en formación táctica y balón en movimiento suave; en *Concierto*, enjambre de drones luminosos (`InstancedMesh`) realizando una coreografía animada sobre la cubierta.
5. **Materiales PBR avanzados y halos luminosos:** mapas procedurales `bumpMap` y `roughnessMap` en hormigón, lamas metálicas y franjas de césped, junto con sprites de halo suave (`AdditiveBlending`) en reflectores y videomarcador 360°.
6. **Command Center y pestañas de analítica energética:** nueva organización por pestañas (*Operación del Hipogeo*, *Energía y Ciclo* y *Comparativa y Exportación*) con potencia instantánea estimada (kW) desglosada por subsistema, curva SVG `kW vs. Progreso 0%–100%`, barras de carga por nivel `N1`–`N6` y tabla comparativa de escenarios.
7. **Exportación de telemetría instantánea:** botones de descarga directa en **CSV** y **JSON** con el estado actual de las 6 bandejas y las métricas energéticas.

## Estructura del proyecto

```text
estadio/
├── app.py              # Interfaz Streamlit, controles laterales, KPIs y panel de telemetría
├── stadium_3d.py       # Escena 3D Three.js autocontenida y cálculo de estados de las 6 bandejas
├── requirements.txt    # Dependencia mínima (streamlit)
└── README.md           # Documentación y guía de despliegue
```

## Controles y telemetría

Desde la barra lateral de `app.py` puedes ajustar en tiempo real:

- **Modo de escenario** (aplica presets automáticos editables después):
  - `Fútbol (Césped activo)`: hipogeo al 0%, techo abierto al 100%, fachada opaca y vista aérea.
  - `Concierto (Escenario + Pista oculta)`: hipogeo al 100% con escenario sobre la losa de hormigón y techo parcialmente cerrado.
  - `Ingeniería (Corte transversal)`: hipogeo al 65%, fachada translúcida al 30% y cámara enfocada en el corte de los 6 niveles.
- **Sliders en tiempo real:**
  - *Progreso del hipogeo* (`0%` – `100%`).
  - *Apertura del techo retráctil* (`0%` – `100%`).
  - *Opacidad de la fachada / corte transversal* (`0%` – `100%`).
- **Iluminación:** `Día`, `Atardecer` y `Noche`.
- **Presets de cámara:** `Aérea`, `A ras de césped`, `Corte del hipogeo (6 niveles)` y `Cenital`.
- **Restablecer vista:** botón en la barra lateral para volver al estado recomendado del escenario activo.
- **Controles en vivo en el visor 3D (HUD):** botones compactos para **Auto-órbita / Tour**, **Animar hipogeo (Play/Pause)** en tiempo real sin recargar Streamlit y **Reiniciar cámara**.

Debajo del visor 3D se muestra el **panel de telemetría en vivo** junto con un **diagrama interactivo de corte transversal SVG en tiempo real** sincronizado con las bandejas `Bandeja 1` a `Bandeja 6`, que incluye:

- **Representación gráfica del foso (`N1`–`N6`):** losa de superficie (`Y = 0 m`), posición vertical real de cada bandeja (`-6.5 m` a `-27.5 m`) y estado de las luces UV.
- **Estado codificado por color:** `EN SUPERFICIE` (verde), `EN TRÁNSITO` (ámbar) y `EN HIPOGEO` (violeta).
- **Progreso individual** (`%`), **profundidad** bajo el terreno de juego (en metros) y **estado de iluminación UV** (`UV ON` / `UV OFF`).

## Ejecución local

Requisitos: Python 3.9 o superior y conexión a internet (para cargar Three.js desde CDN).

```bash
pip install -r requirements.txt
streamlit run app.py
```

Al ejecutarse, Streamlit abrirá la aplicación en tu navegador (normalmente en `http://localhost:8501`).

## Guía de despliegue gratuito

### Opción 1: Streamlit Community Cloud

1. Sube este proyecto (`app.py`, `stadium_3d.py`, `requirements.txt` y `README.md`) a un repositorio en **GitHub**.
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
3. Haz clic en **Create Space**.
4. Sube los archivos `app.py`, `stadium_3d.py` y `requirements.txt` desde la pestaña **Files** → **Add file** → **Upload files** (o mediante `git push`).
5. Si reemplazas el `README.md` generado por Hugging Face Spaces, conserva el encabezado YAML inicial en la parte superior del archivo del Space:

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

6. Hugging Face construirá el contenedor e iniciará la aplicación automáticamente en unos minutos.
