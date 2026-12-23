"""Catalogo de proveedores de modelos.

Todos los proveedores que no son Anthropic se hablan con el dialecto
"chat/completions" de OpenAI, que DeepSeek, Gemini, Meta (Muse), Groq, OpenRouter,
Ollama y otros exponen. Los nombres de modelo cambian con frecuencia: la lista de aqui
son solo valores iniciales; el boton de refrescar del panel consulta
/models del proveedor y el campo de modelo acepta cualquier id escrito a mano.
"""

DEFAULT_PROVIDER = "anthropic"

PROVIDERS = {
    "anthropic": {
        "label": "Anthropic (Claude)",
        "kind": "anthropic",
        "base_url": "https://api.anthropic.com",
        "models": ["claude-sonnet-5-6", "claude-opus-5-6", "claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5"],
        "key_url": "https://platform.claude.com/settings/keys",
        "billing_url": "https://platform.claude.com/settings/billing",
        "env": "ANTHROPIC_API_KEY",
        "needs_key": True,
        "note": (
            "Anthropic no permite iniciar sesion con una cuenta de Claude.ai en aplicaciones de terceros; "
            "el acceso es con una API key de la Console (facturada por consumo)."
        ),
    },
    "deepseek": {
        "label": "DeepSeek",
        "kind": "openai",
        "base_url": "https://api.deepseek.com",
        "models": ["deepseek-flash", "deepseek-v4-flash", "deepseek-v4-pro", "deepseek-chat"],
        "key_url": "https://platform.deepseek.com/api_keys",
        "note": (
            "El id deepseek-flash siempre sirve la ultima version de V4.1 Flash (desde el 14-dic-2026, DeepSeek-V4.1-Flash-1214: "
            "1 M de contexto, imagenes y llamadas a herramientas en paralelo). DeepSeek no publica un id con la fecha: no hace falta cambiar nada al actualizar. "
            "Los ids antiguos deepseek-v4-flash y deepseek-v4-flash-vision-exp se redirigen a ese mismo modelo."
        ),
        "env": "DEEPSEEK_API_KEY",
        "needs_key": True,
        "stream_usage": True,
        "token_param": "max_tokens",
        # En modo thinking con herramientas, DeepSeek exige devolver reasoning_content.
        "replay_reasoning": True,
    },
    "openai": {
        "label": "OpenAI",
        "kind": "openai",
        "base_url": "https://api.openai.com/v1",
        "models": ["gpt-4.1", "gpt-4o-mini"],
        "key_url": "https://platform.openai.com/api-keys",
        "env": "OPENAI_API_KEY",
        "needs_key": True,
        "stream_usage": True,
        "token_param": "max_completion_tokens",
    },
    "gemini": {
        "label": "Google Gemini (todos los modelos)",
        "kind": "openai",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        # Ids de la documentacion de Google (nov 2026). El boton de refrescar lista los vigentes de tu cuenta.
        "models": [
            "gemini-3.8-flash",
            "gemini-4-argon",
            "gemini-3.7-flash",
            "gemini-3.6-flash",
            "gemini-3.5-flash",
            "gemini-3.5-flash-lite",
            "gemini-3.1-pro-preview",
            "gemini-3.1-flash-lite",
            "gemini-3-flash-preview",
            "gemini-2.5-pro",
            "gemini-2.5-flash",
            "gemini-2.5-flash-lite",
        ],
        "key_url": "https://aistudio.google.com/apikey",
        "env": "GEMINI_API_KEY",
        "needs_key": True,
        "token_param": "max_tokens",
        "note": "Todos los modelos Gemini de chat admiten imagenes. Los de imagen, voz, Live o video no sirven para el agente y se ocultan al refrescar.",
    },
    "qwen": {
        "label": "Qwen (Alibaba Cloud Model Studio)",
        "kind": "openai",
        "base_url": "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
        "url_presets": {
            "Singapur (internacional)": "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
            "EE. UU. (Virginia)": "https://dashscope-us.aliyuncs.com/compatible-mode/v1",
            "China (Pekin)": "https://dashscope.aliyuncs.com/compatible-mode/v1",
            "China (Hong Kong)": "https://cn-hongkong.dashscope.aliyuncs.com/compatible-mode/v1",
        },
        "models": [
            "qwen3.8-max",
            "qwen3.8-flash",
            "qwen3.7-max",
            "qwen3.7-plus",
            "qwen3.6-plus",
            "qwen3-max",
            "qwen-max",
            "qwen-plus",
            "qwen-flash",
            "qwen3-coder-plus",
            "qwen3-coder-flash",
            "qwq-plus",
            "qwen3-vl-plus",
            "qwen-vl-max",
            "qwen-vl-plus",
        ],
        "key_url": "https://www.alibabacloud.com/help/en/model-studio/",
        "env": "DASHSCOPE_API_KEY",
        "needs_key": True,
        "editable_url": True,
        "token_param": "max_tokens",
        "stream_usage": True,
        # Este servicio puede no exponer /models: se valida con una llamada minima de chat.
        "probe_model": "qwen-flash",
        "note": (
            "Cada region tiene su propia URL y sus propias claves: usa la de tu cuenta (algunas cuentas nuevas usan una URL con tu "
            "WorkspaceId; en ese caso pegala en URL base). Para imagenes elige un modelo VL (qwen3-vl-plus, qwen-vl-max...). "
            "Los modelos Qwen abiertos tambien estan en OpenRouter y en Ollama."
        ),
    },
    "meta": {
        "label": "Meta (Muse Ember / Spark)",
        "kind": "openai",
        "base_url": "https://api.meta.ai/v1",
        # Muse Ember 1.1 (dic. 2026): modelo pequeno y barato para trabajo agentico repetitivo; 1.0 sigue disponible.
        "models": ["muse-ember-1.1", "muse-ember-1.0"],
        "key_url": "https://dev.meta.ai/api-keys",
        "env": "META_API_KEY",
        "needs_key": True,
        # Meta acepta max_tokens solo como alias obsoleto de max_completion_tokens.
        "token_param": "max_completion_tokens",
        # Si /models no responde con el formato esperado, se valida con una llamada minima de chat.
        "probe_model": "muse-ember-1.1",
        "note": (
            "Meta Model API (api.meta.ai/v1, compatible con OpenAI). Muse Ember es un modelo ligero para tareas repetidas "
            "(herramientas, subtareas de codigo, extraccion) y admite imagenes. La version 1.1 es gratis hasta el 15 de diciembre "
            "de 2026 (11:59 pm hora del Pacifico); despues se factura por consumo. La clave se crea en dev.meta.ai."
        ),
    },
    "groq": {
        "label": "Groq",
        "kind": "openai",
        "base_url": "https://api.groq.com/openai/v1",
        "models": ["llama-3.3-70b-versatile", "openai/gpt-oss-120b", "openai/gpt-oss-20b"],
        "key_url": "https://console.groq.com/keys",
        "env": "GROQ_API_KEY",
        "needs_key": True,
        "stream_usage": True,
        "token_param": "max_tokens",
    },
    "openrouter": {
        "label": "OpenRouter (cientos de modelos)",
        "kind": "openai",
        "base_url": "https://openrouter.ai/api/v1",
        "models": ["openrouter/auto", "meta/muse-ember"],
        "key_url": "https://openrouter.ai/keys",
        "env": "OPENROUTER_API_KEY",
        "needs_key": True,
        "stream_usage": True,
        "token_param": "max_tokens",
    },
    "ollama": {
        "label": "Ollama (local, sin clave)",
        "kind": "openai",
        "base_url": "http://localhost:11434/v1",
        "models": ["llama3.3"],
        "key_url": "",
        "env": "",
        "needs_key": False,
        "editable_url": True,
        "token_param": "max_tokens",
        "note": "Usa un modelo local con soporte de herramientas (tool calling). Pulsa refrescar para listar los instalados.",
    },
    "custom": {
        "label": "Personalizado (URL compatible con OpenAI)",
        "kind": "openai",
        "base_url": "",
        "models": [],
        "key_url": "",
        "env": "",
        "needs_key": False,
        "editable_url": True,
        "token_param": "max_tokens",
        "note": "Cualquier servidor compatible con OpenAI chat/completions (LM Studio, vLLM, LiteLLM, Azure, etc.). La URL base termina normalmente en /v1.",
    },
}


def provider_ids():
    return list(PROVIDERS.keys())
