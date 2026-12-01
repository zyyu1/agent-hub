# agent-hub 设计方案

> 状态：v0.1（2026-12-01）。基于 AgentNexus（MIT）改造，本文是后续开发的唯一依据；改方案先改这份文档。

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

测试：`python tests/t31_cli_runtimes_test.py`（新增）；上游回归套件仍全部通过，`t21_turn_budget` 的 5 项失败为上游原有。

## 5. 权限模型（托管成员）

后台进程没人能点「批准」，所以事先划定范围，超出即拒绝：

| runtime | 默认范围 | 调整方式 |
|---|---|---|
| dsh | headless 默认权限预设；需审批的操作直接拒绝（未接审批桥） | 后续接入 `tools/approval-bridge` |
| Claude Code | 只放行 `agentnexus` 命令 + 读写文件（`acceptEdits`） | `AGENTNEXUS_CLAUDE_ALLOWED_TOOLS` |
| Codex | 沙箱 `workspace-write`：只能写工作区 | `AGENTNEXUS_CODEX_SANDBOX` |

## 6. 已知问题与风险

1. **Codex 命令行与桌面客户端共用登录文件** `~/.codex/auth.json`：在命令行登录会影响客户端登录状态。Codex 托管在解决这个冲突之前**暂停**（可选方向：给托管进程单独的 `CODEX_HOME`）。
2. Windows 本机 1455 端口被系统保留时，Codex 浏览器登录失败（`os error 10013`）；设备码登录 `codex login --device-auth` 可绕开。
3. Claude Code 命令行需单独登录（与桌面客户端不共享登录态）。
4. 托管会话与桌面客户端里的对话互不相通。
5. 引导词与身份锚定里仍有上游作者的称呼（Zames），待改为可配置的「负责人」名称。

## 7. 下一步（按优先级）

1. **真实环境验收**：Windows 上分别完成 dsh / Claude Code 托管一轮（卡片对话 + 被 @ 唤醒 + 写回看板）。
2. **Codex 隔离登录**：托管 Codex 使用独立 `CODEX_HOME`，不碰客户端登录；确认后恢复 Codex 托管。
3. **收工 / 开工交接**（对应目标 3、4）：在现有 `protocol` 与 `handoff` 基础上，定义交接记录格式（需求 / 进度 / 下一位要读的文件清单），并让三种 runtime 的身份锚定都读它。
4. 负责人名称可配置，去掉上游硬编码称呼。
5. dsh 审批桥在 Windows 上接通。

## 8. 约定

- 先完成最小可用范围，再扩展；未实测的功能在文档里明确标注。
- 改动尽量局部，保留上游结构，方便以后合并上游更新。
- 上传前检查：不提交本机用户名、路径、邮箱、密钥。
