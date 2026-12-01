#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""T32：群聊模式（agent-hub 新增）

规则：
  - 不 @ 的消息谁都不叫醒
  - 用户的 @ 叫醒被点名的成员
  - Manager 被叫醒后，回复里 @ 到谁就叫醒谁
  - 其他成员的 @ 不叫醒任何人
  - 被叫醒的成员拿到的提示里带角色说明和最近群聊记录
  - 托管 Codex 用独立 CODEX_HOME
用 tests/fake_cli 里的假 claude（当 Manager）/ 假 codex（当执行者）跑真实服务。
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


tmp = tempfile.mkdtemp(prefix="t32_")
log = os.path.join(tmp, "cli.log")
codex_home = os.path.join(tmp, "codex-home")
env = dict(os.environ)
env.update({"COLLAB_PROJECTS_ROOT": os.path.join(tmp, "projects"),
            "AGENTNEXUS_CLAUDE_CLI": os.path.join(FAKE, "fake_claude"),
            "AGENTNEXUS_CODEX_CLI": os.path.join(FAKE, "fake_codex"),
            "AGENTNEXUS_CODEX_HOME": codex_home,
            "FAKE_CLI_LOG": log, "FAKE_DISPATCH_TO": "cx",
            "AGENTNEXUS_DSH_LOG": os.path.join(tmp, "dsh.log"), "HOME": tmp})
PORT = 18932
srv = subprocess.Popen([sys.executable, os.path.join(ROOT, "server.py"), str(PORT)], cwd=ROOT, env=env,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
U = "http://127.0.0.1:%d" % PORT


def post(path, body):
    req = urllib.request.Request(U + path, data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def get(path):
    with urllib.request.urlopen(U + path, timeout=30) as r:
        return r.read().decode("utf-8")


def msgs():
    return json.loads(get("/api/board?project=demo"))["messages"]


def calls():
    if not os.path.exists(log):
        return []
    return [json.loads(l) for l in open(log, encoding="utf-8") if l.strip()]


def wait_for(pred, timeout=15):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if pred():
            return True
        time.sleep(0.3)
    return False


try:
    for _ in range(50):
        try:
            get("/api/projects")
            break
        except Exception:
            time.sleep(0.2)
    post("/api/projects", {"project_name": "demo", "agents": [{"id": "user", "name": "我"}]})
    post("/api/agents/invite?project=demo", {"agent_id": "cc", "name": "经理", "role": "Manager", "entry_type": "claude"})
    post("/api/agents/invite?project=demo", {"agent_id": "cx", "name": "执行", "role": "写代码", "entry_type": "codex"})

    print("== A. Manager 设置 ==")
    ok(json.loads(get("/api/group?project=demo"))["manager"] == "", "默认没有 Manager")
    r = post("/api/group/manager?project=demo", {"agent_id": "cc"})
    ok(r.get("manager") == "cc", "设为 Manager", r)

    print("\n== B. 不 @ 的消息谁都不叫醒 ==")
    post("/api/messages?project=demo", {"sender": "user", "content": "大家好，今天先不开工"})
    time.sleep(3)
    ok(calls() == [], "没有任何成员被启动", calls())

    print("\n== C. 用户 @Manager → Manager 派活 → 执行者被叫醒 ==")
    post("/api/messages?project=demo", {"sender": "user", "content": "@cc 帮我做个 hello world"})
    ok(wait_for(lambda: any(m.get("sender") == "cx" for m in msgs())), "执行者的汇报出现在群里",
       [(m.get("sender"), m.get("content")) for m in msgs()][-4:])
    ms = msgs()
    mgr_reply = [m for m in ms if m.get("sender") == "cc"]
    ok(mgr_reply and "@cx" in mgr_reply[-1]["content"], "Manager 的回复里 @ 了执行者", mgr_reply[-1:])
    cs = calls()
    ok(len(cs) == 2, "一共启动两次：Manager 一次、执行者一次", len(cs))
    ok(cs and cs[0]["is_manager"] and cs[0]["is_group"], "Manager 拿到的是 Manager 提示 + 群聊记录", cs[:1])
    ok(len(cs) > 1 and not cs[1]["is_manager"] and cs[1]["is_group"], "执行者拿到的是成员提示 + 群聊记录", cs[1:2])
    ok(len(cs) > 1 and cs[1]["codex_home"] == codex_home, "托管 Codex 用独立 CODEX_HOME", cs[1:2])

    print("\n== D. 非 Manager 成员的 @ 不叫醒人 ==")
    n = len(calls())
    post("/api/messages?project=demo", {"sender": "cx", "content": "@cc 我做完了，你来验收"})
    time.sleep(3)
    ok(len(calls()) == n, "执行者 @Manager 不会叫醒 Manager", len(calls()) - n)

    print("\n== E. 用户直接 @ 某个成员聊天，只叫醒他 ==")
    n = len(calls())
    post("/api/messages?project=demo", {"sender": "user", "content": "@cx 你刚才用的什么语言？"})
    ok(wait_for(lambda: len(calls()) == n + 1), "只启动了被 @ 的执行者")
    time.sleep(2)
    ok(len(calls()) == n + 1, "没有连带叫醒 Manager", len(calls()) - n)

    print("\n== F. 群聊页面 ==")
    html = get("/chat.html")
    ok("群聊" in html and "/api/group/manager" in html, "chat.html 可以访问")
finally:
    srv.terminate()
    srv.wait(timeout=10)
    shutil.rmtree(tmp, ignore_errors=True)

print("\n%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
