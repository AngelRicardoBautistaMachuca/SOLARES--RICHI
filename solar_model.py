"""Modelo matemático del simulador: R(β, γ, t) para un panel solar.

Convenciones: β = inclinación (0° horizontal, 90° vertical);
γ = azimut del panel (0° sur, este negativo, oeste positivo);
α = altura solar; γs = azimut del Sol (misma convención).
Los cálculos internos usan radianes; los resultados se informan por grado.
"""
import datetime
import numpy as np
from scipy.optimize import minimize

DEG = np.pi / 180.0


# ---------- geometría solar ----------
def declinacion(n):
    """Declinación solar (grados), Cooper (1969)."""
    return 23.45 * np.sin(np.radians(360.0 * (284 + np.asarray(n, float)) / 365.0))


def posicion_solar(lat, n, t):
    """Altura α y azimut γs (grados) para día n y hora solar t."""
    d = np.radians(declinacion(n))
    w = np.radians(15.0 * (np.asarray(t, float) - 12.0))
    p = np.radians(lat)
    sen_alt = np.sin(p) * np.sin(d) + np.cos(p) * np.cos(d) * np.cos(w)
    alt = np.arcsin(np.clip(sen_alt, -1, 1))
    az = np.arctan2(np.sin(w), np.cos(w) * np.sin(p) - np.tan(d) * np.cos(p))
    return np.degrees(alt), np.degrees(az)


class Muestras:
    """Conjunto de horas con su posición solar y sus componentes de radiación."""

    def __init__(self, lat, registros):
        n, t, g, b, f = [], [], [], [], []
        for r in registros:
            d = datetime.date.fromisoformat(r["date"])
            n.append(d.timetuple().tm_yday)
            t.append(float(r["t"]) if r.get("t") is not None else float(r["hour"]) + 0.5)
            g.append(float(r["ghi"])); b.append(float(r["dni"])); f.append(float(r["dif"]))
        self.n, self.t = np.array(n), np.array(t)
        self.ghi, self.dni, self.dif = np.array(g), np.array(b), np.array(f)
        alt, az = posicion_solar(lat, self.n, self.t)
        self.alt = np.radians(alt); self.az = np.radians(az)
        self.sa, self.ca = np.sin(self.alt), np.cos(self.alt)
        self.dia = self.sa > 0
        self.N = len(self.n)


# ---------- modelo R y derivadas ----------
def evaluar(S, beta, gamma, rho, completo=True):
    """R y derivadas (en radianes) sumadas sobre las muestras."""
    cb, sb = np.cos(beta), np.sin(beta)
    dlt = S.az - gamma
    cd, sd = np.cos(dlt), np.sin(dlt)
    cos_t = S.sa * cb + S.ca * sb * cd
    act = (S.dia & (cos_t > 0)).astype(float)
    W = S.dni * act
    R = W * cos_t
    Rb = W * (-S.sa * sb + S.ca * cb * cd)
    Rg = W * (S.ca * sb * sd)
    Rbb = W * (-S.sa * cb - S.ca * sb * cd)
    Rgg = W * (-S.ca * sb * cd)
    Rbg = W * (S.ca * cb * sd)
    out = dict(R=R.sum(), Rb=Rb.sum(), Rg=Rg.sum(), Rbb=Rbb.sum(), Rgg=Rgg.sum(), Rbg=Rbg.sum())
    out["directa"] = out["R"]
    if completo:
        dd = (S.dif * S.dia)
        gg = (S.ghi * S.dia)
        dif = (dd * (1 + cb) / 2).sum()
        ref = (rho * gg * (1 - cb) / 2).sum()
        A = (dd - rho * gg).sum()
        out["R"] += dif + ref
        out["Rb"] += -sb / 2 * A
        out["Rbb"] += -cb / 2 * A
        out["difusa"], out["reflejada"] = dif, ref
    else:
        out["difusa"] = out["reflejada"] = 0.0
    return out


def solo_R(S, beta, gamma, rho, completo=True):
    cb, sb = np.cos(beta), np.sin(beta)
    cos_t = S.sa * cb + S.ca * sb * np.cos(S.az - gamma)
    R = (S.dni * S.dia * np.maximum(0, cos_t)).sum()
    if completo:
        R += (S.dif * S.dia * (1 + cb) / 2).sum() + (rho * S.ghi * S.dia * (1 - cb) / 2).sum()
    return float(R)


def derivada_direccional(ev, phi_deg):
    """D_u R = R_β cos φ + R_γ sen φ  (por grado)."""
    p = np.radians(phi_deg)
    return float((ev["Rb"] * np.cos(p) + ev["Rg"] * np.sin(p)) * DEG)


def clasificar(ev):
    D = ev["Rbb"] * ev["Rgg"] - ev["Rbg"] ** 2
    if abs(D) < 1e-9 * max(1.0, abs(ev["Rbb"] * ev["Rgg"])):
        tipo = "no concluyente (D = 0)"
    elif D > 0 and ev["Rbb"] < 0:
        tipo = "máximo local"
    elif D > 0:
        tipo = "mínimo local"
    else:
        tipo = "punto silla"
    return float(D), tipo


# ---------- optimización ----------
def _lim(a):  # envuelve γ a (-180, 180]
    a = (a + 180.0) % 360.0 - 180.0
    return 180.0 if a == -180.0 else a


def optimizar(S, rho, completo, signo=-1.0):
    """signo=-1 busca máximos; +1 mínimos. Devuelve lista de puntos críticos distintos."""
    def f(v):
        e = evaluar(S, v[0], v[1], rho, completo)
        return signo * e["R"], signo * np.array([e["Rb"], e["Rg"]])

    hallados = []
    for b0 in (10, 30, 50, 70):
        for g0 in (-135, -90, -45, 0, 45, 90, 135, 180):
            r = minimize(f, np.radians([b0, g0]), jac=True, method="L-BFGS-B",
                         bounds=[(0, np.pi / 2), (-np.pi, np.pi)], options=dict(maxiter=200))
            b, g = np.degrees(r.x)
            g = _lim(g)
            if b < 0.05:
                g = 0.0
            if not any(abs(b - p["beta"]) < 0.5 and (abs(_lim(g - p["gamma"])) < 1.0 or b < 0.5) for p in hallados):
                hallados.append(dict(beta=float(b), gamma=float(g)))
    return hallados


def punto_info(S, rho, completo, b, g):
    e = evaluar(S, np.radians(b), np.radians(g), rho, completo)
    D, tipo = clasificar(e)
    grad = np.hypot(e["Rb"], e["Rg"]) * DEG
    frontera = b < 0.05 or b > 89.95
    if grad > 1e-3 * max(1.0, abs(e["R"])) and not frontera:
        tipo = "no es crítico (convergencia aproximada)"
    if frontera:
        tipo = "extremo en la frontera de β (" + ("0°" if b < 0.05 else "90°") + ")"
    return dict(beta=round(b, 2), gamma=round(g, 2), R=float(e["R"]), D=D, tipo=tipo,
                Rbb=float(e["Rbb"] * DEG ** 2), Rgg=float(e["Rgg"] * DEG ** 2), Rbg=float(e["Rbg"] * DEG ** 2))


def optimo_analitico(S, rho, completo=True):
    """Solo para UNA muestra: x* = atan2(cos α, sen α + K), y* = γs."""
    if S.N != 1 or S.dni[0] <= 0 or not S.dia[0]:
        return None
    K = (S.dif[0] - rho * S.ghi[0]) / (2 * S.dni[0]) if completo else 0.0
    x = np.degrees(np.arctan2(S.ca[0], S.sa[0] + K))
    return dict(K=float(K), beta=float(x), gamma=float(np.degrees(S.az[0])), cond=bool(S.sa[0] + K > 0))


# ---------- simulación completa ----------
def simular(p):
    lat = float(p["lat"]); rho = float(p.get("albedo", 0.2))
    completo = p.get("modelo", "completo") == "completo"
    beta_u = float(p["beta"]); gamma_u = float(p["gamma"]); phi = float(p.get("phi", 0))
    regs = p["registros"]
    S = Muestras(lat, regs)
    periodo = p.get("modo") == "periodo"
    if S.N == 0:
        return dict(error="No hay datos de radiación para calcular.")
    if not S.dia.any():
        return dict(error="El Sol está bajo el horizonte en los datos dados (altura solar ≤ 0°).")
    esc = 1.0 / 1000.0 if periodo else 1.0
    unidad = "kWh/m²" if periodo else "W/m²"
    etiqueta = "E (energía acumulada)" if periodo else "R (irradiancia)"
    ev = evaluar(S, beta_u * DEG, gamma_u * DEG, rho, completo)
    D_u, tipo_u = clasificar(ev)

    # máximos y mínimos numéricos
    maxs = [punto_info(S, rho, completo, q["beta"], q["gamma"]) for q in optimizar(S, rho, completo, -1.0)]
    maxs = [m for m in maxs if m["tipo"] == "máximo local"]
    maxs.sort(key=lambda q: -q["R"])
    if not maxs:
        return dict(error="No se encontró un máximo interior (probablemente no hay radiación directa).")
    opt = maxs[0]
    ana = optimo_analitico(S, rho, completo)

    # derivadas por grado en el panel del usuario
    Rb, Rg = ev["Rb"] * DEG * esc, ev["Rg"] * DEG * esc
    grad = float(np.hypot(Rb, Rg))
    phi_best = float(np.degrees(np.arctan2(Rg, Rb))) if grad > 1e-12 else 0.0
    Du = derivada_direccional(ev, phi) * esc

    # curvas
    betas = np.arange(0, 91, 1.0); gams = np.arange(-180, 181, 3.0)
    c_beta_opt = [solo_R(S, b * DEG, opt["gamma"] * DEG, rho, completo) * esc for b in betas]
    c_beta_usr = [solo_R(S, b * DEG, gamma_u * DEG, rho, completo) * esc for b in betas]
    c_gam_opt = [solo_R(S, opt["beta"] * DEG, g * DEG, rho, completo) * esc for g in gams]
    c_gam_usr = [solo_R(S, beta_u * DEG, g * DEG, rho, completo) * esc for g in gams]
    gb = np.arange(0, 91, 3.0); gg = np.arange(-180, 181, 6.0)
    malla = [[solo_R(S, b * DEG, g * DEG, rho, completo) * esc for g in gg] for b in gb]

    # mínimo global (la función no es suave donde cos θ = 0, por eso se busca en malla)
    z = np.array(malla); ib_, ig_ = np.unravel_index(np.argmin(z), z.shape)
    bm, gm = float(gb[ib_]), float(gg[ig_])
    e_m = evaluar(S, bm * DEG, gm * DEG, rho, completo)
    sin_directa = e_m["directa"] <= 1e-9
    mn = dict(beta=bm, gamma=gm, R=float(z[ib_, ig_] / esc),
              tipo=("mínimo global: el Sol no ilumina la cara frontal (cos θ ≤ 0), solo llega radiación difusa y reflejada"
                    if sin_directa else "mínimo global (búsqueda en malla)"))
    mins = [mn]

    # comparación de posiciones
    Rmax = opt["R"] * esc
    pos = [("Panel del usuario", beta_u, gamma_u), ("Óptimo calculado", opt["beta"], opt["gamma"]),
           ("Horizontal (β = 0°)", 0, 0), ("Sur, β = latitud", abs(lat), 0), ("Sur, β = 15°", 15, 0),
           ("Sur, vertical (β = 90°)", 90, 0), ("Este, β = latitud", abs(lat), -90),
           ("Oeste, β = latitud", abs(lat), 90), ("Norte, β = latitud", abs(lat), 180)]
    comp = []
    for nombre, b, g in pos:
        r = solo_R(S, b * DEG, g * DEG, rho, completo) * esc
        comp.append(dict(nombre=nombre, beta=round(b, 1), gamma=round(g, 1), R=r,
                         pct=100 * r / Rmax if Rmax > 0 else 0))

    # explicación paso a paso
    f2 = lambda v: f"{v:.2f}"
    pasos = []
    if not periodo:
        i = 0
        cz = S.sa[0] * np.cos(beta_u * DEG) + S.ca[0] * np.sin(beta_u * DEG) * np.cos(S.az[0] - gamma_u * DEG)
        pasos += [f"1) Posición del Sol: α = {f2(np.degrees(S.alt[0]))}°, γs = {f2(np.degrees(S.az[0]))}° (día {int(S.n[0])}, t = {S.t[0]:.2f} h).",
                  f"2) Ángulo de incidencia: cos θ = sen α cos β + cos α sen β cos(γs − γ) = {cz:.4f}  →  θ = {f2(np.degrees(np.arccos(np.clip(cz,-1,1))))}°.",
                  f"3) Radiación en el panel: R = DNI·máx(0, cos θ) + DIF·(1+cos β)/2 + ρ·GHI·(1−cos β)/2 = "
                  f"{ev['directa']:.1f} + {ev['difusa']:.1f} + {ev['reflejada']:.1f} = {ev['R']:.1f} W/m²." if completo else
                  f"3) Radiación en el panel (modelo simplificado): Rp = DNI·máx(0, cos θ) = {ev['R']:.1f} W/m²."]
        pasos += [f"4) Primeras derivadas (por grado): ∂R/∂β = {Rb:.3f}, ∂R/∂γ = {Rg:.3f}  W/m² por grado.",
                  f"5) Segundas derivadas (por grado²): Rββ = {ev['Rbb']*DEG**2:.4f}, Rγγ = {ev['Rgg']*DEG**2:.4f}, Rβγ = {ev['Rbg']*DEG**2:.4f}  →  D = Rββ·Rγγ − Rβγ² = {D_u*DEG**4:.6f}  →  {tipo_u} en tu posición.",
                  f"6) Derivada direccional: D_u R = ∂R/∂β cos φ + ∂R/∂γ sen φ = {Du:.3f} W/m² por grado (φ = {phi:.0f}°). Dirección de máximo ascenso: φ* = {phi_best:.1f}° con |∇R| = {grad:.3f}."]
        if ana:
            pasos += [f"7) Óptimo analítico: γ* = γs = {f2(ana['gamma'])}°, β* = arctan[cos α/(sen α + K)] = {f2(ana['beta'])}° con K = (DIF − ρ·GHI)/(2·DNI) = {ana['K']:.4f}.",
                      f"8) Óptimo numérico (SciPy, L-BFGS-B): β* = {opt['beta']:.2f}°, γ* = {opt['gamma']:.2f}°. Diferencia con el analítico: Δβ = {abs(opt['beta']-ana['beta']):.3f}°."]
    else:
        pasos += [f"1) Se usan {S.N} horas de datos ({S.dia.sum()} con Sol sobre el horizonte).",
                  f"2) Para cada hora: α y γs desde φ, δ(n) y ω; luego R = DNI·máx(0,cos θ) + difusa + reflejada. E(β, γ) = Σ R·Δt, con Δt = 1 h.",
                  f"3) Gradiente acumulado en tu panel: ∂E/∂β = {Rb:.4f}, ∂E/∂γ = {Rg:.4f} kWh/m² por grado.",
                  f"4) Hessiana en tu panel (por grado²): Eββ = {ev['Rbb']*DEG**2*esc:.6f}, Eγγ = {ev['Rgg']*DEG**2*esc:.6f}, Eβγ = {ev['Rbg']*DEG**2*esc:.6f}  →  {tipo_u}.",
                  f"5) Derivada direccional D_u E = {Du:.5f} kWh/m² por grado (φ = {phi:.0f}°). Mejor dirección de ajuste φ* = {phi_best:.1f}°.",
                  f"6) Optimización multi-arranque (32 puntos iniciales, L-BFGS-B con cotas 0° ≤ β ≤ 90°, −180° ≤ γ ≤ 180°): máximo en β* = {opt['beta']:.2f}°, γ* = {opt['gamma']:.2f}°, E = {opt['R']*esc:.2f} kWh/m²."]
    # recomendación
    def rumbo(g):
        g = _lim(g)
        for lim, nom in [(22.5, "sur"), (67.5, "sureste" if g < 0 else "suroeste"), (112.5, "este" if g < 0 else "oeste"),
                         (157.5, "noreste" if g < 0 else "noroeste")]:
            if abs(g) <= lim:
                return nom
        return "norte"
    mejora = 100 * (Rmax / (ev["R"] * esc) - 1) if ev["R"] > 0 else None
    rec = (f"Coloca el panel con inclinación β ≈ {opt['beta']:.1f}° y orientado hacia el {rumbo(opt['gamma'])} (γ ≈ {opt['gamma']:.1f}°). "
           f"Con los datos usados recibiría {Rmax:.2f} {unidad}")
    rec += f", {mejora:.1f} % más que tu posición actual." if mejora is not None and mejora > 0.05 else ", y tu posición actual ya es prácticamente la óptima."
    if periodo:
        rec += " Es un valor de compromiso para un panel fijo durante todo el periodo analizado."
    else:
        rec += " Es el óptimo de ese instante; un panel fijo debe optimizarse con el periodo completo."
    return dict(unidad=unidad, etiqueta=etiqueta, periodo=periodo, N=int(S.N),
                sol=dict(alt=float(np.degrees(S.alt[0])), az=float(np.degrees(S.az[0]))) if not periodo else None,
                usuario=dict(R=float(ev["R"] * esc), directa=float(ev["directa"] * esc), difusa=float(ev["difusa"] * esc),
                             reflejada=float(ev["reflejada"] * esc), Rb=Rb, Rg=Rg, grad=grad, Du=Du, phi_best=phi_best,
                             D=float(D_u * DEG ** 4), tipo=tipo_u),
                optimo=dict(opt, R=opt["R"] * esc), minimo=dict(mn, R=mn["R"] * esc),
                maximos=[dict(m, R=m["R"] * esc) for m in maxs], minimos=[dict(m, R=m["R"] * esc) for m in mins],
                analitico=ana, curvas=dict(betas=betas.tolist(), gams=gams.tolist(), beta_opt=c_beta_opt, beta_usr=c_beta_usr,
                                           gam_opt=c_gam_opt, gam_usr=c_gam_usr),
                malla=dict(b=gb.tolist(), g=gg.tolist(), z=malla), comparacion=comp, pasos=pasos, recomendacion=rec)
