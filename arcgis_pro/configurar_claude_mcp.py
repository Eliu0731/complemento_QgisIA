"""Anade a claude_desktop_config.json los servidores de mcp_claude_desktop.json (guarda copia y repara texto pegado antes de la primera llave)."""
import json
import os
import re
import shutil
import subprocess
import sys
import time


def reparar(texto):
    """JSON del archivo. Descarta lo que se haya pegado antes de la llave inicial (una linea con solo '{' sin sangria)."""
    m = re.search(r"(?m)^\{[ \t\r]*$", texto)
    return json.loads(texto[m.start():] if m else texto)


def rutas():
    local, roaming = os.environ.get("LOCALAPPDATA", ""), os.environ.get("APPDATA", "")
    base = os.path.join(local, "Packages")
    paquetes = [p for p in (os.listdir(base) if os.path.isdir(base) else []) if p.startswith("Claude_")]
    posibles = [os.path.join(base, p, "LocalCache", "Roaming", "Claude", "claude_desktop_config.json") for p in paquetes]
    posibles.append(os.path.join(roaming, "Claude", "claude_desktop_config.json"))
    return [r for r in posibles if os.path.isfile(r)]


def configurar(ruta, nuevos):
    with open(ruta, encoding="utf-8-sig") as f:
        config = reparar(f.read())
    config.setdefault("mcpServers", {}).update(nuevos)
    copia = "%s.copia_%s" % (ruta, time.strftime("%Y%m%d_%H%M%S"))
    shutil.copy2(ruta, copia)
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)
    return copia, sorted(config["mcpServers"])


def main():
    abiertos = subprocess.run(["tasklist", "/FI", "IMAGENAME eq claude.exe"], capture_output=True, text=True, errors="replace").stdout
    if "claude.exe" in abiertos.lower():
        print("Claude sigue abierto. Cierralo (icono junto al reloj > Quit) y vuelve a ejecutar este archivo.")
        return 1
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "mcp_claude_desktop.json"), encoding="utf-8") as f:
        nuevos = json.load(f)["mcpServers"]
    encontrados = rutas()
    if not encontrados:
        print("No encontre claude_desktop_config.json")
        return 1
    for ruta in encontrados:
        try:
            copia, nombres = configurar(ruta, nuevos)
        except ValueError as exc:
            print("No toque %s: no pude leerlo (%s)" % (ruta, exc))
            return 1
        print("Listo: %s\n  servidores: %s\n  copia anterior: %s" % (ruta, ", ".join(nombres), copia))
    print("Ya puedes abrir Claude.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
