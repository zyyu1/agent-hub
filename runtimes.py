# -*- coding: utf-8 -*-
"""
托管 runtime：Claude Code / Codex CLI（Windows 本地改版新增）

server.py 原本只会托管 dsh。这里把另外两种本地 CLI 的
  ① 启动命令  ② 输出事件（NDJSON）
翻译成看板已经认得的事件格式（session / status / tool_call / tool_result /
thinking / text / final / dsh_error），这样聊天卡片、自动唤醒、讨论室都不用改。

本文件只做纯翻译，不起进程，方便单独测试。
"""
import os
import shutil

RUNTIMES = ("claude", "codex")

# ---- 可用环境变量覆盖的配置 ----
# Claude Code：-p 模式不能弹窗问权限，只能事先放行。默认放行看板命令 + 读写文件。
CLAUDE_PERMISSION_MODE = os.environ.get("AGENTNEXUS_CLAUDE_PERMISSION_MODE", "acceptEdits")
CLAUDE_ALLOWED_TOOLS = os.environ.get(
    "AGENTNEXUS_CLAUDE_ALLOWED_TOOLS",
    "Bash(agentnexus:*),PowerShell(agentnexus:*),Read,Edit,Write,Glob,Grep")   # Windows 版有 PowerShell 工具
CLAUDE_MODEL = os.environ.get("AGENTNEXUS_CLAUDE_MODEL", "")
# Codex：exec 模式没有人能批准，只能靠沙箱限定范围
CODEX_SANDBOX = os.environ.get("AGENTNEXUS_CODEX_SANDBOX", "workspace-write")
CODEX_MODEL = os.environ.get("AGENTNEXUS_CODEX_MODEL", "")

LABELS = {"claude": "Claude Code", "codex": "Codex"}

# Codex 命令行和桌面客户端默认共用 ~/.codex（含登录文件 auth.json）。看板托管的 Codex
# 改用独立目录，登录、会话都放在这里，不影响客户端。首次使用需在这个目录下单独登录一次：
#   $env:CODEX_HOME = "$env:USERPROFILE\.agent-hub\codex"; codex login --device-auth
CODEX_HOME = os.environ.get("AGENTNEXUS_CODEX_HOME",
                            os.path.join(os.path.expanduser("~"), ".agent-hub", "codex"))


def runtime_env(runtime):
    """托管进程的环境变量：Codex 指向独立的 CODEX_HOME"""
    env = dict(os.environ)
    if runtime == "codex":
        os.makedirs(CODEX_HOME, exist_ok=True)
        env["CODEX_HOME"] = CODEX_HOME
    return env


def find_cli(runtime):
    """找 CLI 可执行文件。Windows 上 npm 装的是 claude.cmd / codex.cmd，
    shutil.which 会带上扩展名返回完整路径，Popen 才能直接启动。"""
    env_key = "AGENTNEXUS_%s_CLI" % runtime.upper()
    p = os.environ.get(env_key, "").strip()
    if p:
        return p
    return shutil.which(runtime) or runtime


def build_cmd(runtime, session_id=""):
    """返回启动命令（列表）。任务文本一律走 stdin，避开 Windows 命令行转义和长度限制。"""
    exe = find_cli(runtime)
    if runtime == "claude":
        cmd = [exe, "-p", "--output-format", "stream-json", "--verbose",
               "--permission-mode", CLAUDE_PERMISSION_MODE]
        if CLAUDE_ALLOWED_TOOLS:
            cmd += ["--allowedTools", CLAUDE_ALLOWED_TOOLS]
        if CLAUDE_MODEL:
            cmd += ["--model", CLAUDE_MODEL]
        if session_id:
            cmd += ["--resume", session_id]
        return cmd
    if runtime == "codex":
        cmd = [exe, "exec", "--json", "--skip-git-repo-check", "--sandbox", CODEX_SANDBOX]
        if CODEX_MODEL:
            cmd += ["--model", CODEX_MODEL]
        if session_id:
            cmd += ["resume", session_id]
        cmd.append("-")   # 「-」= 从 stdin 读任务
        return cmd
    raise ValueError("未知 runtime: %s" % runtime)


# Claude Code 工具名 → 看板前端认得的小写名（决定图标和「它在干什么」的展示）
_CLAUDE_TOOL_MAP = {"Bash": "bash", "PowerShell": "bash", "Edit": "edit", "MultiEdit": "edit", "Write": "write",
                    "Read": "read", "Grep": "grep", "Glob": "glob", "WebFetch": "web_fetch",
                    "WebSearch": "web_search", "NotebookEdit": "edit"}


def _text_of(content):
    """tool_result 的 content 可能是字符串，也可能是 [{type:text,text:..}] 列表"""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        out = []
        for c in content:
            if isinstance(c, dict) and c.get("type") == "text":
                out.append(c.get("text") or "")
        return "\n".join(out)
    return ""


class Translator:
    """把一条 CLI 事件翻成 0..n 条看板事件。实例按「一轮」创建，内部记步数和累计文本。"""

    def __init__(self, runtime):
        self.runtime = runtime
        self.step = 0
        self.text = ""            # 本轮到目前为止的回复正文
        self.final_sent = False
        self.session_id = ""
        self.usage = {"inputTokens": 0, "outputTokens": 0, "cacheReadTokens": 0, "totalTokens": 0}
        self.error = ""

    def feed(self, ev):
        if not isinstance(ev, dict):
            return []
        if self.runtime == "claude":
            return self._claude(ev)
        return self._codex(ev)

    def finish(self):
        """进程结束时调用：有正文但还没发 final（例如被 watchdog 截断）就补发一条"""
        if not self.final_sent and self.text:
            self.final_sent = True
            return [{"type": "final", "text": self.text}]
        return []

    def _step(self):
        self.step += 1
        return {"type": "status", "phase": "step_start", "step": self.step}

    # ---------------- Claude Code（claude -p --output-format stream-json） ----------------
    def _claude(self, ev):
        t = ev.get("type")
        out = []
        if t == "system" and ev.get("subtype") == "init":
            self.session_id = ev.get("session_id") or self.session_id
            out.append({"type": "session", "sessionId": self.session_id, "cwd": ev.get("cwd")})
        elif t == "assistant":
            msg = ev.get("message") or {}
            out.append(self._step())
            for c in msg.get("content") or []:
                if not isinstance(c, dict):
                    continue
                ct = c.get("type")
                if ct == "text" and c.get("text"):
                    self.text = (self.text + "\n\n" + c["text"]).strip() if self.text else c["text"]
                    out.append({"type": "text", "text": self.text})
                elif ct == "thinking" and c.get("thinking"):
                    out.append({"type": "thinking", "text": c["thinking"]})
                elif ct == "tool_use":
                    name = c.get("name") or "tool"
                    out.append({"type": "tool_call", "tool": _CLAUDE_TOOL_MAP.get(name, name.lower()),
                                "input": c.get("input") or {}})
        elif t == "user":
            msg = ev.get("message") or {}
            for c in msg.get("content") or []:
                if isinstance(c, dict) and c.get("type") == "tool_result" and c.get("is_error"):
                    out.append({"type": "tool_result", "status": "error",
                                "result": _text_of(c.get("content"))[:500]})
        elif t == "result":
            self.session_id = ev.get("session_id") or self.session_id
            u = ev.get("usage") or {}
            self.usage["inputTokens"] += int(u.get("input_tokens") or 0)
            self.usage["outputTokens"] += int(u.get("output_tokens") or 0)
            self.usage["cacheReadTokens"] += int(u.get("cache_read_input_tokens") or 0)
            self.usage["totalTokens"] = self.usage["inputTokens"] + self.usage["outputTokens"]
            if ev.get("is_error") or (ev.get("subtype") or "success") != "success":
                self.error = str(ev.get("result") or ev.get("subtype") or "Claude Code 执行失败")
                out.append({"type": "dsh_error", "error": "Claude Code：" + self.error[:300]})
            if self.error:
                # 出错时只发 dsh_error（例如未登录），不再把同一句话当成正文再发一遍
                self.final_sent = True
                return out
            # result 字段是最后一段正文；没有就用累计的
            final = ev.get("result") if isinstance(ev.get("result"), str) else ""
            final = final or self.text
            if final:
                self.text = final
                self.final_sent = True
                out.append({"type": "final", "text": final, "usage": dict(self.usage)})
        return out

    # ---------------- Codex（codex exec --json） ----------------
    def _codex(self, ev):
        t = ev.get("type")
        out = []
        if t == "thread.started":
            self.session_id = ev.get("thread_id") or self.session_id
            out.append({"type": "session", "sessionId": self.session_id})
        elif t in ("item.started", "item.completed"):
            item = ev.get("item") or {}
            it = item.get("type")
            if t == "item.started" and it == "command_execution":
                out.append(self._step())
                out.append({"type": "tool_call", "tool": "bash",
                            "input": {"command": item.get("command") or ""}})
            elif t == "item.completed" and it == "command_execution":
                code = item.get("exit_code")
                if code not in (None, 0) or item.get("status") == "failed":
                    out.append({"type": "tool_result", "status": "error",
                                "result": (item.get("aggregated_output") or "")[-500:]})
            elif t == "item.completed" and it == "file_change":
                out.append(self._step())
                for ch in item.get("changes") or []:
                    if isinstance(ch, dict) and ch.get("path"):
                        out.append({"type": "tool_call", "tool": "edit",
                                    "input": {"file_path": ch["path"]}})
            elif t == "item.completed" and it == "reasoning" and item.get("text"):
                out.append({"type": "thinking", "text": item["text"]})
            elif t == "item.completed" and it == "agent_message" and item.get("text"):
                self.text = (self.text + "\n\n" + item["text"]).strip() if self.text else item["text"]
                out.append({"type": "text", "text": self.text})
            elif t == "item.completed" and it == "error" and item.get("message"):
                out.append({"type": "dsh_error", "error": "Codex：" + str(item["message"])[:300]})
        elif t == "turn.completed":
            u = ev.get("usage") or {}
            self.usage["inputTokens"] += int(u.get("input_tokens") or 0)
            self.usage["outputTokens"] += int(u.get("output_tokens") or 0)
            self.usage["cacheReadTokens"] += int(u.get("cached_input_tokens") or 0)
            self.usage["totalTokens"] = self.usage["inputTokens"] + self.usage["outputTokens"]
            if self.text:
                self.final_sent = True
                out.append({"type": "final", "text": self.text, "usage": dict(self.usage)})
        elif t in ("turn.failed", "error"):
            err = ev.get("error") if isinstance(ev.get("error"), dict) else {}
            self.error = str(err.get("message") or ev.get("message") or "Codex 执行失败")
            out.append({"type": "dsh_error", "error": "Codex：" + self.error[:300]})
        return out
