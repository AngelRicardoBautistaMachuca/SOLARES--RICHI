# Simulador de optimización de paneles solares en azoteas
Trayecto Ixtapaluca → Atlautla · Cálculo de varias variables · R(β, γ, t)

## Estructura
- `app.py` – servidor Flask (rutas y consulta a NASA POWER).
- `solar_model.py` – modelo matemático: geometría solar, R, derivadas, Hessiana, derivada direccional y optimización con SciPy.
- `templates/index.html` y `static/style.css` – interfaz.
- `static/app.js` – JavaScript mínimo: envía los datos al servidor y dibuja gráficas y mapa.

## Cómo ejecutarlo en Visual Studio Code
1. Abre la carpeta `simulador_paneles_solares` (Archivo → Abrir carpeta).
2. Abre una terminal (Ctrl + ñ) y crea el entorno virtual:
   - Windows: `py -m venv .venv` y luego `.venv\Scripts\activate`
   - Mac/Linux: `python3 -m venv .venv` y luego `source .venv/bin/activate`
3. Instala dependencias: `pip install -r requirements.txt`
4. Ejecuta: `python app.py`
5. Abre http://127.0.0.1:5000 en el navegador.

## Uso
- **Manual**: escribe fecha, hora solar y GHI, DNI y DIF (W/m²). Los valores iniciales son de ejemplo.
- **NASA POWER**: consulta datos horarios (requiere internet). Puedes calcular una hora o el periodo completo (energía E del panel fijo).
- **Pegar datos**: una fila por hora `AAAA-MM-DD,hora,GHI,DNI,DIF`.

## Modelo
cos θ = sen α cos β + cos α sen β cos(γs − γ)
R = DNI·máx(0, cos θ) + DIF·(1 + cos β)/2 + ρ·GHI·(1 − cos β)/2
(modelo simplificado: solo el primer término). En periodo: E = Σ R·Δt, Δt = 1 h.

## Por verificar antes de presentar
- Nombres de variables, `community=RE` y `time-standard=LST` en la documentación vigente de NASA POWER.
- Se supone que cada dato horario corresponde a la mitad de la hora (t = hora + 0.5) y que el tiempo LST es hora solar local; confirmarlo en la metadata de la API.
- Resolución espacial de NASA POWER: puntos muy cercanos del trayecto pueden recibir los mismos datos.
