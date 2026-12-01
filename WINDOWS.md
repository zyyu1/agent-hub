# Windows 使用说明（本地改版）

上游 AgentNexus 只支持 macOS/Linux。本分支 `windows-compat` 做了以下改动：

| 改动 | 位置 |
|---|---|
| `fcntl` 文件锁 → Windows 用 `msvcrt` 锁（读写都用排他锁） | `server.py` `file_lock()` |
| `os.killpg` → Windows 用 `taskkill /T /F` 杀进程树 | `server.py` `_kill_tree()` |
| 审批桥插件软链 → Windows 用目录联接 junction（免管理员） | `server.py` `_link_dir()` |
| 项目数据目录默认放在仓库旁边的 `agent-nexus-projects/` | `PROJECTS_ROOT` |
| `DSH_CLI` / `DSH_PROFILE_TEMPLATE` 可用环境变量覆盖 | `server.py` |
| `/tmp` 在 Windows 解析成 `C:\tmp`，启动时自动创建 | `server.py` 顶部 |
| CLI 引导词：每条命令带 `--name`，修正 `--agent`/`--msg` 参数错误，不再让被拉入的成员重复 onboard | `server.py` `invite_agent()` |
| 新增 `start.bat`、`tools/agentnexus.cmd` | — |

已验证：上游 Python 回归测试在 Linux 上通过（`t21` 的 5 项失败是上游原有问题）。**Windows 上的实际运行尚未验证。**

## 1. 启动看板

双击 `start.bat`，或：

```bat
cd %USERPROFILE%\source\agent-nexus
set PYTHONUTF8=1
python server.py 8766
```

浏览器打开 http://localhost:8766

## 2. 让 CLI 命令全局可用

把 `%USERPROFILE%\source\agent-nexus\tools` 加进用户 PATH，之后任何终端里都能用 `agentnexus ...`。

## 3. 建项目、拉成员

在网页里新建项目，然后在组织视图「拉人进班子」：

| 成员 ID | 角色 | 接入方式 |
|---|---|---|
| `claude` | 规划者：拆任务、审查验收 | CLI |
| `codex` | 执行者：写代码 | CLI |
| `dsh` | 执行/调研 | 托管 dsh（见第 5 步） |

拉入时会生成一段引导词。

## 4. 接入 Claude Code 和 Codex

- **Claude Code**：把 `claude` 的引导词贴进工作目录的 `CLAUDE.md`
- **Codex**：把 `codex` 的引导词贴进工作目录的 `AGENTS.md`

CLI 模式下看板**不能主动叫醒**它们。开工时对它说「看一下看板，干你名下的活」；它会自己跑 `agentnexus my-tasks / claim / update`。

任务的创建方式：由规划者（claude）按引导词里的「看板 JSON 红线」往 `collab_board.json` 的 `tasks` 里追加。

## 5. DeepSeek harness 托管

前提：`npm install -g @deepseek-ai/dsh`，并把 DeepSeek 开放平台的 API key 设为用户环境变量 `DEEPSEEK_API_KEY`。

`start.bat` 已设置：`DSH_CLI`（npm 全局安装的 bin.js）、`DSH_PROFILE_TEMPLATE=agentnexus-dsh`、`DSH_PROVIDER=deepseek-official`、`DSH_DEFAULT_MODEL=deepseek-flash`。

模板 profile 由 headless 模板复制而来，文件里必须包含身份标题「【你的身份 · 每次开口前先确认】」（否则服务端会反复重建成员 profile）。

暂未接入审批桥插件：托管成员遇到需要审批的操作会被直接拒绝（安全默认）。
