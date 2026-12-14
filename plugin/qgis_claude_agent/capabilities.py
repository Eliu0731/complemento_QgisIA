"""Capacidades de los modelos (heuristicas + ajuste manual del usuario).

Ningun proveedor expone de forma uniforme si un modelo acepta imagenes, asi que
se deduce del id y el usuario puede forzarlo en Ajustes.
"""
import re

_VISION_PATTERNS = {
    "anthropic": r"claude",
    "gemini": r"gemini",
    "openai": r"^(gpt-4o|gpt-4\.1|gpt-4\.5|gpt-5|chatgpt-4o|o1|o3|o4)",
    "qwen": r"(vl|omni|qvq)",
    "groq": r"(llama-4|llava|vision|scout|maverick)",
    # Meta Muse (Ember/Spark/Wonder): entrada nativa de texto, imagen, video, audio y PDF.
    "meta": r"muse",
    "openrouter": r"(vision|vl|gpt-4o|gpt-4\.1|gpt-5|claude|gemini|llama-4|pixtral|gemma-3|qwen.*vl|grok-4|muse)",
    "ollama": r"(llava|vision|\bvl\b|-vl|vl:|gemma3|minicpm-v|bakllava|moondream|llama4|qwen2\.5vl|qwen3-vl)",
    # DeepSeek: desde V4.1 Flash (sep. 2026) el id "deepseek-flash" acepta imagenes (hoy sirve
    # V4.1-Flash-1214). Los ids antiguos "deepseek-v4-flash" y "...-vision-exp" estan retirados y
    # DeepSeek los redirige al mismo modelo, asi que tambien cuentan. "deepseek-v4-pro" y
    # "deepseek-chat" se tratan como solo texto (se puede forzar en Ajustes).
    "deepseek": r"(deepseek-flash|v4-flash|v4\.1|vision)",
    "custom": r"$^",
}


def supports_vision(provider_id, model, override=None):
    """override: True/False si el usuario lo fijo en Ajustes; None = decidir por heuristica."""
    if override is not None:
        return bool(override)
    pattern = _VISION_PATTERNS.get(provider_id, r"$^")
    return bool(re.search(pattern, (model or "").lower()))


def supports_native_pdf(provider_kind):
    """Solo la API de Anthropic acepta bloques 'document' PDF nativos."""
    return provider_kind == "anthropic"
