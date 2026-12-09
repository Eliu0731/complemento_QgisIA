import sys, json, time
import os as _os; _H = _os.path.dirname(_os.path.abspath(__file__)); sys.path.insert(0, _H); sys.path.insert(0, _os.path.join(_H, "..", "plugin"))
from PyQt5.QtCore import QCoreApplication
app = QCoreApplication([])
from qgis_claude_agent import api, agent, settings, providers, actionlog
import tempfile, os
actionlog.log_path = lambda: os.path.join(tempfile.mkdtemp(), 'a.jsonl')

TOOLS = [{"name": "get_project_info", "description": "d", "input_schema": {"type": "object", "properties": {}}}]
INTERNAL = {
  "model": "m", "max_tokens": 100, "tools": TOOLS,
  "system": [{"type": "text", "text": "SYS", "cache_control": {"type": "ephemeral"}}, {"type": "text", "text": "CTX"}],
  "messages": [
    {"role": "user", "content": [{"type": "text", "text": "hola"}]},
    {"role": "assistant", "content": [
        {"type": "reasoning", "text": "pienso"}, {"type": "text", "text": "voy"},
        {"type": "tool_use", "id": "c1", "name": "get_project_info", "input": {"a": 1}, "_extra": {"extra_content": {"google": {"thought_signature": "SIG"}}}}]},
    {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "c1", "content": "boom", "is_error": True, "cache_control": {"type": "ephemeral"}}]},
  ]}

# 1. translation
b = api.to_openai_payload(INTERNAL, "max_completion_tokens", replay_reasoning=True)
assert b["max_completion_tokens"] == 100 and "max_tokens" not in b
assert b["messages"][0] == {"role": "system", "content": "SYS\n\nCTX"}
asst = b["messages"][2]
assert asst["reasoning_content"] == "pienso" and asst["content"] == "voy"
call = asst["tool_calls"][0]
assert call["function"]["arguments"] == '{"a": 1}' and call["extra_content"]["google"]["thought_signature"] == "SIG"
assert b["messages"][3] == {"role": "tool", "tool_call_id": "c1", "content": "ERROR: boom"}
assert b["tools"][0]["function"]["parameters"]["type"] == "object"
assert "reasoning_content" not in api.to_openai_payload(INTERNAL)["messages"][2]
assert "cache_control" not in json.dumps(b)
print("1 OK to_openai (reasoning replay only when enabled, extra_content kept)")

# 2. response parsing
r = api.from_openai_response({"choices": [{"finish_reason": "stop", "message": {"content": "x", "reasoning_content": "r",
      "tool_calls": [{"id": "t", "type": "function", "function": {"name": "n", "arguments": "{bad"}, "extra_content": {"k": 1}}]}}],
      "usage": {"prompt_tokens": 7, "completion_tokens": 3}})
assert r["stop_reason"] == "tool_use" and r["usage"] == {"input_tokens": 7, "output_tokens": 3}
tu = [x for x in r["content"] if x["type"] == "tool_use"][0]
assert "__invalid_arguments__" in tu["input"] and tu["_extra"] == {"extra_content": {"k": 1}}
assert r["content"][0]["type"] == "reasoning"
assert api.from_openai_response({"choices": [{"finish_reason": "length", "message": {"content": "a"}}]})["stop_reason"] == "max_tokens"
assert api.from_openai_response({"choices": [{"finish_reason": "stop", "message": {}}]})["content"][0]["type"] == "text"
print("2 OK from_openai")

# 3. models listing
c = api.OpenAICompatClient("k", "https://x/v1/")
assert c.base_url == "https://x/v1" and c._chat_url() == "https://x/v1/chat/completions"
c._send = lambda url, body=None: (200, json.dumps({"data": [{"id": "models/gemini-a"}, {"id": "text-embedding-3"}, {"id": "gpt-x"}]}), "")
assert c.list_models() == ["gemini-a", "gpt-x"]
c._send = lambda url, body=None: (200, json.dumps([{"error": {"message": "listado"}}]), "")
assert api._BaseClient._error_text(400, json.dumps([{"error": {"message": "listado"}}]), "") == "listado"
print("3 OK list_models + gemini list errors")

# 4. factory
for pid in providers.PROVIDERS:
    url = providers.PROVIDERS[pid]["base_url"] or "http://h/v1"
    cl = api.make_client(pid, "k", url)
    assert isinstance(cl, api.AnthropicClient) == (pid == "anthropic")
try: api.make_client("custom", "", ""); raise SystemExit("should fail")
except api.ApiError: pass
assert api.make_client("deepseek", "k", "https://api.deepseek.com").replay_reasoning
assert api.make_client("openai", "k", "https://api.openai.com/v1").token_param == "max_completion_tokens"
assert api.make_client("anthropic", "k", "https://api.anthropic.com")._chat_url() == "https://api.anthropic.com/v1/messages"
print("4 OK factory")

# 4b. Meta (Muse Ember): proveedor OpenAI-compatible con token_param canonico, vision y ajustes
mp = providers.PROVIDERS["meta"]
assert mp["kind"] == "openai" and mp["base_url"] == "https://api.meta.ai/v1" and mp["needs_key"] and mp["env"] == "META_API_KEY"
assert mp["models"][0] == "muse-ember-1.1" and "muse-ember-1.0" in mp["models"] and mp["probe_model"] == "muse-ember-1.1"
cm = api.make_client("meta", "k", mp["base_url"])
assert cm.token_param == "max_completion_tokens" and cm.probe_model == "muse-ember-1.1" and not cm.replay_reasoning
assert cm._chat_url() == "https://api.meta.ai/v1/chat/completions" and cm._models_url() == "https://api.meta.ai/v1/models"
body = cm._prepare({"model": "muse-ember-1.1", "max_tokens": 123, "system": [{"type": "text", "text": "s"}],
                    "messages": [{"role": "user", "content": [{"type": "text", "text": "hola"}]}]})
assert body["model"] == "muse-ember-1.1" and body["max_completion_tokens"] == 123 and "max_tokens" not in body, body
cm._send = lambda url, body=None: (200, json.dumps({"data": [{"id": "muse-ember-1.1"}, {"id": "muse-image-1"}, {"id": "muse-voice-transcribe"}, {"id": "muse-spark-1.1"}, {"id": "segment-anything-3"}]}), "")
assert cm.list_models() == ["muse-ember-1.1", "muse-spark-1.1"], cm.list_models()
calls = []
def _probe(url, body=None):
    calls.append(url)
    if url.endswith("/models"): return (404, "{}", "")
    return (200, json.dumps({"choices": [{"message": {"role": "assistant", "content": "ok"}, "finish_reason": "stop"}]}), "")
cm._send = _probe; cm.check_key(); assert calls == ["https://api.meta.ai/v1/models", "https://api.meta.ai/v1/chat/completions"], calls
from qgis_claude_agent import capabilities
assert capabilities.supports_vision("meta", "muse-ember-1.1") and capabilities.supports_vision("meta", "muse-ember-1.0")
assert capabilities.supports_vision("openrouter", "meta/muse-ember") and "meta/muse-ember" in providers.PROVIDERS["openrouter"]["models"]
assert not capabilities.supports_vision("meta", "muse-ember-1.1", False)
settings.set_provider("meta"); assert settings.get_provider() == "meta" and settings.get_model("meta") == "muse-ember-1.1"
os.environ["META_API_KEY"] = "meta-k"; assert settings.get_api_key("meta") == "meta-k"
assert settings.get_base_url("meta") == "https://api.meta.ai/v1"
print("4b OK meta (muse-ember)")

# 5. settings per provider
settings.set_provider("deepseek"); assert settings.get_provider() == "deepseek"
assert settings.get_model("deepseek") == "deepseek-flash" and settings.get_model("openai") == "gpt-4.1"
settings.set_api_key("deepseek", "sk-d", True); settings.set_api_key("openai", "sk-o", False)
assert settings.get_api_key("deepseek") == "sk-d" and settings.get_api_key("openai") == "sk-o" and settings.get_api_key() == "sk-d"
settings.clear_api_key("deepseek"); assert settings.get_api_key("deepseek") == ""
settings.set_model("deepseek", "mi-modelo"); assert "mi-modelo" in settings.get_models("deepseek")
settings.set_base_url("ollama", "http://pc:11434/v1/"); assert settings.get_base_url("ollama") == "http://pc:11434/v1"
import os; os.environ["GROQ_API_KEY"] = "gsk"; assert settings.get_api_key("groq") == "gsk"
print("5 OK settings per provider")

# 6. end-to-end through controller with DeepSeek-style thinking+tools (real adapter, mocked HTTP)
settings.set_option("streaming", False)
settings.set_provider("deepseek"); settings.set_api_key("deepseek", "sk-d", False)
agent.project_context = lambda: "{}"
sent = []
script = [
 (200, json.dumps({"choices": [{"finish_reason": "tool_calls", "message": {"content": None, "reasoning_content": "razono",
    "tool_calls": [{"id": "c9", "type": "function", "function": {"name": "get_project_info", "arguments": "{}"}}]}}], "usage": {"prompt_tokens": 5, "completion_tokens": 2}}), ""),
 (200, json.dumps({"choices": [{"finish_reason": "stop", "message": {"content": "hecho"}}], "usage": {"prompt_tokens": 9, "completion_tokens": 4}}), ""),
]
def fake_send(self, url, body=None):
    sent.append((url, body)); return script.pop(0)
api._BaseClient._send = fake_send
ctl = agent.AgentController(None, lambda *a: (True, False))
ctl.toolbox.execute = lambda n, a: ("proyecto-ok", False)
texts, busy = [], []
ctl.assistant_text.connect(texts.append); ctl.busy_changed.connect(busy.append)
ctl.send("hola"); t0 = time.time()
while busy != [True, False] and time.time() - t0 < 5: app.processEvents(); time.sleep(0.01)
assert texts == ["hecho"], texts
assert sent[0][0] == "https://api.deepseek.com/chat/completions"
second = sent[1][1]["messages"]
assert any(m.get("reasoning_content") == "razono" and m["tool_calls"][0]["id"] == "c9" for m in second if m["role"] == "assistant")
assert any(m["role"] == "tool" and m["tool_call_id"] == "c9" and m["content"] == "proyecto-ok" for m in second)
assert sent[0][1]["max_tokens"] == agent.MAX_TOKENS and sent[0][1]["model"] == "mi-modelo"
print("6 OK controller e2e on DeepSeek adapter: reasoning_content replayed, tool message paired")

# 7. friendly errors
for status, msg, expect in [(402, "Insufficient Balance", "Saldo insuficiente"), (401, "bad", "rechazo la clave"), (404, "model not found", "Modelo no disponible")]:
    ctl2 = agent.AgentController(None, lambda *a: (True, False)); errs = []; ctl2.error.connect(errs.append)
    ctl2._busy = True; ctl2._on_failure(msg, status, ctl2._gen)
    assert expect in errs[0], errs
print("7 OK friendly errors")
print("ALL PASSED")
