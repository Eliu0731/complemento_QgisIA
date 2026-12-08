"""Composicion de fotogramas con Pillow (sin QGIS): panel con grafica animada, contador, leyenda, escala y norte.

El mapa lo renderiza QGIS; aqui se compone el lienzo final. Todo lo que se dibuja se hace al doble de
resolucion y se reduce (suavizado de bordes). Probable fuera de QGIS: ver tests/test_animation.py.
"""
import math

from PIL import Image, ImageDraw, ImageFont

SS = 2  # supersampling

THEMES = {
    "light": {
        "bg": (255, 255, 255), "panel": (247, 248, 250), "ink": (24, 29, 38), "muted": (108, 116, 130),
        "grid": (226, 230, 236), "cursor": (190, 196, 206), "accent": (198, 48, 36), "ghost": (214, 218, 225),
        "border": (218, 222, 229), "halo": (255, 255, 255, 215),
    },
    "dark": {
        "bg": (15, 19, 26), "panel": (22, 28, 38), "ink": (238, 241, 245), "muted": (150, 160, 174),
        "grid": (44, 53, 67), "cursor": (88, 99, 116), "accent": (255, 122, 92), "ghost": (58, 68, 84),
        "border": (50, 60, 76), "halo": (22, 28, 38, 215),
    },
}
SERIES_COLORS = [(198, 48, 36), (35, 99, 181), (46, 139, 87), (224, 150, 20), (120, 70, 170), (20, 150, 160)]

_REG = ["segoeui.ttf", "arial.ttf", "calibri.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf", "Arial.ttf", "Helvetica.ttc"]
_BOLD = ["segoeuib.ttf", "arialbd.ttf", "calibrib.ttf", "DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf", "Arial Bold.ttf", "Helvetica.ttc"]
_FONTS = {}


class LayoutError(Exception):
    pass


# ------------------------------------------------------------------ texto
def get_font(size, bold=False):
    size = max(6, int(round(size)))
    key = (size, bool(bold))
    font = _FONTS.get(key)
    if font is not None:
        return font
    for name in (_BOLD if bold else _REG):
        try:
            font = ImageFont.truetype(name, size)
            break
        except OSError:
            continue
    if font is None:
        try:
            font = ImageFont.load_default(size=size)
        except TypeError:
            font = ImageFont.load_default()
    _FONTS[key] = font
    return font


def _tw(draw, text, font):
    return draw.textlength(text, font=font)


def _text(draw, xy, text, font, fill, anchor="ls"):
    try:
        draw.text(xy, text, font=font, fill=fill, anchor=anchor)
    except ValueError:  # fuente de mapa de bits sin anclas
        draw.text(xy, text, font=font, fill=fill)


def wrap_text(draw, text, font, max_w, max_lines=3):
    words = str(text).split()
    lines, cur = [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if _tw(draw, trial, font) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        last = lines[-1]
        while last and _tw(draw, last + "...", font) > max_w:
            last = last[:-1]
        lines[-1] = last.rstrip() + "..."
    return lines


# ---------------------------------------------------------------- numeros
def auto_decimals(values):
    vals = [abs(v) for v in values if v is not None]
    if not vals:
        return 0
    if all(float(v).is_integer() for v in vals):
        return 0
    m = max(vals)
    return 0 if m >= 100 else (1 if m >= 10 else 2)


def format_value(v, decimals=0, unit=""):
    if v is None:
        return "-"
    s = f"{v:,.{int(decimals)}f}"
    return f"{s} {unit}".strip()


def compact_number(v):
    a = abs(v)
    if a >= 1e9:
        return f"{v / 1e9:g}G"
    if a >= 1e6:
        return f"{v / 1e6:g}M"
    if a >= 1e4:
        return f"{v / 1e3:g}k"
    if float(v).is_integer():
        return f"{int(v):,}"
    return f"{v:g}"


def nice_ticks(lo, hi, target=4):
    """Marcas 'redondas' (1-2-5) que cubren [lo, hi]."""
    if hi <= lo:
        hi = lo + (abs(lo) * 0.1 if lo else 1.0)
    raw = (hi - lo) / max(1, target)
    mag = 10 ** math.floor(math.log10(raw))
    step = mag
    for m in (1, 2, 2.5, 5, 10):
        step = m * mag
        if raw <= step:
            break
    first = math.floor(lo / step + 1e-9) * step
    last = math.ceil(hi / step - 1e-9) * step
    n = int(round((last - first) / step))
    return [round(first + i * step, 10) for i in range(n + 1)]


def nice_scale_length(max_meters):
    """Largo 'redondo' (1, 2, 5 x 10^k metros) que no supera max_meters."""
    if max_meters <= 0:
        return 0
    mag = 10 ** math.floor(math.log10(max_meters))
    best = mag
    for m in (1, 2, 5, 10):
        if m * mag <= max_meters:
            best = m * mag
    return best


def format_distance(m):
    return f"{m / 1000:g} km" if m >= 1000 else f"{m:g} m"


# ---------------------------------------------------------------- dibujo
def _mix(c, bg, a):
    return tuple(int(round(c[i] * a + bg[i] * (1 - a))) for i in range(3))


def _dashed(draw, p0, p1, color, width, dash, gap):
    x0, y0 = p0
    x1, y1 = p1
    length = math.hypot(x1 - x0, y1 - y0)
    if length == 0:
        return
    ux, uy = (x1 - x0) / length, (y1 - y0) / length
    pos = 0.0
    while pos < length:
        end = min(pos + dash, length)
        draw.line([(x0 + ux * pos, y0 + uy * pos), (x0 + ux * end, y0 + uy * end)], fill=color, width=width)
        pos += dash + gap


def _draw_chart(draw, box, chart, labels, idx, theme, fp, S):
    """Grafica de linea / area / barras hasta el fotograma idx. box en pixeles supersampleados."""
    x0, y0, x1, y1 = box
    series = chart["series"]
    kind = chart.get("kind", "line")
    dec = chart["decimals"]
    unit = chart.get("unit", "")
    allv = [v for s in series for v in s["values"] if v is not None]
    font = get_font(fp * S)
    if not allv or len(labels) < 1:
        _text(draw, (x0, (y0 + y1) / 2), "sin datos", font, theme["muted"])
        return
    vmin, vmax = min(allv), max(allv)
    ymin = chart.get("y_min")
    if ymin == "auto":
        ymin = vmin
    elif ymin is None:
        ymin = 0 if (vmin >= 0 and (kind in ("area", "bar") or vmin <= 0.5 * vmax)) else vmin
    ymin = min(float(ymin), vmin)
    top = vmax if vmax > ymin else ymin + 1
    ticks = nice_ticks(ymin, top + (top - ymin) * 0.04, 4)
    lo, hi = ticks[0], ticks[-1]

    tick_labels = [compact_number(t) for t in ticks]
    lw = max(_tw(draw, t, font) for t in tick_labels)
    n_ser = len(series)
    leg_rows = []
    if n_ser > 1:
        cur_row, cur_w = [], 0.0
        for j, s_ in enumerate(series):
            cv = s_["values"][max(0, min(idx, len(s_["values"]) - 1))]
            txt = f"{s_['name']}  {format_value(cv, dec, unit)}"
            ew = fp * S + _tw(draw, txt, font) + 16 * S
            if cur_row and cur_w + ew > (x1 - x0):
                leg_rows.append(cur_row)
                cur_row, cur_w = [], 0.0
            cur_row.append((j, txt, ew))
            cur_w += ew
        if cur_row:
            leg_rows.append(cur_row)
    legend_h = int(len(leg_rows) * fp * S * 1.75) + (4 * S if leg_rows else 0)
    pad = 6 * S
    px0 = x0 + lw + 10 * S
    px1 = x1 - 12 * S
    py0 = y0 + legend_h + 8 * S
    py1 = y1 - int(fp * S * 1.8)
    if px1 - px0 < 40 * S or py1 - py0 < 30 * S:
        return

    def ypos(v):
        return py1 - (v - lo) / (hi - lo) * (py1 - py0)

    n = len(labels)
    if kind == "bar":
        slot = (px1 - px0) / n
        xs = [px0 + slot * (i + 0.5) for i in range(n)]
    else:
        xs = [px0 + (px1 - px0) * (i / (n - 1) if n > 1 else 0.5) for i in range(n)]

    for t, tl in zip(ticks, tick_labels):
        y = ypos(t)
        draw.line([(px0, y), (px1, y)], fill=theme["grid"], width=max(1, S))
        _text(draw, (px0 - 8 * S, y + fp * S * 0.35), tl, font, theme["muted"], anchor="rs")

    lab_w = max(_tw(draw, str(lb), font) for lb in labels)
    k = int(max(2, min(n, 8, (px1 - px0) // (lab_w * 1.9))))
    shown = sorted({int(round(i * (n - 1) / (k - 1))) for i in range(k)}) if (k > 1 and n > 1) else [0]
    for i in shown:
        label = str(labels[i])
        wl = _tw(draw, label, font)
        x = min(max(xs[i], px0 + wl / 2 - 4 * S), px1 - wl / 2 + 8 * S)
        _text(draw, (x, py1 + fp * S * 1.35), label, font, theme["muted"], anchor="ms")

    proj = chart.get("projected_idx")
    colors = [tuple(s.get("color") or SERIES_COLORS[j % len(SERIES_COLORS)]) for j, s in enumerate(series)]
    idx = max(0, min(idx, n - 1))

    if kind != "bar" and idx < n:
        draw.line([(xs[idx], py0), (xs[idx], py1)], fill=theme["cursor"], width=max(1, S))

    for j, s in enumerate(series):
        vals = s["values"]
        col = colors[j]
        pts_all = [(xs[i], ypos(v), i) for i, v in enumerate(vals) if v is not None]
        if not pts_all:
            continue
        if chart.get("ghost", True) and kind != "bar":
            draw.line([(x, y) for x, y, _ in pts_all], fill=theme["ghost"], width=2 * S, joint="curve")
        vis = [(x, y, i) for x, y, i in pts_all if i <= idx]
        if kind == "bar":
            bw = max(2, int(slot * 0.68))
            for x, y, i in vis:
                cur = i == idx
                c = col if cur else _mix(col, theme["panel"], 0.62)
                if proj is not None and i >= proj:
                    c = _mix(col, theme["panel"], 0.45 if cur else 0.3)
                draw.rectangle([x - bw / 2, y, x + bw / 2, ypos(lo)], fill=c)
            continue
        if not vis:
            continue
        if kind == "area" and len(vis) > 1:
            base = ypos(lo)
            poly = [(vis[0][0], base)] + [(x, y) for x, y, _ in vis] + [(vis[-1][0], base)]
            draw.polygon(poly, fill=col + (58,))
        solid, dashed = [], []
        for a, b in zip(vis, vis[1:]):
            (dashed if (proj is not None and b[2] >= proj) else solid).append((a, b))
        for a, b in solid:
            draw.line([(a[0], a[1]), (b[0], b[1])], fill=col, width=3 * S)
        for a, b in dashed:
            _dashed(draw, (a[0], a[1]), (b[0], b[1]), col, 3 * S, 7 * S, 5 * S)
        if len(vis) == 1:
            draw.ellipse([vis[0][0] - 2 * S, vis[0][1] - 2 * S, vis[0][0] + 2 * S, vis[0][1] + 2 * S], fill=col)
        cx, cy, ci = vis[-1]
        if ci == idx:
            r = 5 * S
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=theme["panel"], outline=col, width=3 * S)
            if len(series) == 1:
                tag = format_value(s["values"][idx], dec, unit)
                tw = _tw(draw, tag, font)
                tx = min(max(cx, px0 + tw / 2), px1 - tw / 2)
                ty = cy - 11 * S
                if ty - fp * S < py0 - 4 * S:
                    ty = cy + 11 * S + fp * S
                draw.rounded_rectangle([tx - tw / 2 - 5 * S, ty - fp * S - 2 * S, tx + tw / 2 + 5 * S, ty + 5 * S], radius=4 * S, fill=theme["panel"] + (225,))
                _text(draw, (tx, ty), tag, get_font(fp * S, True), col, anchor="ms")

    if kind == "bar":
        s0 = series[0]["values"]
        if idx < len(s0) and s0[idx] is not None and len(series) == 1:
            tag = format_value(s0[idx], dec, unit)
            tw = _tw(draw, tag, font)
            tx = min(max(xs[idx], px0 + tw / 2), px1 - tw / 2)
            ty = max(ypos(s0[idx]) - 6 * S, py0 + fp * S)
            _text(draw, (tx, ty), tag, get_font(fp * S, True), colors[0], anchor="ms")

    for r, row in enumerate(leg_rows):
        x = x0
        yb = y0 + fp * S * (1.1 + 1.75 * r)
        for j, txt, ew in row:
            draw.ellipse([x, yb - fp * S * 0.7, x + fp * S * 0.7, yb], fill=colors[j])
            _text(draw, (x + fp * S, yb), txt, font, theme["ink"])
            x += ew


def _change_text(series, idx, dec, unit, first_label):
    vals = series["values"]
    first = next((v for v in vals if v is not None), None)
    cur = vals[idx] if idx < len(vals) else None
    if first is None or cur is None or idx == 0 or vals[0] is None and first is None:
        return ""
    if first == 0:
        return f"{'+' if cur - first >= 0 else ''}{format_value(cur - first, dec, unit)} desde {first_label}"
    pct = (cur - first) / abs(first) * 100
    return f"{'+' if pct >= 0 else ''}{pct:,.0f}% desde {first_label}"


def draw_panel(size, cfg, idx):
    """Panel (titulo, rotulo del fotograma, contador, grafica, fuente) como imagen RGB."""
    theme = THEMES[cfg.get("theme", "light")]
    w, h = size
    orient = cfg["orientation"]
    S = SS
    img = Image.new("RGB", (w * S, h * S), theme["panel"])
    draw = ImageDraw.Draw(img, "RGBA")
    labels = cfg["labels"]
    chart = cfg.get("chart")
    label = str(labels[idx])
    projected = cfg.get("projected_idx") is not None and idx >= cfg["projected_idx"]

    # unidad base de tipografia: ancho del panel (derecha) o del bloque izquierdo (abajo)
    block_w = w if orient == "right" else int(w * 0.30)
    k = 1.0
    for _ in range(6):
        U = block_w * k
        pad = U * 0.07
        f_title = get_font(U * 0.070 * S, True)
        f_sub = get_font(U * 0.043 * S)
        f_label = get_font(U * 0.150 * S, True)
        f_clabel = get_font(U * 0.042 * S)
        f_src = get_font(max(9, U * 0.032) * S)
        inner = (block_w - 2 * pad) * S
        y = pad * S
        title_lines = wrap_text(draw, cfg.get("title") or "", f_title, inner, 3) if cfg.get("title") else []
        sub_lines = wrap_text(draw, cfg.get("subtitle") or "", f_sub, inner, 3) if cfg.get("subtitle") else []
        src_lines = wrap_text(draw, cfg.get("source") or "", f_src, inner, 3) if cfg.get("source") else []
        need = pad * S
        need += len(title_lines) * U * 0.085 * S + len(sub_lines) * U * 0.055 * S + (U * 0.04 * S if (title_lines or sub_lines) else 0)
        need += U * 0.17 * S
        show_counter = chart is not None and chart.get("show_counter", True)
        if show_counter:
            need += U * 0.045 * S + U * 0.125 * S + U * 0.06 * S
        need += len(src_lines) * U * 0.042 * S + (U * 0.04 * S if src_lines else 0)
        limit = (h * S) * (0.64 if orient == "right" else 0.98)
        if chart is None or need <= limit:
            break
        k *= 0.88

    # ---- bloque de texto
    x = pad * S
    ty = pad * S
    for ln in title_lines:
        ty += U * 0.075 * S
        _text(draw, (x, ty), ln, f_title, theme["ink"])
        ty += U * 0.010 * S
    for ln in sub_lines:
        ty += U * 0.050 * S
        _text(draw, (x, ty), ln, f_sub, theme["muted"])
        ty += U * 0.005 * S
    if title_lines or sub_lines:
        ty += U * 0.04 * S
    ty += U * 0.145 * S
    _text(draw, (x, ty), label, f_label, theme["ink"])
    if projected:
        pill = "PROYECCION"
        fpill = get_font(U * 0.034 * S, True)
        wl = _tw(draw, label, f_label)
        pw = _tw(draw, pill, fpill)
        px = x + wl + U * 0.04 * S
        draw.rounded_rectangle([px, ty - U * 0.052 * S - U * 0.01 * S, px + pw + U * 0.05 * S, ty - U * 0.052 * S + U * 0.05 * S], radius=U * 0.02 * S, fill=theme["accent"] + (235,))
        _text(draw, (px + U * 0.025 * S, ty - U * 0.052 * S + U * 0.0385 * S), pill, fpill, (255, 255, 255))
    ty += U * 0.02 * S

    if show_counter:
        s0 = chart["series"][0]
        dec, unit = chart["decimals"], chart.get("unit", "")
        cl = chart.get("counter_label") or s0["name"]
        ty += U * 0.042 * S
        _text(draw, (x, ty), cl, f_clabel, theme["muted"])
        val = s0["values"][idx] if idx < len(s0["values"]) else None
        txt = format_value(val, dec, unit)
        size_px = U * 0.115 * S
        fv = get_font(size_px, True)
        while _tw(draw, txt, fv) > inner and size_px > 12 * S:
            size_px *= 0.92
            fv = get_font(size_px, True)
        ty += U * 0.012 * S + size_px
        _text(draw, (x, ty), txt, fv, theme["accent"] if len(chart["series"]) == 1 else theme["ink"])
        if chart.get("show_change", True):
            ch = _change_text(s0, idx, dec, unit, labels[0])
            if ch:
                ty += U * 0.055 * S
                _text(draw, (x, ty), ch, f_clabel, theme["muted"])
        ty += U * 0.03 * S

    # ---- pie / fuente
    sy_bottom = (h - pad) * S
    if src_lines:
        yb = sy_bottom
        for ln in reversed(src_lines):
            _text(draw, (x, yb), ln, f_src, theme["muted"])
            yb -= U * 0.042 * S
        src_top = yb
    else:
        src_top = sy_bottom

    # ---- grafica
    if chart is not None:
        fp = max(9.0, min(16.0, U * 0.038))
        if orient == "right":
            box = (pad * S, ty + U * 0.02 * S, (w - pad) * S, src_top - U * 0.02 * S)
        else:
            cx0 = block_w * S + pad * S * 0.5
            box = (cx0, pad * S, (w - pad) * S, (h - pad * 0.5) * S)
        if box[3] - box[1] > 60 * S and box[2] - box[0] > 80 * S:
            _draw_chart(draw, box, chart, labels, idx, theme, fp, S)

    out = img.resize((w, h), Image.LANCZOS)
    d2 = ImageDraw.Draw(out)
    if orient == "right":
        d2.line([(0, 0), (0, h)], fill=theme["border"], width=1)
    else:
        d2.line([(0, 0), (w, 0)], fill=theme["border"], width=1)
    return out


# ---------------------------------------------------------------- overlays
def build_overlay(map_size, cfg):
    """Capa RGBA fija (leyenda, escala, norte, fuente) del tamano del mapa; se compone sobre cada fotograma."""
    mw, mh = map_size
    S = SS
    theme = THEMES[cfg.get("theme", "light")]
    layer = Image.new("RGBA", (mw * S, mh * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer, "RGBA")
    margin = int(max(8, mw * 0.018)) * S
    fpx = max(10, min(16, mw * 0.016)) * S
    font = get_font(fpx)
    fontb = get_font(fpx, True)
    halo = theme["halo"]
    ink = theme["ink"]

    # leyenda
    leg = cfg.get("legend_img")
    if leg is not None:
        sc = float(cfg.get("legend_scale", 1.0))
        li = leg.convert("RGBA")
        li = li.resize((max(1, int(li.width * sc * S)), max(1, int(li.height * sc * S))), Image.LANCZOS)
        pos = cfg.get("legend_position", "top_left")
        x = margin if pos.endswith("left") else mw * S - margin - li.width
        y = margin if pos.startswith("top") else mh * S - margin - li.height
        layer.alpha_composite(li, (int(x), int(y)))

    # escala
    sb = cfg.get("scale_bar")
    if sb and sb.get("m_per_px", 0) > 0:
        max_px = mw * 0.22
        meters = nice_scale_length(sb["m_per_px"] * max_px)
        if meters > 0:
            bar_px = meters / sb["m_per_px"] * S
            text = format_distance(meters)
            tw = _tw(d, text, font)
            bw = max(bar_px, tw) + 16 * S
            bh = fpx * 2.6
            bx, by = margin, mh * S - margin - bh
            if cfg.get("legend_img") is not None and cfg.get("legend_position", "top_left") == "bottom_left":
                by -= (cfg["legend_img"].height * float(cfg.get("legend_scale", 1.0)) * S + 8 * S)
            d.rounded_rectangle([bx, by, bx + bw, by + bh], radius=5 * S, fill=halo)
            x0, x1 = bx + 8 * S, bx + 8 * S + bar_px
            yy = by + bh - 9 * S
            d.line([(x0, yy), (x1, yy)], fill=ink, width=3 * S)
            d.line([(x0, yy - 5 * S), (x0, yy + 1 * S)], fill=ink, width=2 * S)
            d.line([(x1, yy - 5 * S), (x1, yy + 1 * S)], fill=ink, width=2 * S)
            _text(d, (x0, yy - 9 * S), text, font, ink)

    # norte
    if cfg.get("north_arrow"):
        r = fpx * 1.5
        cx = mw * S - margin - r
        cy = margin + r * 1.25
        d.ellipse([cx - r * 1.05, cy - r * 1.3, cx + r * 1.05, cy + r * 1.3], fill=halo)
        d.polygon([(cx, cy - r * 1.0), (cx - r * 0.5, cy + r * 0.45), (cx, cy + r * 0.15)], fill=ink)
        d.polygon([(cx, cy - r * 1.0), (cx + r * 0.5, cy + r * 0.45), (cx, cy + r * 0.15)], fill=_mix(ink, (255, 255, 255), 0.45))
        _text(d, (cx, cy + r * 1.12), "N", fontb, ink, anchor="ms")

    # fuente sobre el mapa (solo sin panel)
    src = cfg.get("source_on_map")
    if src:
        f = get_font(max(9, fpx / S * 0.8) * S)
        tw = _tw(d, src, f)
        if tw < mw * S - 2 * margin:
            x = (mw * S - tw) / 2
            y = mh * S - margin * 0.6
            d.rounded_rectangle([x - 8 * S, y - f.size - 4 * S, x + tw + 8 * S, y + 6 * S], radius=4 * S, fill=halo)
            _text(d, (x, y), src, f, theme["muted"])

    return layer.resize((mw, mh), Image.LANCZOS)


class Composer:
    """Compone los fotogramas finales: mapa + overlays + panel. cfg: ver tests/test_animation.py."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.theme = THEMES[cfg.get("theme", "light")]
        self.map_size = tuple(cfg["map_size"])
        self.total = tuple(cfg["total"])
        self.panel = tuple(cfg["panel"]) if cfg.get("panel") else None
        self.overlay = build_overlay(self.map_size, cfg)
        if self.panel and cfg.get("chart") is None and not cfg.get("title"):
            raise LayoutError("El panel necesita una grafica o un titulo.")

    def compose(self, map_img, idx):
        if map_img.size != self.map_size:
            map_img = map_img.resize(self.map_size, Image.LANCZOS)
        canvas = Image.new("RGB", self.total, self.theme["bg"])
        m = map_img.convert("RGBA")
        m.alpha_composite(self.overlay)
        canvas.paste(m.convert("RGB"), (0, 0))
        if self.panel:
            px, py, pw, ph = self.panel
            canvas.paste(draw_panel((pw, ph), self.cfg, idx), (px, py))
        return canvas


def prepare_chart(chart, labels, projected_label=None):
    """Normaliza la especificacion de grafica: decimales, colores y posicion de la proyeccion."""
    if chart is None:
        return None
    out = dict(chart)
    series = out["series"]
    allv = [v for s in series for v in s["values"]]
    if out.get("decimals") is None:
        out["decimals"] = auto_decimals(allv)
    if projected_label is not None:
        lab = [str(x) for x in labels]
        out["projected_idx"] = lab.index(str(projected_label)) if str(projected_label) in lab else None
    return out
