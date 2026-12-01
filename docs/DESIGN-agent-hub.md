# agent-hub 设计方案

> 状态：v0.3（2026-12-01，群聊层改用 agentchattr）。基于 AgentNexus（MIT）改造，本文是后续开发的唯一依据；改方案先改这份文档。

## 1. 目标

在同一个项目上，让多个编码 Agent（Claude Code、Codex、DeepSeek Harness）**分工协作、随时交接**：

1. 一个人做决策，Agent 分角色干活（规划 / 执行 / 调研 / 审查）。
2. 进度、需求、决策都落在**一份共享状态**里，任何 Agent 接手时只读这份状态就能继续。
3. 「收工」时当前 Agent 把需求与进度写回共享状态；「开工」时下一个 Agent 读取它需要的那部分（技能、需求、进度、指定文件）继续干。
4. 项目之间互相隔离；交接记录里写明下一位要读的具体文件，避免整仓灌给它。

非目标（暂不做）：云端部署、多人协作、权限体系。

## 2. 基础选型

调研后选用 [AgentNexus](https://github.com/Zamesback/agent-nexus)（原名 agent-collab-board，MIT 协议）：

- 零依赖：Python 标准库 + 单个 `collab_board.json` 作为共享状态（任务 / 消息 / 决策 / 协议）。
- 已有：组织图、任务看板、讨论室、开工/收工协议（`protocol.mode`）、交付物登记、自动 git 提交。
- 接入方式：托管（看板直接拉起进程）/ API / CLI / 引导词。

上游只支持 macOS/Linux，托管只支持 dsh，且写死了作者本机路径——这些是本仓库的改造重点。

## 3. 当前架构

```
浏览器（组织图 / 看板 / 讨论室）
        │ HTTP + SSE
server.py ──────────────── collab_board.json（每个项目一份，自动 git 提交）
   │
   ├─ 托管成员：_dsh_run() ── 按成员 runtime 分流
   │      ├─ dsh    → node dsh/lib/bin.js --profile … --json（headless）
   │      ├─ claude → claude -p --output-format stream-json  ┐ runtimes.py 把输出
   │      └─ codex  → codex exec --json                      ┘ 翻译成看板事件
   │
   └─ CLI 成员：agentnexus 命令（status / claim / update / handoff …）
```

托管成员的三条入口都走 `_dsh_run()`：卡片对话、被 @ / 派任务自动唤醒、讨论室轮流发言。所以新增一种 runtime 只需实现「启动命令 + 事件翻译」。

看板事件（前端已认得）：`session` `status(step_start)` `tool_call` `tool_result` `thinking` `text` `final` `dsh_error`。

## 3.4 v0.3 调整：群聊层改用 agentchattr

调研 GitHub 后，群聊这一层改为直接使用 [agentchattr](https://github.com/bcurts/agentchattr)（MIT，约 1.6k star，原生支持 Windows），代码放在 `agentchattr/`（上游 `ff8d22e`，导入提交未改动，改动见后续提交）。

| 方面 | agentchattr 现成提供 | agent-hub 的改动 |
|---|---|---|
| 群聊界面、频道、任务（Jobs）、会话模板 | ✓ | — |
| 只有 @ 才叫醒（`routing.default = "none"`） | ✓ | — |
| 防循环（`max_agent_hops`） | ✓ | 保留，Manager 也受此限制 |
| **只有 Manager 的 @ 能叫醒其他 agent** | ✗（任何 agent 都能 @） | `router.py` 加 `manager_checker`；Manager 来自 `config.toml` 的 `[routing] manager`，或界面上把角色设为 Manager / 经理 |
| DeepSeek 当 Manager | 有通用 API agent | `config.toml` 新增 `[agents.deepseek]`（官方 API、`deepseek-flash`、中文 Manager 提示词）+ `windows/start_deepseek.bat` |
| Codex 不影响桌面客户端登录 | ✗ | `windows/start_codex_hub.bat` 设置独立 `CODEX_HOME`（agentchattr 用 `-c` 参数接 MCP，不写 `~/.codex`） |
| 一键启动整个团队 | ✗ | `windows/start_hub.bat`：起服务 + DeepSeek / Claude / Codex 各开一个窗口 |
| 编码 agent 的工作目录 | 上游默认 `..` | 改为仓库根目录下 `workspace/` |

与 v0.2 自研群聊的区别：agentchattr 把 agent 放在**各自可见的终端窗口**里运行，通过往终端输入提示来叫醒（Windows 上用 `WriteConsoleInput`）；v0.2 是后台无窗口运行。v0.2 的 `chat.html` 与托管代码保留，作为备用。

验证情况：路由规则 14 项新测试 + 上游路由测试通过；`_hub_managers` 单独验证通过；全部文件可编译。**上游完整测试与服务端联调未运行**（开发环境无法安装 fastapi 等依赖），需在 Windows 上实测。

## 3.5 群聊模式（v0.2，自研版，现为备用）

把协作简化成「公司群」：所有成员在一个群里，**被 @ 才干活**。入口：`http://localhost:8766/chat.html`。

| 规则 | 说明 |
|---|---|
| 不 @ 的消息 | 只留在群里，谁都不叫醒 |
| 用户 @ 某成员 | 只叫醒被 @ 的成员（例如和设计 agent 单独聊，不会惊动别人） |
| Manager | 每个项目指定一位（群聊页左侧「设为 Manager」，存于 `project_config.json` 的 `group.manager`）。被叫醒后拆任务，在回复里 @ 成员派活，**它的 @ 会叫醒被点名的人** |
| 其他成员的 @ | 不叫醒任何人（防止互相 @ 成循环）；干完在群里汇报，由用户或 Manager 决定下一步 |
| 唤醒内容 | 按角色给不同提示（Manager：拆任务派活、自己不写代码；成员：只做点名给自己的部分、做完汇报），并附带群成员名单和最近 12 条群聊记录，成员不用自己去查看板 |

既有的节流（每成员 / 每项目滚动窗口上限）、收工态不唤醒、只认最近消息等防护继续生效。

角色分配（当前约定）：Manager = DeepSeek，设计 = Claude Code，执行 = Codex。

实现：`server.py` 中 `_group_manager` / `_can_dispatch` / `_group_dispatch_from_reply` / `_group_context_block`；页面 `chat.html`；测试 `tests/t32_group_chat_test.py`（13 项，假 CLI 端到端）。

## 4. 本仓库相对上游的改动

| 编号 | 改动 | 验证情况 |
|---|---|---|
| W1 | Windows 兼容：`msvcrt` 文件锁、`taskkill` 杀进程树、junction 代替软链、`/tmp` 自动创建、`start.bat` / `agentnexus.cmd` | Linux 回归测试通过；Windows 上服务已实际启动、建项目成功 |
| W2 | 路径与配置去硬编码：`COLLAB_PROJECTS_ROOT`、`DSH_CLI`、`DSH_PROFILE_TEMPLATE`、`DSH_PROVIDER`、`DSH_DEFAULT_MODEL` 可用环境变量设置 | 测试通过 |
| W3 | CLI 引导词修正：每条命令带 `--name`（同机多 Agent 共用身份文件），修正不存在的 `--agent` / `--msg` 参数 | 端到端走通 claim → review → accept |
| D1 | dsh 托管改用 DeepSeek 官方 API（`deepseek-official`）+ headless 模板 profile | Windows 上 headless 实测有回复；看板托管一轮**未实测** |
| R1 | 新增 `runtimes.py`：托管 Claude Code / Codex，卡片对话、会话续接、自动唤醒、交付物登记 | 假 CLI 端到端 30 项通过；Claude 事件格式已用真实输出核对；**真实托管一轮未实测** |
| R2 | Windows 上 Claude Code 的 `PowerShell` 工具：显示为命令、默认放行 `agentnexus` | 测试通过 |
| F1 | 修复：Windows 上没有 `pkill`，dsh 每轮启动会报错 | 代码修复，未在 Windows 实测 |
| G1 | 群聊模式：Manager 派活、只有用户和 Manager 的 @ 能叫醒人、唤醒附带群聊记录、群聊页 `chat.html` | 假 CLI 端到端 13 项通过；**真实环境未实测** |
| C1 | 托管 Codex 使用独立 `CODEX_HOME`（默认 `~/.agent-hub/codex`），不读写客户端的 `~/.codex` | 测试确认环境变量已传入；真实登录未实测 |

测试：`python tests/t31_cli_runtimes_test.py`（新增）；上游回归套件仍全部通过，`t21_turn_budget` 的 5 项失败为上游原有。

## 5. 权限模型（托管成员）

后台进程没人能点「批准」，所以事先划定范围，超出即拒绝：

| runtime | 默认范围 | 调整方式 |
|---|---|---|
| dsh | headless 默认权限预设；需审批的操作直接拒绝（未接审批桥） | 后续接入 `tools/approval-bridge` |
| Claude Code | 只放行 `agentnexus` 命令 + 读写文件（`acceptEdits`） | `AGENTNEXUS_CLAUDE_ALLOWED_TOOLS` |
| Codex | 沙箱 `workspace-write`：只能写工作区 | `AGENTNEXUS_CODEX_SANDBOX` |

## 6. 已知问题与风险

1. **Codex 命令行与桌面客户端默认共用登录文件** `~/.codex/auth.json`：在命令行登录会影响客户端。v0.2 起托管 Codex 改用独立 `CODEX_HOME`；首次需在该目录下单独登录：`$env:CODEX_HOME="$env:USERPROFILE\.agent-hub\codex"; codex login --device-auth`（**务必先设好 CODEX_HOME 再登录**）。
2. Windows 本机 1455 端口被系统保留时，Codex 浏览器登录失败（`os error 10013`）；设备码登录 `codex login --device-auth` 可绕开。
3. Claude Code 命令行需单独登录（与桌面客户端不共享登录态）。
4. 托管会话与桌面客户端里的对话互不相通。
5. 引导词与身份锚定里仍有上游作者的称呼（Zames），待改为可配置的「负责人」名称。

## 7. 下一步（按优先级）

1. **真实环境验收（agentchattr 群聊）**：Windows 上 `start_hub.bat` → 跑通「@claude 聊天不惊动别人」「@deepseek 发任务 → 派活 → 执行汇报」「codex @deepseek 不会叫醒它」三条流程。
2. **Codex 隔离登录验收**：在独立 `CODEX_HOME` 下登录，确认桌面客户端登录不受影响。
3. **收工 / 开工交接**（对应目标 3、4）：在现有 `protocol` 与 `handoff` 基础上，定义交接记录格式（需求 / 进度 / 下一位要读的文件清单），并让三种 runtime 的身份锚定都读它。
4. 负责人名称可配置，去掉上游硬编码称呼。
5. dsh 审批桥在 Windows 上接通。

## 8. 约定

- 先完成最小可用范围，再扩展；未实测的功能在文档里明确标注。
- 改动尽量局部，保留上游结构，方便以后合并上游更新。
- 上传前检查：不提交本机用户名、路径、邮箱、密钥。
