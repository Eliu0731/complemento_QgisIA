"""Arranca el servidor por stdio y habla MCP de verdad (lista herramientas y llama las que no usan red)."""
import asyncio, json, os, sys, tempfile
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
HERE = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.join(HERE, "..")

def err(res):
    return bool(getattr(res, 'is_error', getattr(res, 'isError', False)))

async def main():
    env = dict(os.environ, RD_DATOS_DIR=tempfile.mkdtemp(), PYTHONPATH=RAIZ)
    params = StdioServerParameters(command=sys.executable, args=["-m", "rd_datos_mcp"], env=env, cwd=RAIZ)
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            tools = (await s.list_tools()).tools
            nombres = sorted(t.name for t in tools)
            assert nombres == ["datagua_descargar", "datagua_plataformas", "fuentes_buscar", "geonames_buscar", "iearth_buscar", "iearth_catalogo", "sigeo_capas", "sigeo_descargar", "soilgrids_descargar"], nombres
            esquema = {t.name: (getattr(t, 'input_schema', None) or t.inputSchema) for t in tools}
            assert esquema["iearth_buscar"]["required"] == ["bbox", "anios"], esquema["iearth_buscar"]
            assert "capa" in esquema["datagua_descargar"]["required"]
            res = await s.call_tool("datagua_plataformas", {})
            assert not err(res) and "Caudagua" in res.content[0].text
            res = await s.call_tool("fuentes_buscar", {"consulta": "datagua"})
            assert not err(res) and "datagua" in res.content[0].text.lower()
            res = await s.call_tool("geonames_buscar", {})           # sin filtros: error limpio, sin red
            assert err(res) and "al menos un filtro" in res.content[0].text.lower(), res.content[0].text
            res = await s.call_tool("iearth_buscar", {"bbox": [1, 2], "anios": ["2020"]})
            assert err(res) and "bbox" in res.content[0].text.lower()
            print("OK stdio:", ", ".join(nombres))
asyncio.run(main())
