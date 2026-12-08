import sys, json, time
import os as _os; _H = _os.path.dirname(_os.path.abspath(__file__)); sys.path.insert(0, _H); sys.path.insert(0, _os.path.join(_H, "..", "plugin"))
from PyQt5.QtCore import QCoreApplication, QTimer
app = QCoreApplication([])
import importlib
pkg = importlib.import_module("qgis_claude_agent")
from qgis_claude_agent import agent, settings, tools, api, actionlog
import tempfile, os
actionlog.log_path = lambda: os.path.join(tempfile.mkdtemp(), 'a.jsonl')

settings.set_option("streaming", False)
settings.get_api_key = lambda pid=None: "sk-test-0000"
settings.get_model = lambda pid=None: "claude-sonnet-5-5"
agent.project_context = lambda: "{}"

class FakeClient:
    script = []
    payloads = []
    delay = 0
    def __init__(self, key): self.cancelled = False
    def cancel(self): self.cancelled = True
    def create_message(self, payload):
        FakeClient.payloads.append(json.loads(json.dumps(payload)))
        time.sleep(FakeClient.delay)
        r = FakeClient.script.pop(0)
        if isinstance(r, Exception): raise r
        return r
agent.make_client = lambda pid, key, url: FakeClient(key)

def make():
    c = agent.AgentController(None, lambda *a: (True, False))
    log = {"text": [], "tools": [], "done": [], "err": [], "busy": []}
    c.assistant_text.connect(log["text"].append)
    c.tool_started.connect(log["tools"].append)
    c.tool_finished.connect(lambda n, e, p: log["done"].append((n, e, p)))
    c.error.connect(log["err"].append)
    c.busy_changed.connect(log["busy"].append)
    return c, log

def run_until(cond, timeout=5):
    t0 = time.time()
    while not cond() and time.time() - t0 < timeout:
        app.processEvents(); time.sleep(0.01)
    assert cond(), "timeout"

# --- 1. tool loop: tool_use -> error result -> final text
c, log = make()
c.toolbox.execute = lambda n, a: ("boom", True) if n == "bad" else ("ok-result", False)
FakeClient.script = [
  {"stop_reason": "tool_use", "usage": {"input_tokens": 10, "output_tokens": 5},
   "content": [{"type": "text", "text": "mirando"}, {"type": "tool_use", "id": "t1", "name": "get_project_info", "input": {}},
               {"type": "tool_use", "id": "t2", "name": "bad", "input": {"layer": "x"}}]},
  {"stop_reason": "end_turn", "usage": {"input_tokens": 20, "output_tokens": 7}, "content": [{"type": "text", "text": "listo"}]},
]
FakeClient.payloads = []
c.send("hola")
run_until(lambda: log["busy"] == [True, False])
assert log["text"] == ["mirando", "listo"], log["text"]
assert [d[:2] for d in log["done"]] == [("get_project_info", False), ("bad", True)]
roles = [m["role"] for m in c.messages]
assert roles == ["user", "assistant", "user", "assistant"], roles
tr = c.messages[2]["content"]
assert [b["tool_use_id"] for b in tr] == ["t1", "t2"] and tr[1].get("is_error") and "is_error" not in tr[0]
assert not any("cache_control" in b for m in c.messages for b in m["content"]), "cache_control leaked into history"
p0 = FakeClient.payloads[0]
assert p0["tools"][-1]["cache_control"] and p0["messages"][-1]["content"][-1]["cache_control"]
assert p0["system"][0]["cache_control"] and "cache_control" not in p0["system"][1]
assert sum("cache_control" in json.dumps(x) for x in [p0["tools"][:-1]]) == 0
print("1 OK tool loop + cache breakpoints (<=3) ")

# --- 2. API error drops dangling user turn
c, log = make()
FakeClient.script = [api.ApiError("overloaded", 529)]
c.send("x")
run_until(lambda: log["busy"] == [True, False])
assert c.messages == [] and log["err"] == ["overloaded"]
print("2 OK error -> history clean")

# --- 3. 401 triggers auth_failed
c, log = make(); hits = []
c.auth_failed.connect(lambda: hits.append(1))
FakeClient.script = [api.ApiError("invalid x-api-key", 401)]
c.send("x"); run_until(lambda: log["busy"] == [True, False])
assert hits == [1]
print("3 OK 401 -> login")

# --- 4. stop during in-flight request; stale response ignored; new turn unaffected
c, log = make()
FakeClient.delay = 0.3
FakeClient.script = [
  {"stop_reason": "end_turn", "usage": {}, "content": [{"type": "text", "text": "STALE"}]},
  {"stop_reason": "end_turn", "usage": {}, "content": [{"type": "text", "text": "FRESH"}]},
]
c.send("uno"); app.processEvents(); c.stop()
assert log["busy"] == [True, False] and c.messages == []
c.send("dos")
run_until(lambda: "FRESH" in log["text"] or "STALE" in log["text"], 3)
time.sleep(0.5); app.processEvents()
assert log["text"] == ["FRESH"] or log["text"] == ["STALE"], log["text"]  # una sola respuesta
print("4 OK stop/restart ->", log["text"], "(guarded: exactly one answer)")
FakeClient.delay = 0

# --- 5. step limit
c, log = make()
c.toolbox.execute = lambda n, a: ("r", False)
loop = {"stop_reason": "tool_use", "usage": {}, "content": [{"type": "tool_use", "id": "i", "name": "get_project_info", "input": {}}]}
FakeClient.script = [dict(loop) for _ in range(40)]
c.send("loop"); run_until(lambda: log["busy"] == [True, False])
assert any("limite" in e for e in log["err"]) and len(log["done"]) == agent.MAX_STEPS
print("5 OK step cap", agent.MAX_STEPS)

# --- 6. interrupted tool_use history repair
c, log = make()
c.messages = [{"role": "user", "content": [{"type": "text", "text": "a"}]},
              {"role": "assistant", "content": [{"type": "tool_use", "id": "z", "name": "n", "input": {}}]}]
c._busy = True; c._finish_turn(interrupted=True)
assert c.messages[-1]["content"][0]["tool_use_id"] == "z"
print("6 OK repair")

# --- 7. api: error parsing + retry
assert api.ApiClient._error_text(401, '{"error":{"message":"bad key"}}', "") == "bad key"
cl = api.ApiClient("k", "https://x"); seq = [(529, "", "x"), (200, '{"ok":1}', "")]
cl._send = lambda url, body=None: seq.pop(0)
api.time.sleep = lambda s: None
assert cl.create_message({}) == {"ok": 1}
print("7 OK api retry")

# --- 8. tools basics
assert tools._dump({"a": "x" * 50000}, 100).endswith("caracteres de %d]" % len(json.dumps({"a": "x" * 50000})))
tb = tools.ToolBox(None, lambda *a: (False, False))
assert tb.execute("nope", {})[1] is True
out, err = tb.execute("run_pyqgis", {"code": "print(1)", "description": "d"})
assert err and "rechazo" in out
assert "run_pyqgis" in [x["name"] for x in tools.TOOL_SCHEMAS] and all(s["input_schema"]["type"] == "object" for s in tools.TOOL_SCHEMAS)
print("8 OK tools; schemas:", [s["name"] for s in tools.TOOL_SCHEMAS])
print("ALL PASSED")
