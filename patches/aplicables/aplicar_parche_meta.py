# -*- coding: utf-8 -*-
"""Parche para qgis_claude_agent: anade el proveedor Meta (Muse Ember / Spark) de la Meta Model API.

Se aplica sobre TU version instalada sin sustituir archivos: inserta el proveedor en providers.py, la heuristica de
vision en capabilities.py, una palabra de filtrado en api.py (modelos que no son de chat), la version/changelog en
metadata.txt y una nota en README.md. Antes de escribir comprueba TODOS los anclajes y, si falta alguno, no cambia
nada y lo explica. Copia de seguridad en _backup_v<version>_pre_meta/. Idempotente.

Uso en QGIS: Complementos > Consola de Python > Mostrar editor > abrir este archivo > Ejecutar.
Despues recarga el plugin (Plugin Reloader) o reinicia QGIS. Prueba sin escribir: aplicar(escribir=False).
"""
import os
import re
import shutil

PROVIDER_BLOCK = '    "meta": {\n        "label": "Meta (Muse Ember / Spark)",\n        "kind": "openai",\n        "base_url": "https://api.meta.ai/v1",\n        # Muse Ember 1.1 (dic. 2026): modelo pequeno y barato para trabajo agentico repetitivo; 1.0 sigue disponible.\n        "models": ["muse-ember-1.1", "muse-ember-1.0"],\n        "key_url": "https://dev.meta.ai/api-keys",\n        "env": "META_API_KEY",\n        "needs_key": True,\n        # Meta acepta max_tokens solo como alias obsoleto de max_completion_tokens.\n        "token_param": "max_completion_tokens",\n        # Si /models no responde con el formato esperado, se valida con una llamada minima de chat.\n        "probe_model": "muse-ember-1.1",\n        "note": (\n            "Meta Model API (api.meta.ai/v1, compatible con OpenAI). Muse Ember es un modelo ligero para tareas repetidas "\n            "(herramientas, subtareas de codigo, extraccion) y admite imagenes. La version 1.1 es gratis hasta el 15 de diciembre "\n            "de 2026 (11:59 pm hora del Pacifico); despues se factura por consumo. La clave se crea en dev.meta.ai."\n        ),\n    },\n'

README_NOTE = 'Nuevo proveedor **Meta (Muse Ember / Spark)**: usa la Meta Model API (`https://api.meta.ai/v1`, compatible con OpenAI) con `muse-ember-1.1` (por defecto) y `muse-ember-1.0`; Ember es el modelo pequeno y barato de Meta para trabajo agentico repetido (herramientas, subtareas de codigo, extraccion) y admite imagenes. La version 1.1 es gratis hasta el 15 de diciembre de 2026. Clave en dev.meta.ai/api-keys (variable `META_API_KEY`). Tambien esta como `meta/muse-ember` en OpenRouter. Sin probar con clave real de Meta.'

CHANGELOG_LINE = 'Meta Muse Ember: nuevo proveedor "Meta (Muse Ember / Spark)" (Meta Model API, muse-ember-1.1 y 1.0, con imagenes) y muse-ember en OpenRouter'


def _plugin_dir():
    try:
        from qgis.core import QgsApplication

        cand = os.path.join(QgsApplication.qgisSettingsDirPath(), "python", "plugins", "qgis_claude_agent")
        if os.path.isdir(cand):
            return cand
    except Exception:
        pass
    cand = os.path.join(os.environ.get("APPDATA", ""), "QGIS", "QGIS3", "profiles", "default", "python", "plugins", "qgis_claude_agent")
    if os.path.isdir(cand):
        return cand
    raise RuntimeError("No encuentro la carpeta del plugin qgis_claude_agent.")


def _read(base, name):
    with open(os.path.join(base, name), "r", encoding="utf-8", newline="") as fh:
        return fh.read()


class _Doc:
    """Texto con anclajes que respeta CRLF si el archivo lo usa."""

    def __init__(self, text):
        self.crlf = "\r\n" in text
        self.text = text.replace("\r\n", "\n")

    def has(self, needle):
        return needle in self.text

    def replace_once(self, old, new, label):
        if self.text.count(old) != 1:
            raise LookupError(f"anclaje no unico o ausente: {label}")
        self.text = self.text.replace(old, new, 1)

    def out(self):
        return self.text.replace("\n", "\r\n") if self.crlf else self.text


def aplicar(base=None, escribir=True):
    base = base or _plugin_dir()
    report, changed, backups = [], {}, []
    meta_text = _read(base, "metadata.txt")
    m = re.search(r"^version=(\d+)\.(\d+)\.(\d+)", meta_text, re.M)
    if not m:
        raise RuntimeError("metadata.txt sin version=")
    old_ver = ".".join(m.groups())
    new_ver = f"{m.group(1)}.{m.group(2)}.{int(m.group(3)) + 1}"
    try:
        # ---- providers.py
        p = _Doc(_read(base, "providers.py"))
        if p.has('"meta": {'):
            report.append("providers.py: ya aplicado")
        else:
            p.replace_once('    "groq": {\n', PROVIDER_BLOCK + '    "groq": {\n', "providers.py / proveedor groq")
            # Docstring: cosmetico, no aborta si tu version lo tiene distinto.
            old_doc = '"chat/completions" de OpenAI, que DeepSeek, Gemini, Groq, OpenRouter, Ollama y\notros exponen.'
            if old_doc in p.text:
                p.text = p.text.replace(
                    old_doc, '"chat/completions" de OpenAI, que DeepSeek, Gemini, Meta (Muse), Groq, OpenRouter,\nOllama y otros exponen.', 1
                )
            if '"models": ["openrouter/auto"],' in p.text:
                p.replace_once('"models": ["openrouter/auto"],', '"models": ["openrouter/auto", "meta/muse-ember"],', "providers.py / modelos de openrouter")
            changed["providers.py"] = p.out()
        # ---- capabilities.py
        c = _Doc(_read(base, "capabilities.py"))
        if c.has('"meta": r"muse"'):
            report.append("capabilities.py: ya aplicado")
        else:
            c.replace_once(
                '    "groq": r"(llama-4|llava|vision|scout|maverick)",\n',
                '    "groq": r"(llama-4|llava|vision|scout|maverick)",\n'
                "    # Meta Muse (Ember/Spark/Wonder): entrada nativa de texto, imagen, video, audio y PDF.\n"
                '    "meta": r"muse",\n',
                "capabilities.py / groq",
            )
            if "qwen.*vl|grok-4)" in c.text:
                c.replace_once("qwen.*vl|grok-4)", "qwen.*vl|grok-4|muse)", "capabilities.py / openrouter")
            changed["capabilities.py"] = c.out()
        # ---- api.py (ocultar al refrescar los modelos que no son de chat, p. ej. Segment Anything)
        a = _Doc(_read(base, "api.py"))
        if '"imagen", "segment",' in a.text:
            report.append("api.py: ya aplicado")
        else:
            a.replace_once('"imagen",\n)', '"imagen", "segment",\n)', "api.py / _SKIP_MODEL_WORDS")
            changed["api.py"] = a.out()
        # ---- metadata.txt y README.md (solo si hubo cambios)
        if changed:
            mt = _Doc(meta_text)
            mt.replace_once(f"version={old_ver}", f"version={new_ver}", "metadata.txt / version")
            if "changelog=" in mt.text:
                mt.replace_once("changelog=", "changelog=" + new_ver + " - " + CHANGELOG_LINE + "\\n", "metadata.txt / changelog")
            changed["metadata.txt"] = mt.out()
            if os.path.exists(os.path.join(base, "README.md")):
                rd = _Doc(_read(base, "README.md"))
                mm = re.search(r"^> \*\*\d+\.\d+\.\d+\*\*", rd.text, re.M)
                if mm and "Muse Ember" not in rd.text:
                    rd.text = rd.text[: mm.start()] + "> **" + new_ver + "** - " + README_NOTE + "\n\n" + rd.text[mm.start():]
                    rd.text = rd.text.replace("OpenAI, Groq, OpenRouter", "OpenAI, Meta (Muse Ember), Groq, OpenRouter", 1)
                    changed["README.md"] = rd.out()
    except LookupError as e:
        print("PARCHE NO APLICADO (no se ha modificado nada):", e)
        print("Tu version de ese archivo difiere de la esperada: enviame el archivo y lo adapto.")
        return False
    if not changed:
        print("Nada que hacer:", "; ".join(report))
        return True
    if not escribir:
        print("Simulacion correcta. Se modificarian:", ", ".join(sorted(changed)))
        return True
    bdir = os.path.join(base, f"_backup_v{old_ver}_pre_meta")
    os.makedirs(bdir, exist_ok=True)
    for name in changed:
        src = os.path.join(base, name)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(bdir, name))
            backups.append(name)
    for name, text in changed.items():
        with open(os.path.join(base, name), "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
    print(f"Parche aplicado: {old_ver} -> {new_ver}. Archivos: {', '.join(sorted(changed))}.")
    print(f"Copia de seguridad en {bdir}")
    print("Recarga el plugin (Plugin Reloader) o reinicia QGIS; despues elige el proveedor 'Meta (Muse Ember / Spark)' en el panel.")
    return True


if __name__ == "__main__":
    aplicar()
else:
    try:
        aplicar()
    except Exception as exc:  # al ejecutarlo desde la consola de QGIS, mostrar el error sin romper la sesion
        print("Error al aplicar el parche:", exc)
