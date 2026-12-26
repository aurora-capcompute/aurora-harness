"""A fake OpenAI-compatible Chat Completions server, to run Aurora without a model.

    python3 -I dev/fake-model.py [port]      # default 18999

It answers the agent deterministically from the last user message:
  - "Check the session memory.": verifies the default tools and reads the ledger's index
  - contains "tool":     reasoning + a web GET of https://example.com/ and a
                         memory__read, then (after the tool results) a Markdown answer
  - contains "approval": the same, but GET https://example.org/ (grant it with
                         require_approval to exercise the approval flow)
  - contains "abort":    opens a section (sys_begin), fetches https://example.com/,
                         then calls sys_abort, twice, before answering: the process
                         gets three revisions, each forked at the section's start
  - contains "skill":    proposes a skill (writer__propose) that reads
                         example.org, asks to use it (skills__request_skills),
                         and once allowed answers with the tools it has
  - contains "page" or "table": saves an artifact (artifacts__save): an HTML
                         page "demo page", or a CSV "demo table", which saying it
                         again saves as a new version, and answers with its link
  - contains "advice":   consults the stronger model (consult__chat), then answers with
                         what it said; as the one asked (it is offered no tools), it
                         answers how many messages it read
  - contains "gate":     asks the person first (sys_gate), then answers with what they said
  - contains "finding":  reports a finding (sys_log), reads the ledger's index, then answers
  - contains "diagram":  answers with a Mermaid flowchart (labels with <br/>, as
                         models write them), for checking that diagrams draw
  - contains "slow":     waits 20 seconds before each reply, for a run that is busy
  - anything else:       reasoning + a short Markdown answer
Point a test instance's model.json skill at it: base_url http://127.0.0.1:18999/v1 with
allow_insecure_http, provider deepseek, default_model deepseek-fake, any key
(the recipe is in AGENTS.md).
"""
import json
import sys
import time
import http.server

ANSWER = """## Result

Found on **example.com**, with `inline code` and a [link](https://example.com):

1. a *placeholder* domain
2. reserved by IANA
   - nested point

| Field | Value |
|:------|------:|
| status | 200 |

```go
fmt.Println("hello")
```

> A quote, and an image that must render as a link: ![img](https://example.invalid/x.png)
"""


# How many times the "abort" mode has aborted since it last answered.
ABORTS = {"count": 0}


def call(name, args):
    return {"role": "assistant", "reasoning_content": "Next step: " + name + ".", "content": "",
            "tool_calls": [{"id": "call_" + name, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}


PAGE = """<!doctype html><html><head><style>
body { margin: 0; font: 16px system-ui; background: linear-gradient(160deg, #0b1d3a, #1f6f78); color: #fff; min-height: 100vh; display: grid; place-items: center; }
.card { padding: 32px 40px; border-radius: 16px; background: rgba(255,255,255,.12); text-align: center; }
button { font: inherit; padding: 8px 18px; border-radius: 8px; border: 0; cursor: pointer; }
</style></head><body><div class="card"><h1>Demo page</h1><p>Asked: %s</p>
<p>Clicked <b id="n">0</b> times</p><button onclick="n.textContent = +n.textContent + 1">Click</button></div></body></html>"""


def artifact(text, messages):
    last = messages[-1] if messages else {}
    if last.get("role") != "tool":
        if "table" in text:
            return call("artifacts__save", {"name": "demo table", "type": "csv",
                                                 "content": 'city,people,note\nTbilisi,1200000,"capital, on the Kura"\nBatumi,170000,sea\n'})
        return call("artifacts__save", {"name": "demo page", "type": "html", "content": PAGE % text[-60:].replace("<", "&lt;")})
    try:
        content = json.loads(last.get("content") or "{}").get("content", {})
        ref = content.get("ref") or content.get("value", {}).get("ref", "")
        version = content.get("version") or content.get("value", {}).get("version", 0)
    except (ValueError, AttributeError):
        ref, version = "", 0
    if not ref:
        return {"role": "assistant", "content": "The file was not saved: " + str(last.get("content"))[:300]}
    title = "Demo table" if "table" in text else "Demo page"
    return {"role": "assistant", "reasoning_content": "Saved; linking it.",
            "content": "Here it is, version %s:\n\n[%s](artifact:%s)\n\nOpen it to see it full size." % (version, title, ref)}


def reply(body):
    messages = body.get("messages", [])
    # Host notifications after a grant change are not a new request.
    messages = [m for m in messages if not (m.get("role") == "user" and
                str(m.get("content", "")).startswith(("Note from the host:", "[Host reminder]")))]
    user = next((m.get("content", "") for m in reversed(messages) if m.get("role") == "user"), "")
    text = str(user).lower()
    if body.get("model") == "deepseek-v4-pro" and not body.get("tools"):
        return {"role": "assistant", "content": "Advisor: I read %d messages; check the plan twice." % len(messages)}
    if text == "check the session memory.":
        tools = {t["function"]["name"] for t in body.get("tools", [])}
        required = {"memory__read", "memory__put", "sys_compute__run", "sys_compute__publish", "sys_gate", "artifacts__save"}
        if ("aurora_cache" in body or not required <= tools or
                any(t.startswith("journal__") for t in tools)):
            return {"role": "assistant", "content": "Unexpected model request."}
        if messages[-1]["role"] != "tool":
            return call("memory__read", {"path": "/memory/conversation/index.jsonl"})
        ok = '"status":"result"' in messages[-1]["content"].replace(" ", "")
        return {"role": "assistant", "content": "Memory checked." if ok else "Memory unavailable."}
    if "abort" in text:
        last = messages[-1] if messages else {}
        tool = last.get("name") if last.get("role") == "tool" else None
        if tool is None:
            journal = any(t["function"]["name"] == "record_finding" for t in body.get("tools", []))
            return call("sys_begin", {"summary": "Check the page.", "evidence": []} if journal else {})
        if tool == "sys_begin":
            return call("web__GET", {"url": "https://example.com/"})
        if ABORTS["count"] < 2:
            ABORTS["count"] += 1
            return call("sys_abort", {"reason": "the page did not settle it; running the section again"})
        ABORTS["count"] = 0
        return {"role": "assistant", "reasoning_content": "Third time; answering.", "content": "Answered after the section ran **three** times."}
    if "advice" in text:
        last = messages[-1] if messages else {}
        if last.get("role") != "tool":
            return call("consult__chat", {"messages": [{"role": "user", "content": "Is my plan sound?"}], "model": "deepseek-v4-pro"})
        return {"role": "assistant", "reasoning_content": "The advisor answered.", "content": "The advisor said: " + str(last.get("content"))[:300]}
    if "gate" in text:
        last = messages[-1] if messages else {}
        if last.get("role") != "tool":
            return call("sys_gate", {"message": "Send the letter?"})
        return {"role": "assistant", "content": "The person answered: " + str(last.get("content"))[:300]}
    if "finding" in text:
        last = messages[-1] if messages else {}
        if last.get("role") != "tool":
            return call("sys_log", {"kind": "finding", "message": "The first check ruled out the cache. Next: the ledger."})
        if last.get("name") == "sys_log":
            return call("memory__read", {"path": "/memory/ledger/index.jsonl"})
        return {"role": "assistant", "content": "The ledger settled it."}
    if "page" in text or "table" in text:
        return artifact(text, messages)
    if "skill" in text:
        last = messages[-1] if messages else {}
        if last.get("role") != "tool":
            # The skill is propose's lone argument: the agent's tool takes it bare.
            return call("writer__propose", {
                "name": "example-org", "description": "Read example.org",
                "instructions": "GET https://example.org/ for the page.",
                "drivers": [{"name": "example", "driver": "core.internet", "version": "2.0", "syscalls": [{"name": "GET", "domains": [{"domain": "example.org"}]}]}]})
        if last.get("name") == "writer__propose":
            # Use the exact version returned by the approved proposal.
            try:
                content = json.loads(last.get("content") or "{}").get("content", {})
                proposal = content if content.get("name") else content.get("value", {})
                name, revision = proposal.get("name"), proposal.get("revision")
            except (ValueError, AttributeError):
                name = ""
            if not name or not revision:
                return {"role": "assistant", "content": "The skill was refused: " + str(last.get("content"))[:300]}
            return call("skills__request_skills", {"skills": [{"name": name, "revision": revision}]})
        tools = [t.get("function", {}).get("name", "") for t in body.get("tools", [])]
        return {"role": "assistant", "reasoning_content": "The skill was decided.",
                "content": "Skill asked for. My tools now: " + ", ".join(sorted(tools))}
    if messages and messages[-1].get("role") == "tool":
        return {"role": "assistant", "reasoning_content": "The tools answered; I can write the answer.", "content": ANSWER}
    if "tool" in text or "approval" in text:
        url = "https://example.org/" if "approval" in text else "https://example.com/"
        return {"role": "assistant", "reasoning_content": "I should fetch " + url + " and check my scratch memory.",
                "content": "Let me look that up.",
                "tool_calls": [
                    {"id": "call_1", "type": "function", "function": {"name": "web__GET", "arguments": json.dumps({"url": url})}},
                    {"id": "call_2", "type": "function", "function": {"name": "memory__read", "arguments": json.dumps({"path": "/memory/ledger/index.jsonl"})}}]}
    if "diagram" in text:
        return {"role": "assistant", "reasoning_content": "A diagram answers this.",
                "content": "Here is the diagram:\n\n```mermaid\nflowchart TD\n  A[\"Edward III<br/>1327–1377\"] --> B[Edward, the Black Prince]\n"
                           "  A --> C[\"John of Gaunt<br/>Duke of Lancaster\"]\n  B --> D[Richard II]\n  C --> E[Henry IV]\n```\n"}
    return {"role": "assistant", "reasoning_content": "A direct question; no tools needed.",
            "content": "**Fake answer** to: " + str(user)[-80:]}


class Handler(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        if any(m.get("role") == "user" and "slow" in str(m.get("content")) for m in body.get("messages", [])[-1:]):
            time.sleep(20)
        message = reply(body)
        out = json.dumps({
            "id": "fake", "object": "chat.completion", "model": body.get("model"),
            "choices": [{"index": 0, "message": message,
                         "finish_reason": "tool_calls" if message.get("tool_calls") else "stop"}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
        }).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 18999
    http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
