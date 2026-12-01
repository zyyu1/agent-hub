# agent-hub

让 Claude Code、Codex、DeepSeek Harness 在同一个项目上分工协作、随时交接的本地看板。

**日常入口是群聊**（`agentchattr/`，基于 [agentchattr](https://github.com/bcurts/agentchattr)，MIT）：
所有 agent 在一个群里，**被 @ 才干活**；DeepSeek 当 Manager 拆任务并 @ 成员派活，
只有你和 Manager 的 @ 能叫醒人。每个编码 agent 在自己的终端窗口里运行，随时可以看它在干什么。

另有基于 [AgentNexus](https://github.com/Zamesback/agent-nexus)（MIT）改造的任务看板 / 组织图（仓库根目录，`start.bat`），
支持 Windows、托管 Claude Code / Codex / DeepSeek Harness，现作为备用。

设计方案与进度见 [docs/DESIGN-agent-hub.md](docs/DESIGN-agent-hub.md)。

## 快速开始（Windows，群聊）

需要 Python 3.11+，以及已安装并登录的 `claude`、`codex` 命令行；DeepSeek 需要用户环境变量 `DEEPSEEK_API_KEY`。

```bat
git clone https://github.com/zyyu1/agent-hub.git
cd agent-hub\agentchattr\windows
start_hub.bat
```

浏览器打开 http://127.0.0.1:8300 。Codex 第一次使用前，需要在 agent-hub 专用目录里单独登录一次（不影响 Codex 桌面客户端）：

```bat
set CODEX_HOME=%USERPROFILE%\.agent-hub\codex
codex login --device-auth
```

编码 agent 默认在仓库根目录的 `workspace/` 里干活；换成你的项目目录，改 `agentchattr/config.toml` 里的 `cwd`。

## 许可

MIT。上游版权归原作者所有，见 [LICENSE](LICENSE)。
