#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""T31：Claude Code / Codex 托管 runtime（Windows 本地改版新增）

A. 事件翻译：claude stream-json / codex exec --json → 看板事件
B. 启动命令：任务走 stdin、会话续接参数
C. 端到端：用假 CLI 起服务 → 拉入托管成员 → 卡片对话 → 第二轮带上会话 id
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
FAKE = os.path.join(HERE, "fake_cli")

passed = failed = 0


def ok(cond, name, detail=""):
    global passed, failed
    if cond:
        passed += 1
        print("  ✓ " + name)
    else:
        failed += 1
        print("  ✗ " + name + (("  → " + str(detail)) if detail else ""))


def run_fake(name, env=None):
    p = subprocess.run([sys.executable, os.path.join(FAKE, name)], input="身份 测试",
                       capture_output=True, text=True, encoding="utf-8", env=env,
                       cwd=tempfile.gettempdir())   # 假 claude 会写 hello.py，别写进仓库
    return [json.loads(l) for l in p.stdout.splitlines() if l.strip()]


import runtimes as R

print("== A. Claude 事件翻译 ==")
tr = R.Translator("claude")
evs = [e for raw in run_fake("fake_claude") for e in tr.feed(raw)]
types = [e["type"] for e in evs]
ok(types[0] == "session" and evs[0]["sessionId"] == "claude-sess-1", "init → session 事件", evs[0])
ok("status" in types, "assistant 消息 → step_start")
tools = [e["tool"] for e in evs if e["type"] == "tool_call"]
ok(tools == ["bash", "write"], "工具名转成前端认得的小写名", tools)
finals = [e for e in evs if e["type"] == "final"]
ok(len(finals) == 1 and "Claude 成员" in finals[0]["text"], "result → 一条 final", finals)
ok(tr.usage["inputTokens"] == 100 and tr.usage["cacheReadTokens"] == 50, "用量累计", tr.usage)
ok(tr.finish() == [], "final 已发过，finish 不重复补发")

tr = R.Translator("claude")
out = tr.feed({"type": "result", "subtype": "error_max_turns", "is_error": True, "result": "too many"})
ok(any(e["type"] == "dsh_error" for e in out), "result 出错 → dsh_error", out)

# 真实样例（Windows 上 Claude Code 2.1.316 未登录时的输出，节选字段）
tr = R.Translator("claude")
real = [{"type": "system", "subtype": "init", "session_id": "S", "cwd": "C:\\tmp"},
        {"type": "assistant", "message": {"content": [{"type": "text", "text": "Not logged in · Please run /login"}]},
         "error": "authentication_failed", "is_api_error_message": True, "session_id": "S"},
        {"type": "result", "subtype": "success", "is_error": True, "result": "Not logged in · Please run /login",
         "session_id": "S", "usage": {"input_tokens": 0, "output_tokens": 0, "cache_read_input_tokens": 0}}]
out = [e for r in real for e in tr.feed(r)]
errs = [e for e in out if e["type"] == "dsh_error"]
ok(len(errs) == 1 and "login" in errs[0]["error"] and not any(e["type"] == "final" for e in out) and tr.finish() == [],
   "真实样例：未登录 → 只报一次错误，不再当正文重复发", [e["type"] for e in out])
ok(R._CLAUDE_TOOL_MAP.get("PowerShell") == "bash" and "PowerShell(agentnexus:*)" in R.CLAUDE_ALLOWED_TOOLS,
   "Windows 的 PowerShell 工具：显示为命令、默认放行 agentnexus")

print("\n== A2. Codex 事件翻译 ==")
tr = R.Translator("codex")
evs = [e for raw in run_fake("fake_codex") for e in tr.feed(raw)]
types = [e["type"] for e in evs]
ok(evs[0] == {"type": "session", "sessionId": "codex-thread-1"}, "thread.started → session", evs[0])
ok("thinking" in types, "reasoning → thinking")
ok([e["tool"] for e in evs if e["type"] == "tool_call"] == ["bash", "edit"], "命令 → bash、改文件 → edit")
ok(any(e["type"] == "tool_result" and e["status"] == "error" for e in evs), "命令失败 → tool_result error")
finals = [e for e in evs if e["type"] == "final"]
ok(len(finals) == 1 and finals[0]["text"] == "我是 Codex 成员。", "turn.completed → final", finals)
ok(tr.usage["totalTokens"] == 85, "用量累计", tr.usage)

tr = R.Translator("codex")
tr.feed({"type": "item.completed", "item": {"type": "agent_message", "text": "半截"}})
ok(tr.finish() == [{"type": "final", "text": "半截"}], "没等到 turn.completed 也补发 final")
out = R.Translator("codex").feed({"type": "turn.failed", "error": {"message": "quota"}})
ok(out and out[0]["type"] == "dsh_error" and "quota" in out[0]["error"], "turn.failed → dsh_error", out)

print("\n== B. 启动命令 ==")
c = R.build_cmd("claude", "")
ok("-p" in c and "stream-json" in c and "--resume" not in c, "claude 新会话", c)
c = R.build_cmd("claude", "S1")
ok(c[c.index("--resume") + 1] == "S1", "claude 续接 --resume", c)
c = R.build_cmd("codex", "")
ok(c[1:3] == ["exec", "--json"] and c[-1] == "-" and "resume" not in c, "codex 新会话：任务走 stdin", c)
c = R.build_cmd("codex", "T1")
ok(c[-3:] == ["resume", "T1", "-"], "codex 续接 exec resume <id> -", c)

print("\n== C. 端到端（假 CLI）==")
tmp = tempfile.mkdtemp(prefix="t31_")
log = os.path.join(tmp, "cli.log")
env = dict(os.environ)
env.update({"COLLAB_PROJECTS_ROOT": os.path.join(tmp, "projects"),
            "AGENTNEXUS_CLAUDE_CLI": os.path.join(FAKE, "fake_claude"),
            "AGENTNEXUS_CODEX_CLI": os.path.join(FAKE, "fake_codex"),
            "FAKE_CLI_LOG": log, "AGENTNEXUS_DSH_LOG": os.path.join(tmp, "dsh.log"),
            "HOME": tmp})
PORT = 18931
srv = subprocess.Popen([sys.executable, os.path.join(ROOT, "server.py"), str(PORT)], cwd=ROOT, env=env,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
U = "http://127.0.0.1:%d" % PORT


def post(path, body):
    req = urllib.request.Request(U + path, data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8")


def chat(agent, msg):
    raw = post("/api/dsh/chat?project=demo&agent=" + agent, {"message": msg})
    return [json.loads(l[6:]) for l in raw.splitlines() if l.startswith("data: ")]


try:
    for _ in range(50):
        try:
            urllib.request.urlopen(U + "/api/projects", timeout=1)
            break
        except Exception:
            time.sleep(0.2)
    post("/api/projects", {"project_name": "demo", "agents": [{"id": "user", "name": "我"}]})
    r1 = json.loads(post("/api/agents/invite?project=demo",
                         {"agent_id": "cc", "name": "Claude", "role": "规划", "entry_type": "claude"}))
    r2 = json.loads(post("/api/agents/invite?project=demo",
                         {"agent_id": "cx", "name": "Codex", "role": "执行", "entry_type": "codex"}))
    ok(r1.get("ok") and r2.get("ok"), "拉入 claude / codex 托管成员", (r1.get("message"), r2.get("message")))

    evs = chat("cc", "你是谁")
    finals = [e for e in evs if e.get("type") == "final"]
    ok(finals and "Claude 成员" in finals[-1]["text"], "Claude 卡片对话拿到回复", [e.get("type") for e in evs])
    ok(any(e.get("type") == "tool_call" for e in evs), "工具调用推到前端")
    evs = chat("cc", "继续")
    calls = [json.loads(l) for l in open(log, encoding="utf-8")]
    ok(len(calls) == 2 and "--resume" in calls[1]["argv"]
       and calls[1]["argv"][calls[1]["argv"].index("--resume") + 1] == "claude-sess-1",
       "第二轮带上会话 id 续接", calls[-1]["argv"] if calls else None)
    ok(all(c["has_anchor"] for c in calls), "任务文本里带着身份锚定（经 stdin 传入）")
    ok("--settings" in calls[0]["argv"] and "--allowedTools" not in calls[0]["argv"],
       "Claude 权限规则走 --settings 文件", calls[0]["argv"])

    evs = chat("cx", "你是谁")
    finals = [e for e in evs if e.get("type") == "final"]
    ok(finals and finals[-1]["text"] == "我是 Codex 成员。", "Codex 卡片对话拿到回复", [e.get("type") for e in evs])

    arts = json.load(open(os.path.join(tmp, "projects", "demo", "dsh_artifacts.json"), encoding="utf-8"))
    ok("hello.py" in json.dumps(arts), "Claude 写的文件登记为交付物", list(arts)[:3])

    board = json.loads(urllib.request.urlopen(U + "/api/board?project=demo").read().decode("utf-8"))
    cc = next(a for a in board["agents"] if a["id"] == "cc")
    ok(cc.get("entry_type") == "claude", "成员记录 entry_type=claude", cc.get("entry_type"))
finally:
    srv.terminate()
    srv.wait(timeout=10)
    shutil.rmtree(tmp, ignore_errors=True)

print("\n%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
