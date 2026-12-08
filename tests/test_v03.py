import sys, json, time, os, tempfile, types
import os as _os; _H = _os.path.dirname(_os.path.abspath(__file__)); sys.path.insert(0, _H); sys.path.insert(0, _os.path.join(_H, "..", "plugin"))
from PyQt5.QtCore import QCoreApplication, QObject, pyqtSignal, QTimer, QByteArray
app = QCoreApplication([])
sys.modules["processing"] = types.ModuleType("processing")
from qgis_claude_agent import agent, settings, tools, api, streaming, compact, usage, actionlog, providers

actionlog.log_path = lambda: os.path.join(TMP, "a.jsonl")
TMP = tempfile.mkdtemp()
agent.project_context = lambda: "{}"

def spin(cond, t=6):
    t0 = time.time()
    while not cond() and time.time() - t0 < t: app.processEvents(); time.sleep(0.005)
    assert cond(), "timeout"

# ---------- 1. SSE buffer
b = streaming.SSEBuffer()
ev = b.feed(b"event: a\r\ndata: {\"x\":1}\r"); assert ev == []
ev = b.feed(b"\n\r\n: ping\n\ndata: [DONE]\n\n")
assert ev == [("a", '{"x":1}'), (None, "[DONE]")], ev
print("1 OK SSE buffer (CRLF split across chunks, comments)")

# ---------- 2. Anthropic parser
def sse(name, obj): return f"event: {name}\ndata: {json.dumps(obj)}\n\n".encode()
A = b"".join([
 sse("message_start", {"type": "message_start", "message": {"usage": {"input_tokens": 25, "output_tokens": 1, "cache_read_input_tokens": 100}}}),
 sse("content_block_start", {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}}),
 sse("content_block_delta", {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "Hola "}}),
 sse("content_block_delta", {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "mundo"}}),
 sse("content_block_stop", {"type": "content_block_stop", "index": 0}),
 sse("content_block_start", {"type": "content_block_start", "index": 1, "content_block": {"type": "tool_use", "id": "tu1", "name": "get_layer_details", "input": {}}}),
 sse("content_block_delta", {"type": "content_block_delta", "index": 1, "delta": {"type": "input_json_delta", "partial_json": "{\"lay"}}),
 sse("content_block_delta", {"type": "content_block_delta", "index": 1, "delta": {"type": "input_json_delta", "partial_json": "er\": \"x\"}"}}),
 sse("content_block_stop", {"type": "content_block_stop", "index": 1}),
 sse("message_delta", {"type": "message_delta", "delta": {"stop_reason": "tool_use"}, "usage": {"output_tokens": 40}}),
 sse("message_stop", {"type": "message_stop"}),
])
p = streaming.AnthropicStreamParser(); ui = []
for i in range(0, len(A), 37): ui += p.feed(A[i:i+37])      # trocea en pedazos arbitrarios
assert ui == [("start", ""), ("delta", "Hola "), ("delta", "mundo"), ("end", "Hola mundo")], ui
r = p.result()
assert r["stop_reason"] == "tool_use" and r["content"][0] == {"type": "text", "text": "Hola mundo"}
assert r["content"][1] == {"type": "tool_use", "id": "tu1", "name": "get_layer_details", "input": {"layer": "x"}}
assert r["usage"]["output_tokens"] == 40 and r["usage"]["input_tokens"] == 25 and r["usage"]["cache_read_input_tokens"] == 100
pe = streaming.AnthropicStreamParser(); pe.feed(sse("error", {"type": "error", "error": {"message": "overloaded"}})); assert pe.error == "overloaded"
print("2 OK Anthropic SSE parser (chunked arbitrarily)")

# ---------- 3. OpenAI parser
def oc(delta=None, finish=None, usage=None):
    d = {"choices": [{"delta": delta or {}, "finish_reason": finish}]} if (delta is not None or finish) else {"choices": []}
    if usage: d["usage"] = usage
    return b"data: " + json.dumps(d).encode() + b"\n\n"
O = b"".join([
 oc({"reasoning_content": "pien"}), oc({"reasoning_content": "so"}),
 oc({"content": "Voy "}), oc({"content": "a ver"}),
 oc({"tool_calls": [{"index": 0, "id": "c1", "type": "function", "function": {"name": "get_project_info", "arguments": ""}, "extra_content": {"google": {"thought_signature": "S"}}}]}),
 oc({"tool_calls": [{"index": 0, "function": {"arguments": "{}"}}]}),
 oc({"tool_calls": [{"index": 1, "id": "c2", "function": {"name": "n2", "arguments": "{bad"}}]}),
 oc({}, finish="tool_calls"), oc(usage={"prompt_tokens": 50, "completion_tokens": 9}), b"data: [DONE]\n\n"])
p = streaming.OpenAIStreamParser(); ui = []
for i in range(0, len(O), 53): ui += p.feed(O[i:i+53])
ui += p.close()
assert ui == [("start", ""), ("delta", "Voy "), ("delta", "a ver"), ("end", "Voy a ver")], ui
r = p.result()
kinds = [x["type"] for x in r["content"]]; assert kinds == ["reasoning", "text", "tool_use", "tool_use"], kinds
assert r["content"][2]["_extra"] == {"extra_content": {"google": {"thought_signature": "S"}}} and r["content"][2]["input"] == {}
assert "__invalid_arguments__" in r["content"][3]["input"]
assert r["stop_reason"] == "tool_use" and r["usage"] == {"input_tokens": 50, "output_tokens": 9}
print("3 OK OpenAI SSE parser (reasoning, extra_content, split tool args, usage)")

# ---------- 4. fake network + StreamRequest + controller e2e (DeepSeek, streaming)
class FakeReply(QObject):
    readyRead = pyqtSignal(); finished = pyqtSignal()
    def __init__(self, status, chunks, err=0):
        super().__init__(); self.status, self.chunks, self._pending, self.aborted, self.err = status, chunks, b"", False, err
    def attribute(self, a): return self.status
    def readAll(self): d, self._pending = self._pending, b""; return QByteArray(d)
    def error(self): return self.err
    def errorString(self): return "fallo" if self.err else ""
    def abort(self): self.aborted = True
    def deleteLater(self): pass
    def play(self):
        for i, c in enumerate(self.chunks):
            QTimer.singleShot(5 * (i + 1), lambda c=c: (setattr(self, "_pending", c), self.readyRead.emit()))
        QTimer.singleShot(5 * (len(self.chunks) + 2), lambda: self.finished.emit())
class FakeNAM:
    posts, script = [], []
    @classmethod
    def instance(cls): return cls
    @classmethod
    def post(cls, rq, data):
        cls.posts.append((rq.url().toString(), json.loads(bytes(data).decode())))
        reply = FakeReply(*cls.script.pop(0)); cls.last = reply; reply.play(); return reply
streaming.QgsNetworkAccessManager = FakeNAM

settings.set_option("streaming", True)
settings.set_provider("deepseek"); settings.set_api_key("deepseek", "sk-d", False); settings.set_model("deepseek", "deepseek-v4-flash")
final = b"".join([oc({"content": "Listo"}), oc({}, finish="stop"), oc(usage={"prompt_tokens": 80, "completion_tokens": 3}), b"data: [DONE]\n\n"])
FakeNAM.script = [(200, [O[:100], O[100:]]), (200, [final])]
c = agent.AgentController(None, lambda *a: (True, False))
ex = []
c.toolbox.execute = lambda n, a: (ex.append(n) or ("proyecto-ok", False))
live, plain, busy, tools_done = [], [], [], []
c.live_start.connect(lambda: live.append("S")); c.live_delta.connect(lambda s: live.append(s)); c.live_end.connect(lambda s: live.append("E:" + s))
c.assistant_text.connect(plain.append); c.busy_changed.connect(busy.append); c.tool_finished.connect(lambda n, e, p: tools_done.append((n, e)))
c.send("hola"); spin(lambda: busy == [True, False])
assert plain == [], "en streaming no debe duplicarse el texto"
assert live == ["S", "Voy ", "a ver", "E:Voy a ver", "S", "Listo", "E:Listo"], live
assert ex == ["get_project_info", "n2"] and tools_done[1][1] is False
url0, body0 = FakeNAM.posts[0]
assert url0 == "https://api.deepseek.com/chat/completions" and body0["stream"] is True and body0["stream_options"] == {"include_usage": True}
second = FakeNAM.posts[1][1]["messages"]
assert any(m["role"] == "assistant" and m.get("reasoning_content") == "pienso" for m in second)
assert [m["tool_call_id"] for m in second if m["role"] == "tool"] == ["c1", "c2"]
assert c.tracker.requests == 2 and c.tracker.total_in == 50 + 80
print("4 OK controller e2e with streaming: live events, no duplicates, tools, reasoning replay, usage")

# ---------- 5. 429 retry then 401
settings.set_option("streaming", True)
FakeNAM.posts.clear()
FakeNAM.script = [(429, [json.dumps({"error": {"message": "rate"}}).encode()]), (200, [final])]
agent.STREAM_RETRIES = 3
c = agent.AgentController(None, lambda *a: (True, False)); notes, busy = [], []
c.note.connect(notes.append); c.busy_changed.connect(busy.append)
orig = QTimer.singleShot
QTimer.singleShot = staticmethod(lambda ms, fn: orig(min(ms, 20), fn))
c.send("x"); spin(lambda: busy == [True, False])
assert len(FakeNAM.posts) == 2 and notes and "429" in notes[0]
FakeNAM.script = [(401, [json.dumps({"error": {"message": "bad key"}}).encode()])]
errs, auth = [], []; c.error.connect(errs.append); c.auth_failed.connect(lambda: auth.append(1)); busy.clear()
c.send("y"); spin(lambda: busy == [True, False])
assert auth == [1] and "rechazo la clave" in errs[0] and c.messages[-1]["role"] == "assistant"
print("5 OK retry on 429, 401 -> login")

# ---------- 6. stop during stream
FakeNAM.script = [(200, [oc({"content": "a"}), oc({"content": "b"}), final])]
c = agent.AgentController(None, lambda *a: (True, False)); busy, plain, liv = [], [], []
c.busy_changed.connect(busy.append); c.live_delta.connect(liv.append)
c.send("z"); app.processEvents(); time.sleep(0.01); app.processEvents(); c.stop()
t0 = time.time()
while time.time() - t0 < 0.4: app.processEvents(); time.sleep(0.005)
assert busy == [True, False] and FakeNAM.last.aborted and c.messages == [], (busy, c.messages)
print("6 OK stop aborts stream and cleans history")

# ---------- 7. compaction
msgs = [
 {"role": "user", "content": [{"type": "text", "text": "q1"}]},
 {"role": "assistant", "content": [{"type": "tool_use", "id": "a", "name": "n", "input": {}}]},
 {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "a", "content": "R" * 900}]},
 {"role": "assistant", "content": [{"type": "text", "text": "r1"}]},
 {"role": "user", "content": [{"type": "text", "text": "q2"}]},
 {"role": "assistant", "content": [{"type": "tool_use", "id": "b", "name": "n", "input": {}}]},
 {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "b", "content": "ok"}]},
]
cut = compact.find_cut(msgs); assert cut == 4
tr = compact.build_transcript(msgs[:cut]); assert "Usuario: q1" in tr and len(tr) < 1500 and "[Herramienta n" in tr
new = compact.apply_summary(msgs, cut, "SUM")
assert new[0]["content"][0]["text"].endswith("SUM") and new[2:] == msgs[4:] and compact.is_turn_start(new[2])
assert compact.find_cut(msgs[:1]) == 0
# controller: umbral superado -> resumen -> peticion normal
settings.set_option("streaming", False); settings.set_option("compact_threshold", 1000)
class FC:
    def __init__(s, k): s.cancelled = False
    def cancel(s): s.cancelled = True
    def create_message(s, payload):
        FC.payloads.append(payload)
        if "Conversacion a resumir" in payload["messages"][0]["content"][0].get("text", ""):
            return {"content": [{"type": "text", "text": "RESUMEN-X"}], "stop_reason": "end_turn", "usage": {"input_tokens": 500, "output_tokens": 50}}
        return {"content": [{"type": "text", "text": "ok"}], "stop_reason": "end_turn", "usage": {"input_tokens": 300, "output_tokens": 5}}
FC.payloads = []
real_make = agent.make_client; agent.make_client = lambda pid, key, url: FC(key)
c = agent.AgentController(None, lambda *a: (True, False)); notes, busy = [], []
c.note.connect(notes.append); c.busy_changed.connect(busy.append)
c.messages = [dict(m) for m in msgs[:4]]; c.tracker.last_prompt = 5000
c.send("q3"); spin(lambda: busy == [True, False])
assert len(FC.payloads) == 2 and "RESUMEN-X" in json.dumps(FC.payloads[1]["messages"][0])
assert c.messages[0]["content"][0]["text"].startswith("Resumen") and c.messages[-1]["content"][0]["text"] == "ok"
assert any("compactado" in n.lower() for n in notes)
# manual
busy.clear(); FC.payloads.clear(); c.messages = [dict(m) for m in msgs[:4]] + [{"role": "user", "content": [{"type": "text", "text": "q9"}]}]
c.compact_now(); spin(lambda: busy == [True, False]); assert len(FC.payloads) == 1 and len(c.messages) == 3
print("7 OK compaction (auto at threshold, manual, tool pairs intact)")

# ---------- 8. budget + usage
tr = usage.UsageTracker(); tr.add({"input_tokens": 1000, "output_tokens": 500, "cache_read_input_tokens": 10000})
assert abs(tr.cost(3.0, 15.0) - (1000*3 + 10000*3*0.1 + 500*15)/1e6) < 1e-12 and tr.cost(0, 0) is None
assert "limite de $" in usage.budget_exceeded(tr, 3.0, 15.0, 0.001, 0) and usage.budget_exceeded(tr, 0, 0, 5, 0) == ""
assert "tokens" in usage.budget_exceeded(tr, 0, 0, 0, 1000) and usage.budget_exceeded(tr, 3, 15, 100, 10**9) == ""
t2 = usage.UsageTracker(); t2.add({}, estimate_in=400, estimate_out=40); assert t2.estimated and "~" in t2.label()
settings.set_option("compact_threshold", 0); settings.set_option("budget_tokens", 100)
c = agent.AgentController(None, lambda *a: (True, False)); errs = []; c.error.connect(errs.append)
c.tracker.add({"input_tokens": 200, "output_tokens": 10}); c.send("hola")
assert errs and "Presupuesto" in errs[0] and not c.is_busy() and c.messages == []
settings.set_option("budget_tokens", 0)
print("8 OK usage/cost/budget")

# ---------- 9. PendingTool: herramienta en segundo plano + cancelacion
c = agent.AgentController(None, lambda *a: (True, False)); busy, done, prog = [], [], []
c.busy_changed.connect(busy.append); c.tool_finished.connect(lambda n, e, p: done.append((n, e, p))); c.tool_progress.connect(prog.append)
holder = {}
def fake_exec(n, a):
    pt = tools.PendingTool(); holder["pt"] = pt; return pt, False
c.toolbox.execute = fake_exec
seq = [{"content": [{"type": "tool_use", "id": "p1", "name": "run_processing_algorithm", "input": {}}], "stop_reason": "tool_use", "usage": {}},
       {"content": [{"type": "text", "text": "fin"}], "stop_reason": "end_turn", "usage": {}}]
class FC2(FC):
    def create_message(s, payload): return seq.pop(0)
agent.make_client = lambda pid, key, url: FC2(key)
c.send("corre algo"); spin(lambda: "pt" in holder)
assert c.is_busy() and not done
holder["pt"].relay_progress(40); app.processEvents(); assert prog == [40.0]
QTimer.singleShot(30, lambda: holder["pt"].complete("hecho", False))
spin(lambda: busy == [True, False]); assert done == [("run_processing_algorithm", False, "hecho")]
assert c.messages[2]["content"][0]["content"] == "hecho"
# cancelar a mitad
seq[:] = [{"content": [{"type": "tool_use", "id": "p2", "name": "run_processing_algorithm", "input": {}}], "stop_reason": "tool_use", "usage": {}}]
holder.clear(); busy.clear(); cancelled = []
def fake_exec2(n, a):
    pt = tools.PendingTool(cancel_fn=lambda: cancelled.append(1)); holder["pt"] = pt; return pt, False
c.toolbox.execute = fake_exec2
c.send("otra"); spin(lambda: "pt" in holder); c.stop(); app.processEvents()
assert cancelled == [1] and busy[-1] is False
assert c.messages[-1]["content"][0]["tool_use_id"] == "p2" and c.messages[-1]["content"][0].get("is_error")
print("9 OK background tool: waits without blocking, progress relayed, cancel repairs history")

# ---------- 10. read-only
tb = tools.ToolBox(None, lambda *a: (True, False))
settings.set_option("read_only", True)
names = [s["name"] for s in tb.schemas()]
assert not ({"run_pyqgis", "run_processing_algorithm", "add_layer"} & set(names)) and "query_features" in names
out, err = tb.execute("run_pyqgis", {"code": "1", "description": "d"}); assert err and "solo lectura" in out.lower()
settings.set_option("read_only", False); assert {x["name"] for x in tools.TOOL_SCHEMAS} - {x["name"] for x in tb.schemas()} <= {"capture_map"}
print("10 OK read-only mode")

# ---------- 11. claves cifradas (gestor de autenticacion simulado)
class Cfg:
    def __init__(s, method=None): s.d, s._id, s._name = {}, "", ""
    def setName(s, n): s._name = n
    def setConfig(s, k, v): s.d[k] = v
    def config(s, k): return s.d.get(k, "")
    def setId(s, i): s._id = i
    def id(s): return s._id
class AM:
    store, master = {}, True
    def setMasterPassword(s, v): return AM.master
    def storeAuthenticationConfig(s, cfg, overwrite=False):
        cfg._id = f"id{len(AM.store)+1}"; AM.store[cfg._id] = cfg; return (True, cfg)    # forma tupla (SIP in/out)
    def updateAuthenticationConfig(s, cfg): AM.store[cfg._id] = cfg; return True
    def loadAuthenticationConfig(s, i, cfg, full): return (i in AM.store, AM.store.get(i, cfg))
    def removeAuthenticationConfig(s, i): AM.store.pop(i, None); return True
class QA:
    @staticmethod
    def authManager(): return AM()
settings.QgsApplication, settings.QgsAuthMethodConfig = QA, Cfg
settings._session_keys.clear()
assert settings.set_api_key("groq", "gsk-secreta", True) == "encrypted"
assert "gsk-secreta" not in json.dumps(settings.QgsSettings._d), "la clave no debe estar en claro en los ajustes"
settings._session_keys.clear(); os.environ.pop("GROQ_API_KEY", None)
assert settings.get_api_key("groq") == "gsk-secreta"
assert settings.set_api_key("groq", "gsk-nueva", True) == "encrypted" and len(AM.store) == 1   # actualiza, no duplica
settings._session_keys.clear(); assert settings.get_api_key("groq") == "gsk-nueva"
AM.master = False; assert settings.set_api_key("openai", "sk-plano", True) == "plain"       # sin gestor -> cae a claro
assert settings.set_api_key("openai", "sk-mem", False) == "session"
settings.clear_api_key("groq"); settings._session_keys.clear(); assert settings.get_api_key("groq") == "" and not AM.store
print("11 OK encrypted key storage (+ fallback to plain, update in place, removal)")

# ---------- 12. registro de acciones
actionlog.write("deepseek", "m", "run_processing_algorithm", {"algorithm_id": "native:buffer", "parameters": {"INPUT": "x", "DISTANCE": 5}}, True, "ok")
actionlog.write("deepseek", "m", "get_project_info", {}, False, "boom")
lines = [json.loads(l) for l in open(os.path.join(TMP, "a.jsonl"))]
buf = [l for l in lines if l["tool"] == "run_processing_algorithm"][-1]
bad = [l for l in lines if l["tool"] == "get_project_info" and l["ok"] is False][-1]
assert buf["reproduce"].startswith('processing.run("native:buffer"') and "reproduce" not in bad
assert any(l["tool"] == "get_project_info" and l["ok"] for l in lines), "las herramientas del controlador tambien se registran"
print("12 OK action log with reproducible snippet")

# ---------- 13. _collect_outputs (proyecto/contexto simulados)
class FL:
    n = 0
    def __init__(s, name, valid=True): FL.n += 1; s._n, s._id, s._v = name, f"L{FL.n}", valid
    def name(s): return s._n
    def id(s): return s._id
    def isValid(s): return s._v
class Grp:
    def __init__(s): s.layers = []
    def insertLayer(s, i, l): s.layers.insert(i, l)
class Root:
    def __init__(s): s.g = None
    def findGroup(s, n): return s.g if s.g and n == "Claude" else None
    def insertGroup(s, i, n): s.g = Grp(); return s.g
class Prj:
    root = Root(); layers = {}
    @classmethod
    def instance(cls): return cls
    @classmethod
    def layerTreeRoot(cls): return cls.root
    @classmethod
    def mapLayer(cls, i): return cls.layers.get(i)
    @classmethod
    def addMapLayer(cls, l, add=True): cls.layers[l.id()] = l
class Ctx:
    def __init__(s, temp): s.temp = temp
    def getMapLayer(s, v): return s.temp.get(v) or Prj.layers.get(v)
    def takeResultLayer(s, i): return s.temp.pop(i, None)
tools.QgsProject, tools.QgsMapLayer = Prj, FL
tools.QgsVectorLayer = lambda path, name, prov: FL(name, valid=path.endswith(".gpkg"))
tools.QgsRasterLayer = lambda path, name, *a: FL(name, valid=False)
existing = FL("entrada"); Prj.layers[existing.id()] = existing
tmp_layer = FL("buffer"); ctx = Ctx({tmp_layer.id(): tmp_layer})
gp = os.path.join(TMP, "salida.gpkg"); open(gp, "w").write("x")
out = tools.ToolBox(None, None)._collect_outputs(None, ctx, {"OUTPUT": tmp_layer.id(), "SEL": existing.id(), "FILE": gp, "COUNT": 7, "NAME": "txt"})
g = Prj.root.g
assert out["OUTPUT"]["layer"] == "buffer" and tmp_layer in g.layers
assert out["SEL"].get("existing") and existing not in g.layers
assert out["FILE"]["layer"] == "salida" and len(g.layers) == 2
assert out["COUNT"] == 7 and out["NAME"] == "txt"
print("13 OK collect outputs: temp->group Claude, existing layer untouched, file output loaded, scalars kept")
print("ALL PASSED")
