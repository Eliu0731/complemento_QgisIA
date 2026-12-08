"""Comparacion de modelos meteorologicos de Open-Meteo sobre un AREA (sin dependencias de QGIS).

Tres acciones:
  forecast  prevision de los proximos dias por modelo en una rejilla de puntos (media del area, consenso, dispersion).
            Guarda una instantanea para poder verificarla despues.
  verify    compara las instantaneas guardadas con el dato "real" (reanalisis ERA5) cuando ya existe.
  hindcast  verificacion inmediata de un periodo pasado: previsiones archivadas de cada modelo frente a ERA5.
El dato "real" es un reanalisis en malla, NO una estacion.
"""
import datetime
import glob
import hashlib
import json
import math
import os
import re
from xml.sax.saxutils import escape

from . import geodata

HIST_FORECAST = "https://historical-forecast-api.open-meteo.com/v1/forecast"
MM_DAILY = ["precipitation_sum", "temperature_2m_mean"]
MM_MAX_POINTS = 64
MM_MAX_MODELS = 8
ERA5_DELAY_DAYS = 6          # ERA5 se publica con ~5 dias de retraso
HINDCAST_MAX_DAYS = 31
HINDCAST_MIN_DATE = datetime.date(2021, 3, 23)   # primer modelo archivado (GFS)

MODEL_LABELS = {
    "ecmwf_ifs025": "ECMWF IFS",
    "ecmwf_aifs025_single": "ECMWF AIFS (IA)",
    "gfs_seamless": "NOAA GFS",
    "icon_seamless": "DWD ICON",
    "gem_seamless": "Canada GEM",
    "meteofrance_seamless": "Meteo-France",
    "ukmo_seamless": "UK Met Office",
    "jma_seamless": "JMA (Japon)",
}
DEFAULT_MODELS = ["ecmwf_ifs025", "ecmwf_aifs025_single", "gfs_seamless", "icon_seamless", "gem_seamless", "meteofrance_seamless"]
REFERENCES = ("era5", "era5_land", "best_match")
PALETTE = ["#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#7F7F7F", "#8E44AD"]
_MODEL_RE = re.compile(r"^[a-z0-9_]{3,40}$")


def label(model):
    return MODEL_LABELS.get(model, model)


def short(model):
    return re.sub(r"_(seamless|single|global)$", "", model)[:12]


# ------------------------------------------------------------------ validacion
def mm_plan(args, today=None):
    """Valida los argumentos de weather_models. Devuelve el plan (accion, puntos, modelos, fechas)."""
    today = today or datetime.date.today()
    action = str(args.get("action") or "forecast").lower()
    if action not in ("forecast", "verify", "hindcast"):
        raise geodata.WeatherError("action debe ser 'forecast', 'verify' o 'hindcast'.")
    locs = geodata.weather_locations(args)
    if len(locs) > MM_MAX_POINTS:
        raise geodata.WeatherError(f"Demasiados puntos ({len(locs)}): el maximo es {MM_MAX_POINTS} (se pide una vez por modelo). Reduce el grid.")
    models = args.get("models") or DEFAULT_MODELS
    if not isinstance(models, list) or not models:
        raise geodata.WeatherError("'models' debe ser una lista de identificadores de modelo.")
    models = list(dict.fromkeys(str(m).strip().lower() for m in models))
    bad = [m for m in models if not _MODEL_RE.match(m)]
    if bad:
        raise geodata.WeatherError(f"Identificadores de modelo no validos: {', '.join(bad)}.")
    if len(models) > MM_MAX_MODELS:
        raise geodata.WeatherError(f"Maximo {MM_MAX_MODELS} modelos por consulta.")
    ref = str(args.get("reference") or "era5").lower()
    if ref not in REFERENCES:
        raise geodata.WeatherError(f"reference debe ser una de: {', '.join(REFERENCES)}.")
    plan = {"action": action, "locs": locs, "models": models, "reference": ref, "today": today}
    if action == "forecast":
        try:
            days, past = int(args.get("forecast_days") or 5), int(args.get("past_days") or 0)
        except (TypeError, ValueError):
            raise geodata.WeatherError("forecast_days y past_days deben ser enteros.")
        if not 1 <= days <= 16:
            raise geodata.WeatherError("forecast_days debe estar entre 1 y 16 (por defecto 5).")
        if not 0 <= past <= 7:
            raise geodata.WeatherError("past_days debe estar entre 0 y 7.")
        plan.update(days=days, past=past)
    elif action == "hindcast":
        if not (args.get("start_date") and args.get("end_date")):
            raise geodata.WeatherError("hindcast necesita start_date y end_date (AAAA-MM-DD).")
        d0, d1 = geodata._wdate(args["start_date"], "start_date"), geodata._wdate(args["end_date"], "end_date")
        if d1 < d0:
            raise geodata.WeatherError("end_date no puede ser anterior a start_date.")
        if d0 < HINDCAST_MIN_DATE:
            raise geodata.WeatherError(f"Las previsiones archivadas empiezan en {HINDCAST_MIN_DATE.isoformat()} (y cada modelo desde su propia fecha).")
        if d1 > today - datetime.timedelta(days=ERA5_DELAY_DAYS):
            raise geodata.WeatherError(f"end_date debe ser anterior a {(today - datetime.timedelta(days=ERA5_DELAY_DAYS)).isoformat()}: el dato real (ERA5) se publica con ~5 dias de retraso.")
        if (d1 - d0).days + 1 > HINDCAST_MAX_DAYS:
            raise geodata.WeatherError(f"El periodo maximo es {HINDCAST_MAX_DAYS} dias por consulta.")
        plan.update(start=d0, end=d1)
    return plan


def mm_request(plan, model):
    """(url, params) de un modelo. Una peticion por modelo: si uno no existe, los demas siguen."""
    lat = ",".join(str(p["lat"]) for p in plan["locs"])
    lon = ",".join(str(p["lon"]) for p in plan["locs"])
    params = {"latitude": lat, "longitude": lon, "daily": ",".join(MM_DAILY), "models": model, "timezone": "auto"}
    if plan["action"] == "hindcast":
        params.update(start_date=plan["start"].isoformat(), end_date=plan["end"].isoformat())
        return HIST_FORECAST, params
    params["forecast_days"] = str(plan["days"])
    if plan["past"]:
        params["past_days"] = str(plan["past"])
    return geodata.OPENMETEO_FORECAST, params


def mm_ref_request(plan, d0, d1, model="era5"):
    """Peticion del dato real (reanalisis). model=None -> sin 'models' (best_match)."""
    params = {"latitude": ",".join(str(p["lat"]) for p in plan["locs"]), "longitude": ",".join(str(p["lon"]) for p in plan["locs"]),
              "daily": ",".join(MM_DAILY), "start_date": d0.isoformat(), "end_date": d1.isoformat(), "timezone": "auto"}
    if model and model != "best_match":
        params["models"] = model
    return geodata.OPENMETEO_ARCHIVE, params


# ------------------------------------------------------------------ lectura de respuestas
def _col(series, var, model):
    for key in (var, f"{var}_{model}"):
        if key in series:
            return series[key]
    for key in series:
        if key.startswith(var + "_"):
            return series[key]
    return None


def mm_parse(data, locs, model):
    """Respuesta de Open-Meteo -> {'time': [...], 'pr': [[por punto]], 'tm': [[por punto]]}."""
    items = data if isinstance(data, list) else [data]
    if isinstance(data, dict) and data.get("error"):
        raise geodata.WeatherError(str(data.get("reason") or data)[:200])
    if len(items) != len(locs):
        raise geodata.WeatherError(f"Open-Meteo devolvio {len(items)} resultados para {len(locs)} puntos.")
    out = {"time": None, "pr": [], "tm": []}
    for item in items:
        if not isinstance(item, dict):
            raise geodata.WeatherError("Respuesta inesperada de Open-Meteo.")
        series = item.get("daily") or {}
        times = series.get("time") or []
        pr, tm = _col(series, "precipitation_sum", model), _col(series, "temperature_2m_mean", model)
        if not times or pr is None or tm is None:
            raise geodata.WeatherError("sin datos para el periodo pedido")
        if out["time"] is None:
            out["time"] = list(times)
        elif list(times) != out["time"]:
            raise geodata.WeatherError("los puntos devolvieron fechas distintas")
        out["pr"].append(list(pr))
        out["tm"].append(list(tm))
    if all(v is None for col in out["pr"] + out["tm"] for v in col):
        raise geodata.WeatherError("el modelo no tiene datos en esta zona o periodo")
    return out


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and not math.isnan(v)


def mean_over_points(cols):
    """cols: lista (por punto) de listas (por dia). Media del area por dia, ignorando nulos."""
    n = len(cols[0]) if cols else 0
    res = []
    for i in range(n):
        vals = [c[i] for c in cols if i < len(c) and _num(c[i])]
        res.append(round(sum(vals) / len(vals), 3) if vals else None)
    return res


def consensus(per_model):
    """Media y rango entre modelos por dia. per_model: {modelo: [valores]}."""
    series = list(per_model.values())
    n = max((len(s) for s in series), default=0)
    mean, spread = [], []
    for i in range(n):
        vals = [s[i] for s in series if i < len(s) and _num(s[i])]
        mean.append(round(sum(vals) / len(vals), 3) if vals else None)
        spread.append(round(max(vals) - min(vals), 3) if len(vals) > 1 else None)
    return mean, spread


def summarize(models_data):
    """{modelo: serie} -> resumen por modelo, consenso y dispersion (area-media diaria)."""
    first = next(iter(models_data.values()))
    times = first["time"]
    pr = {m: mean_over_points(d["pr"]) for m, d in models_data.items()}
    tm = {m: mean_over_points(d["tm"]) for m, d in models_data.items()}
    pr_mean, pr_spread = consensus(pr)
    tm_mean, tm_spread = consensus(tm)
    totals = {m: round(sum(v for v in s if _num(v)), 2) for m, s in pr.items()}
    tmean = {m: (round(sum(v for v in s if _num(v)) / max(1, sum(1 for v in s if _num(v))), 2)) for m, s in tm.items()}
    return {"time": times, "pr": pr, "tm": tm, "pr_mean": pr_mean, "tm_mean": tm_mean, "pr_spread": pr_spread, "tm_spread": tm_spread,
            "pr_total": totals, "tm_avg": tmean}


def point_features(locs, models_data):
    """Puntos con total de lluvia y temperatura media por modelo, consenso y rango (mapa de incertidumbre)."""
    feats = []
    for i, loc in enumerate(locs):
        props = {"nombre": loc["name"]}
        ps, ts = [], []
        for m, d in models_data.items():
            vals = [v for v in d["pr"][i] if _num(v)]
            tv = [v for v in d["tm"][i] if _num(v)]
            p = round(sum(vals), 2) if vals else None
            t = round(sum(tv) / len(tv), 2) if tv else None
            props["p_" + short(m)], props["t_" + short(m)] = p, t
            if p is not None:
                ps.append(p)
            if t is not None:
                ts.append(t)
        props["p_media"] = round(sum(ps) / len(ps), 2) if ps else None
        props["p_rango"] = round(max(ps) - min(ps), 2) if len(ps) > 1 else None
        props["t_media"] = round(sum(ts) / len(ts), 2) if ts else None
        props["t_rango"] = round(max(ts) - min(ts), 2) if len(ts) > 1 else None
        feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [loc["lon"], loc["lat"]]}, "properties": props})
    return feats


# ------------------------------------------------------------------ instantaneas y verificacion
def loc_hash(locs):
    raw = ";".join(f"{p['lat']:.4f},{p['lon']:.4f}" for p in locs)
    return hashlib.sha1(raw.encode()).hexdigest()[:10]


def save_snapshot(folder, plan, models_data, issued):
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"prevision_{issued.isoformat()}_{loc_hash(plan['locs'])}.json")
    snap = {"version": 1, "issued": issued.isoformat(), "locs": [{"lat": p["lat"], "lon": p["lon"]} for p in plan["locs"]],
            "models": {m: {"time": d["time"], "pr": d["pr"], "tm": d["tm"]} for m, d in models_data.items()}}
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(snap, fh)
    return path


def load_snapshots(folder, locs):
    """Instantaneas guardadas para esta misma rejilla de puntos (ordenadas por fecha de emision)."""
    want, out = loc_hash(locs), []
    for path in sorted(glob.glob(os.path.join(folder, f"prevision_*_{want}.json"))):
        try:
            with open(path, encoding="utf-8") as fh:
                snap = json.load(fh)
            datetime.date.fromisoformat(snap["issued"])
            if snap.get("version") == 1 and isinstance(snap.get("models"), dict):
                out.append(snap)
        except (OSError, ValueError, KeyError):
            continue
    return out


def verifiable_range(snaps, today):
    """(primer dia, ultimo dia, n instantaneas utiles) con dato real disponible; o None."""
    cutoff = today - datetime.timedelta(days=ERA5_DELAY_DAYS)
    days = []
    for snap in snaps:
        issued = datetime.date.fromisoformat(snap["issued"])
        for d in {t for m in snap["models"].values() for t in m["time"]}:
            day = datetime.date.fromisoformat(d)
            if issued <= day <= cutoff:
                days.append(day)
    return (min(days), max(days)) if days else None


def next_verifiable(snaps, today):
    """Fecha en que podra verificarse la primera prevision guardada (dia de emision + 6 dias)."""
    if not snaps:
        return None
    first = min(datetime.date.fromisoformat(s["issued"]) for s in snaps)
    return max(first + datetime.timedelta(days=ERA5_DELAY_DAYS), today + datetime.timedelta(days=1))


def pairs_from_snapshots(snaps, obs, today):
    """{(modelo, adelanto_dias): {'pr': [(prev, real)], 'tm': [...]}} con adelanto = dia previsto - dia de emision."""
    cutoff = today - datetime.timedelta(days=ERA5_DELAY_DAYS)
    out = {}
    for snap in snaps:
        issued = datetime.date.fromisoformat(snap["issued"])
        for model, d in snap["models"].items():
            for k, t in enumerate(d["time"]):
                day = datetime.date.fromisoformat(t)
                lead = (day - issued).days
                if lead < 0 or day > cutoff or t not in obs["idx"]:
                    continue
                j = obs["idx"][t]
                slot = out.setdefault((model, lead), {"pr": [], "tm": []})
                for var in ("pr", "tm"):
                    for i in range(len(d[var])):
                        f, o = d[var][i][k], obs[var][i][j]
                        if _num(f) and _num(o):
                            slot[var].append((f, o))
    return out


def pairs_from_series(models_data, obs):
    """Verificacion inmediata (sin adelanto): {(modelo, None): {...}}."""
    out = {}
    for model, d in models_data.items():
        slot = {"pr": [], "tm": []}
        for k, t in enumerate(d["time"]):
            j = obs["idx"].get(t)
            if j is None:
                continue
            for var in ("pr", "tm"):
                for i in range(len(d[var])):
                    f, o = d[var][i][k], obs[var][i][j]
                    if _num(f) and _num(o):
                        slot[var].append((f, o))
        out[(model, None)] = slot
    return out


def index_obs(parsed):
    parsed["idx"] = {t: i for i, t in enumerate(parsed["time"])}
    return parsed


def metrics(pairs, rain=False):
    """Sesgo, MAE, RMSE, correlacion (y acierto de lluvia / cociente de totales si rain)."""
    n = len(pairs)
    if n == 0:
        return None
    err = [f - o for f, o in pairs]
    bias = sum(err) / n
    mae = sum(abs(e) for e in err) / n
    rmse = math.sqrt(sum(e * e for e in err) / n)
    mf, mo = sum(f for f, _ in pairs) / n, sum(o for _, o in pairs) / n
    sf = math.sqrt(sum((f - mf) ** 2 for f, _ in pairs))
    so = math.sqrt(sum((o - mo) ** 2 for _, o in pairs))
    r = sum((f - mf) * (o - mo) for f, o in pairs) / (sf * so) if sf > 0 and so > 0 else None
    res = {"n": n, "sesgo": round(bias, 2), "mae": round(mae, 2), "rmse": round(rmse, 2), "r": None if r is None else round(r, 2)}
    if rain:
        res["acierto_lluvia_pct"] = round(100.0 * sum(1 for f, o in pairs if (f >= 1.0) == (o >= 1.0)) / n, 1)
        so_tot = sum(o for _, o in pairs)
        res["total_prev_sobre_real"] = round(sum(f for f, _ in pairs) / so_tot, 2) if so_tot > 0 else None
    return res


def score_table(pairs_by_key):
    """Metricas por modelo y adelanto, y clasificacion (media de los puestos en RMSE de lluvia y temperatura)."""
    rows = []
    for (model, lead), slot in sorted(pairs_by_key.items(), key=lambda kv: (kv[0][0], -1 if kv[0][1] is None else kv[0][1])):
        mp, mt = metrics(slot["pr"], rain=True), metrics(slot["tm"])
        if mp or mt:
            rows.append({"modelo": model, "adelanto_dias": lead, "lluvia": mp, "temperatura": mt})
    return rows


def ranking(pairs_by_key):
    """Clasificacion global por modelo con todos los adelantos juntos."""
    merged = {}
    for (model, _lead), slot in pairs_by_key.items():
        m = merged.setdefault(model, {"pr": [], "tm": []})
        m["pr"].extend(slot["pr"])
        m["tm"].extend(slot["tm"])
    stats = {m: (metrics(s["pr"], rain=True), metrics(s["tm"])) for m, s in merged.items()}
    stats = {m: v for m, v in stats.items() if v[0] and v[1]}
    if not stats:
        return []

    def rank_of(idx):
        order = sorted(stats, key=lambda m: stats[m][idx]["rmse"])
        return {m: i + 1 for i, m in enumerate(order)}

    rp, rt = rank_of(0), rank_of(1)
    out = [{"modelo": m, "puesto_lluvia": rp[m], "puesto_temperatura": rt[m], "puntuacion": round((rp[m] + rt[m]) / 2, 1),
            "rmse_lluvia_mm": stats[m][0]["rmse"], "rmse_temp_c": stats[m][1]["rmse"], "sesgo_lluvia_mm": stats[m][0]["sesgo"], "sesgo_temp_c": stats[m][1]["sesgo"]} for m in stats]
    return sorted(out, key=lambda r: (r["puntuacion"], r["rmse_lluvia_mm"]))


# ------------------------------------------------------------------ graficos SVG (sin dependencias)
def _ticks(lo, hi, n=5):
    if hi <= lo:
        hi = lo + 1.0
    raw = (hi - lo) / n
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw)
    start = math.floor(lo / step) * step
    vals, v = [], start
    while v <= hi + step * 0.999:
        vals.append(round(v, 6))
        v += step
    return vals


def _fmt(v):
    return f"{v:g}"


def _text(x, y, s, size=12, anchor="start", weight="normal", fill="#333", rotate=None):
    tr = f' transform="rotate({rotate} {x:.1f} {y:.1f})"' if rotate is not None else ""
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" text-anchor="{anchor}" font-weight="{weight}" fill="{fill}" font-family="Segoe UI, Arial, sans-serif"{tr}>{escape(str(s))}</text>'


def _color_map(models):
    return {m: PALETTE[i % len(PALETTE)] for i, m in enumerate(models)}


def chart_series(title, subtitle, times, pr, tm, obs_pr=None, obs_tm=None, obs_label="ERA5 (dato real)"):
    """Grafico de lluvia (arriba) y temperatura (abajo) por modelo. pr/tm: {modelo: [valores por dia]}."""
    W, H, L, R = 980, 700, 74, 24
    models = list(pr)
    col = _color_map(models)
    n = len(times)
    plot_w = W - L - R
    top1, bot1, top2, bot2 = 150, 360, 430, 620
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">', f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
             _text(L, 32, title, 20, weight="bold", fill="#111"), _text(L, 54, subtitle, 12.5, fill="#555")]
    # leyenda
    x, y = L, 82
    entries = [(m, col[m], label(m), "box") for m in models]
    if obs_pr is not None:
        entries.append(("obs", "#000000", obs_label, "obs"))
    for key, c, lab, kind in entries:
        w = 28 + 7.2 * len(lab)
        if x + w > W - R:
            x, y = L, y + 22
        if kind == "obs":
            parts.append(f'<line x1="{x}" y1="{y - 4}" x2="{x + 16}" y2="{y - 4}" stroke="{c}" stroke-width="2.5" stroke-dasharray="5 3"/>')
        else:
            parts.append(f'<rect x="{x}" y="{y - 11}" width="14" height="14" rx="2" fill="{c}"/>')
        parts.append(_text(x + 20, y, lab, 12.5))
        x += w + 14

    def xcenter(i):
        return L + plot_w * (i + 0.5) / max(1, n)

    def panel(top, bot, series, obs, unit, bars, ymin=None):
        vals = [v for s in series.values() for v in s if _num(v)] + ([v for v in obs if _num(v)] if obs else [])
        lo = ymin if ymin is not None else (min(vals) if vals else 0.0)
        hi = max(vals) if vals else 1.0
        if ymin is None:
            pad = max(0.5, (hi - lo) * 0.15)
            lo, hi = lo - pad, hi + pad
        ticks = _ticks(lo, hi)
        lo, hi = ticks[0], ticks[-1]

        def ypos(v):
            return bot - (v - lo) / (hi - lo) * (bot - top)

        out = []
        for t in ticks:
            yy = ypos(t)
            out.append(f'<line x1="{L}" y1="{yy:.1f}" x2="{W - R}" y2="{yy:.1f}" stroke="#e3e3e3" stroke-width="1"/>')
            out.append(_text(L - 8, yy + 4, _fmt(t), 11.5, "end", fill="#666"))
        out.append(f'<line x1="{L}" y1="{bot}" x2="{W - R}" y2="{bot}" stroke="#888"/>')
        out.append(_text(18, (top + bot) / 2, unit, 12, "middle", fill="#444", rotate=-90))
        k = len(series)
        if bars:
            group = plot_w / max(1, n) * 0.8
            bw = group / (k + (1 if obs else 0))
            for mi, (m, s) in enumerate(series.items()):
                for i, v in enumerate(s):
                    if _num(v):
                        x0 = xcenter(i) - group / 2 + mi * bw
                        out.append(f'<rect x="{x0:.1f}" y="{ypos(v):.1f}" width="{bw * 0.92:.1f}" height="{max(0.0, bot - ypos(v)):.1f}" fill="{col[m]}"/>')
            if obs:
                for i, v in enumerate(obs):
                    if _num(v):
                        x0 = xcenter(i) - group / 2 + k * bw
                        out.append(f'<rect x="{x0:.1f}" y="{ypos(v):.1f}" width="{bw * 0.92:.1f}" height="{max(0.0, bot - ypos(v)):.1f}" fill="#222222"/>')
        else:
            for m, s in series.items():
                pts = [(xcenter(i), ypos(v)) for i, v in enumerate(s) if _num(v)]
                if pts:
                    out.append(f'<polyline fill="none" stroke="{col[m]}" stroke-width="2.2" points="{" ".join(f"{a:.1f},{b:.1f}" for a, b in pts)}"/>')
                    out.extend(f'<circle cx="{a:.1f}" cy="{b:.1f}" r="2.8" fill="{col[m]}"/>' for a, b in pts)
            if obs:
                pts = [(xcenter(i), ypos(v)) for i, v in enumerate(obs) if _num(v)]
                if pts:
                    out.append(f'<polyline fill="none" stroke="#000" stroke-width="2.6" stroke-dasharray="6 4" points="{" ".join(f"{a:.1f},{b:.1f}" for a, b in pts)}"/>')
        return out

    bars = n <= 10
    parts.append(_text(L, top1 - 14, "Lluvia diaria, media del area (mm)", 13, weight="bold", fill="#222"))
    parts.extend(panel(top1, bot1, pr, obs_pr, "mm/dia", bars, ymin=0.0) if bars else panel(top1, bot1, pr, obs_pr, "mm/dia", False, ymin=0.0))
    parts.append(_text(L, top2 - 14, "Temperatura media diaria, media del area (°C)", 13, weight="bold", fill="#222"))
    parts.extend(panel(top2, bot2, tm, obs_tm, "°C", False))
    step = max(1, math.ceil(n / 12))
    for i, t in enumerate(times):
        if i % step == 0:
            parts.append(_text(xcenter(i), bot1 + 17, t[5:], 11.5, "middle", fill="#555"))
            parts.append(_text(xcenter(i), bot2 + 18, t[5:], 11.5, "middle", fill="#555"))
    parts.append(_text(W - R, H - 12, "Datos: Open-Meteo.com (CC BY 4.0)", 10.5, "end", fill="#888"))
    parts.append("</svg>")
    return "\n".join(parts)


def chart_scores(title, subtitle, ranking_rows):
    """Barras de RMSE por modelo (lluvia y temperatura); mejor = barra mas corta."""
    W, L, R = 980, 190, 40
    rows = ranking_rows
    n = len(rows)
    H = 150 + n * 34 * 2 + 70
    col = _color_map([r["modelo"] for r in rows])
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">', f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
             _text(24, 32, title, 20, weight="bold", fill="#111"), _text(24, 54, subtitle, 12.5, fill="#555")]
    y = 100
    for key, name, unit in (("rmse_lluvia_mm", "Error de la lluvia (RMSE, mm/dia)", "mm"), ("rmse_temp_c", "Error de la temperatura (RMSE, °C)", "°C")):
        parts.append(_text(24, y, name + "  —  menos es mejor", 13, weight="bold", fill="#222"))
        y += 14
        order = sorted(rows, key=lambda r: r[key])
        top = max(r[key] for r in order) or 1.0
        for r in order:
            w = (W - L - R - 100) * r[key] / top      # deja sitio a la etiqueta de valor
            parts.append(_text(L - 10, y + 17, label(r["modelo"]), 12.5, "end"))
            parts.append(f'<rect x="{L}" y="{y}" width="{max(2.0, w):.1f}" height="22" rx="2" fill="{col[r["modelo"]]}"/>')
            parts.append(_text(L + max(2.0, w) + 8, y + 17, f"{r[key]:g} {unit}", 12.5, fill="#222"))
            y += 34
        y += 40
    parts.append(_text(W - 24, H - 12, "Dato real = reanalisis ERA5 (no estaciones). Datos: Open-Meteo.com (CC BY 4.0)", 10.5, "end", fill="#888"))
    parts.append("</svg>")
    return "\n".join(parts)


def svg_to_png(svg_path, png_path, scale=2):
    """Convierte el SVG a PNG con Qt si esta disponible (devuelve True si lo logra)."""
    try:
        from qgis.PyQt.QtCore import QByteArray
        from qgis.PyQt.QtGui import QImage, QPainter, QColor
        from qgis.PyQt.QtSvg import QSvgRenderer
        with open(svg_path, "rb") as fh:
            renderer = QSvgRenderer(QByteArray(fh.read()))
        if not renderer.isValid():
            return False
        size = renderer.defaultSize()
        img = QImage(size.width() * scale, size.height() * scale, QImage.Format_ARGB32)
        img.fill(QColor("white"))
        painter = QPainter(img)
        renderer.render(painter)
        painter.end()
        return bool(img.save(png_path))
    except Exception:
        return False
