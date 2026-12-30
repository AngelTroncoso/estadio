# Estadio Santiago Bernabéu 3D

Aplicación web interactiva en **Streamlit** y **Three.js** para explorar el nuevo **Estadio Santiago Bernabéu** en 3D en tiempo real, incluyendo su sistema de hipogeo subterráneo de 6 bandejas retráctiles, cubierta móvil y videomarcador 360°.

## Características principales

- **Motor 3D interactivo (Three.js + OrbitControls):** navegación fluida (orbitar, zoom y paneo) directamente en el navegador dentro de un contenedor autocontenido sin servidores locales adicionales ni archivos de textura externos, con **controles en vivo integrados en el HUD** (Auto-órbita, Play/Pause del hipogeo y Reiniciar cámara).
- **Entorno urbano del Paseo de la Castellana:** arbolado perimetral en `InstancedMesh`, farolas y bolardos con halos nocturnos, accesos de la plaza y silueta urbana en el horizonte respetando el corte transversal del hipogeo.
- **Entorno vivo real (plaza exterior):** estacionamientos en superficie con plazas pintadas, flota de autos y autobuses (`InstancedMesh`) con casetas/barreras de control, locales comerciales y kioscos con escaparates iluminados y letreros (*Tienda Oficial*, *Taquillas*, *Food Market*, *Café Bernabéu*, *Merchandising*), además de cientos de peatones y aficionados animados caminando por la plaza y haciendo fila en los accesos (`InstancedMesh`).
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

## Historial de mejoras

| Ronda | Mejora principal | Resumen |
| :--- | :--- | :--- |
| Base | Visor 3D + Hipogeo 6 niveles | Escena Three.js autocontenida, techo retráctil, videomarcador 360°, 6 bandejas UV y app Streamlit. |
| Urban & PBR | Entorno urbano + SVG en vivo | Paseo de la Castellana, reflejos equirectangulares, afición animada, detalles FIFA/Concierto, hipogeo detallado, controles HUD y diagrama SVG. |
| Digital Twin 2026 | Analítica 3D y Command Center | Overlays espaciales (xG, pases, UV), ACES Filmic, sky dome, cotas 3D, drones/jugadores, pestañas de energía kW y exportación CSV/JSON. |
| Entorno vivo real | Parking, locales y peatones | Estacionamientos en superficie con autos y autobuses (`InstancedMesh`), locales y kioscos (*Tienda Oficial*, *Taquillas*, *Food Market*, *Café Bernabéu*, *Merchandising*) y público caminando en la plaza exterior. |

## Estructura del proyecto

```text
estadio/
├── app.py              # Command Center Streamlit: controles, KPIs, SVG, tabs energéticas y exportación CSV/JSON
├── stadium_3d.py       # Escena 3D Three.js autocontenida, analítica espacial, PBR/ACES e hipogeo de 6 bandejas
├── requirements.txt    # Dependencia mínima (streamlit)
└── README.md           # Documentación, historial de mejoras y guía de despliegue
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
- **Gemelo Digital y Analítica 3D:**
  - *Capa de analítica espacial 3D:* `Ninguno`, `Mapa de calor (xG / Presión)`, `Red de pases táctica` y `Mapa térmico UV (Hipogeo)`.
  - *Mostrar etiquetas / cotas 3D:* proyecta etiquetas sobre los hitos del estadio (`Y = 0 m`, `Hipogeo N1–N6`, cerchas, videomarcador 360° y escenario).
- **Iluminación:** `Día`, `Atardecer` y `Noche`.
- **Presets de cámara:** `Aérea`, `A ras de césped`, `Corte del hipogeo (6 niveles)` y `Cenital`.
- **Restablecer vista:** botón `↺ Restablecer vista del escenario` en la barra lateral para volver al estado recomendado del escenario activo.
- **Controles en vivo en el visor 3D (HUD):** contador **FPS** real, progreso instantáneo del hipogeo, mini-indicador de las 6 bandejas (`B1`–`B6`) y botones compactos para **Auto-órbita**, **Animar hipogeo (Play/Pause)** sin recargar Streamlit, **`⌖ Cotas 3D`** y **Reiniciar cámara**.

Debajo del visor 3D, el **Command Center** se organiza en 3 pestañas:

- **⚙️ Operación del Hipogeo:** diagrama interactivo de corte transversal **SVG** en tiempo real (`Y = 0 m`, niveles `N1`–`N6` de `-6.5 m` a `-27.5 m`, halos UV y tooltips) + las 6 tarjetas de bandejas (`EN SUPERFICIE` verde, `EN TRÁNSITO` ámbar, `EN HIPOGEO` violeta, `%` individual, profundidad en metros y `UV ON` / `UV OFF`).
- **📊 Energía y Ciclo (Telemetría):** potencia instantánea estimada (kW) desglosada por subsistema (*Hidráulica*, *UV*, *HVAC* y *Estadio/LEDs*), tiempo restante de ciclo, eficiencia energética, **curva SVG** de potencia (`kW vs. Progreso 0%–100%`) con marcador actual y **barras SVG** de carga por nivel `N1`–`N6`.
- **🏟️ Comparativa y Exportación:** tabla ejecutiva comparando `Fútbol`, `Concierto` e `Ingeniería` y botones de descarga directa en **CSV** y **JSON** con la telemetría actual de las 6 bandejas y métricas energéticas.

## Historial de mejoras

| Commit | Hito | Resumen |
| :--- | :--- | :--- |
| `4246679` | **v1.0 Base** | Escena 3D Three.js + OrbitControls, hipogeo de 6 bandejas, techo retráctil, videomarcador 360° y telemetría en Streamlit. |
| `c97a443` | **v2.0 Realismo 3D** | Entorno urbano (Paseo de la Castellana), reflejos metálicos equirectangulares, afición animada, redes/banderines FIFA, concierto con FOH/pulseras LED, hipogeo con cilindros/HVAC/pasarelas, controles HUD en vivo y corte transversal SVG. |
| `c0b9cea` | **v3.0 Digital Twin 2026** | Overlays de analítica espacial 3D (xG, pases, térmico UV), ACES Filmic + cielo estrellado + partículas, FPS y cotas 3D en el HUD, 22 jugadores/balón y show de 96 drones, PBR avanzado + glow sprites, pestañas energéticas SVG y exportación CSV/JSON. |
| `a3b2c91` | **v3.1 Entorno vivo real** | Estacionamientos exteriores en superficie con autos y autobuses (`InstancedMesh`), 5 locales/kioscos con letreros (`Tienda Oficial`, `Taquillas`, `Food Market`, `Café Bernabéu`, `Merchandising`) y ~220 peatones/aficionados animados en la plaza. |
| `599e9f1` | **v3.2 Ajuste UI Cloud** | Ajuste de `padding-top` (`4.25rem`) en `.block-container` y `div[data-testid="stMainBlockContainer"]` más contraste del borde de `stHeader` para que la barra superior de Streamlit Cloud no oculte el banner ni los KPIs. |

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
