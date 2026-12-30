# Estadio Santiago Bernabéu 3D

Aplicación web interactiva en **Streamlit** y **Three.js** para explorar el nuevo **Estadio Santiago Bernabéu** en 3D en tiempo real, incluyendo su sistema de hipogeo subterráneo de 6 bandejas retráctiles, cubierta móvil y videomarcador 360°.

## Características principales

- **Motor 3D interactivo (Three.js + OrbitControls):** navegación fluida (orbitar, zoom y paneo) directamente en el navegador dentro de un contenedor autocontenido sin servidores locales adicionales ni archivos de textura externos.
- **Hipogeo mecánico de 6 niveles:** simulación secuencial del descenso y apilamiento de las 6 bandejas de césped natural sobre estructura metálica con guías hidráulicas y luces LED UV de crecimiento (violeta/magenta), dejando expuesta la losa de hormigón para eventos.
- **Techo retráctil y fachada envolvente:** apertura/cierre continuo de la cubierta retráctil y lamas metálicas exteriores optimizadas con `InstancedMesh` con modo de corte transversal mediante control de opacidad.
- **Videomarcador 360° dinámico:** anillo suspendido con textura animada adaptada al escenario activo.
- **Texturas procedurales (`CanvasTexture`):** césped rayado con líneas reglamentarias alineadas entre las 6 bandejas, acero cepillado, graderío azul marino y blanco, hormigón arquitectónico y marcador 360°.
- **Iluminación y escenarios:** modos de *Día*, *Atardecer* y *Noche*, junto con configuraciones para partido de fútbol, concierto (con escenario y pista oculta) e ingeniería en corte transversal.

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

Debajo del visor 3D se muestra el **panel de telemetría en vivo** de las bandejas `Bandeja 1` a `Bandeja 6`, con:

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
