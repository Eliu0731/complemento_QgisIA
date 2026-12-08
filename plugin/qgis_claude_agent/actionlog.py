"""Registro de acciones del agente (JSON Lines en el perfil de QGIS).

Cada herramienta ejecutada deja una linea con fecha, proveedor, modelo,
argumentos, resultado y, para Processing, una llamada `processing.run(...)`
reproducible. El registro es local y nunca se envia a ningun proveedor.
"""
import json
import os
from datetime import datetime

from qgis.core import QgsApplication


def log_path():
    base = QgsApplication.qgisSettingsDirPath()
    folder = os.path.join(base, "qgis_claude_agent")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, "actions.jsonl")


def reproduce_snippet(name, args):
    if name == "run_processing_algorithm":
        params = json.dumps(args.get("parameters") or {}, ensure_ascii=False, indent=2, default=str)
        return f'processing.run("{args.get("algorithm_id", "")}", {params})'
    if name == "run_pyqgis":
        return args.get("code", "")
    return ""


def write(provider, model, name, args, ok, result_preview):
    entry = {
        "time": datetime.now().isoformat(timespec="seconds"),
        "provider": provider,
        "model": model,
        "tool": name,
        "args": args,
        "ok": ok,
        "result": (result_preview or "")[:500],
    }
    snippet = reproduce_snippet(name, args)
    if snippet and ok:
        entry["reproduce"] = snippet
    try:
        with open(log_path(), "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")
    except OSError:
        pass  # un fallo de disco no debe interrumpir el analisis
