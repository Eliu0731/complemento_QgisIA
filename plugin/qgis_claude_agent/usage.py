"""Contabilidad de tokens y coste estimado (logica pura, sin dependencias de QGIS).

Las tarifas NO vienen incluidas: cambian a menudo y varian por modelo. El usuario
las introduce en Ajustes (USD por millon de tokens). Sin tarifas solo se
muestran tokens. Para Anthropic se aplican los multiplicadores publicados de
cache (lectura 0.1x, escritura 1.25x); en los demas proveedores el coste es una
cota superior porque no se descuenta la cache.
"""

CACHE_READ_FACTOR = 0.10
CACHE_WRITE_FACTOR = 1.25


class UsageTracker:
    def __init__(self):
        self.reset()

    def reset(self):
        self.fresh_in = 0
        self.cache_read = 0
        self.cache_write = 0
        self.out = 0
        self.last_prompt = 0  # tamano del ultimo prompt completo enviado
        self.requests = 0
        self.estimated = False

    def add(self, usage, estimate_in=0, estimate_out=0):
        """usage: dict en formato Anthropic. Si viene vacio, usa estimaciones por longitud."""
        usage = usage or {}
        fresh = usage.get("input_tokens", 0)
        read = usage.get("cache_read_input_tokens", 0)
        write = usage.get("cache_creation_input_tokens", 0)
        out = usage.get("output_tokens", 0)
        if not (fresh or read or write or out):
            fresh, out = estimate_in, estimate_out
            self.estimated = True
        self.fresh_in += fresh
        self.cache_read += read
        self.cache_write += write
        self.out += out
        self.last_prompt = fresh + read + write
        self.requests += 1

    @property
    def total_in(self):
        return self.fresh_in + self.cache_read + self.cache_write

    def cost(self, price_in, price_out):
        """USD estimados o None si no hay tarifas. Precios por millon de tokens."""
        if not price_in and not price_out:
            return None
        pin, pout = price_in or 0.0, price_out or 0.0
        total = (
            self.fresh_in * pin
            + self.cache_read * pin * CACHE_READ_FACTOR
            + self.cache_write * pin * CACHE_WRITE_FACTOR
            + self.out * pout
        ) / 1_000_000
        return total

    def label(self, price_in=0.0, price_out=0.0):
        mark = "~" if self.estimated else ""
        text = f"Tokens {mark}{_k(self.total_in)} entrada / {mark}{_k(self.out)} salida"
        cost = self.cost(price_in, price_out)
        if cost is not None:
            text += f"  |  ~${cost:,.4f}"
        return text


def _k(n):
    return f"{n/1000:.1f}k" if n >= 10000 else f"{n:,}"


def estimate_tokens(obj):
    """Estimacion burda (~4 caracteres por token) para proveedores que no informan uso."""
    import json

    try:
        return len(json.dumps(obj, ensure_ascii=False, default=str)) // 4
    except Exception:
        return 0


def budget_exceeded(tracker, price_in, price_out, max_usd, max_tokens):
    """Devuelve un texto con el motivo si se supero el presupuesto, o ''."""
    if max_tokens and (tracker.total_in + tracker.out) >= max_tokens:
        return f"limite de {max_tokens:,} tokens alcanzado"
    if max_usd:
        cost = tracker.cost(price_in, price_out)
        if cost is not None and cost >= max_usd:
            return f"limite de ${max_usd:,.2f} alcanzado (estimado ${cost:,.4f})"
    return ""
