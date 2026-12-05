"""Servidor Flask del simulador de paneles solares (Ixtapaluca – Atlautla)."""
import datetime
import requests
from flask import Flask, jsonify, request, render_template
import solar_model as sm

app = Flask(__name__)
NASA_URL = "https://power.larc.nasa.gov/api/temporal/hourly/point"
VARS = {"ghi": "ALLSKY_SFC_SW_DWN", "dni": "ALLSKY_SFC_SW_DNI", "dif": "ALLSKY_SFC_SW_DIFF"}


@app.get("/")
def index():
    return render_template("index.html")


@app.post("/api/nasa")
def nasa():
    d = request.get_json(force=True)
    try:
        lat, lon = float(d["lat"]), float(d["lon"])
        ini = datetime.date.fromisoformat(d["start"]); fin = datetime.date.fromisoformat(d["end"])
    except Exception:
        return jsonify(error="Revisa latitud, longitud y fechas (AAAA-MM-DD)."), 400
    if fin < ini or (fin - ini).days > 366:
        return jsonify(error="El rango debe ser de 1 a 366 días."), 400
    params = dict(parameters=",".join(VARS.values()), community="RE", longitude=lon, latitude=lat,
                  start=ini.strftime("%Y%m%d"), end=fin.strftime("%Y%m%d"), format="JSON", **{"time-standard": "LST"})
    try:
        r = requests.get(NASA_URL, params=params, timeout=90)
        if r.status_code >= 400:  # reintento sin time-standard por si la API lo rechaza
            params.pop("time-standard"); r = requests.get(NASA_URL, params=params, timeout=90)
        r.raise_for_status()
        par = r.json()["properties"]["parameter"]
    except Exception as e:
        return jsonify(error=f"No se pudo consultar NASA POWER ({e}). Usa el modo manual o pega los datos."), 502
    regs = []
    for clave in par[VARS["ghi"]]:
        v = {k: par[nombre].get(clave) for k, nombre in VARS.items()}
        if any(x is None or x <= -990 for x in v.values()):
            continue
        regs.append(dict(date=f"{clave[:4]}-{clave[4:6]}-{clave[6:8]}", hour=int(clave[8:10]), **v))
    if not regs:
        return jsonify(error="NASA POWER no devolvió datos válidos para ese rango."), 404
    return jsonify(registros=regs, n=len(regs))


@app.post("/api/simular")
def simular():
    try:
        return jsonify(sm.simular(request.get_json(force=True)))
    except Exception as e:
        return jsonify(error=f"Error de cálculo: {e}"), 400


if __name__ == "__main__":
    app.run(debug=True)
