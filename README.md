# agent-hub

让 Claude Code、Codex、DeepSeek Harness 在同一个项目上分工协作、随时交接的本地看板。

基于 [AgentNexus](https://github.com/Zamesback/agent-nexus)（MIT）改造，主要增加：

- **群聊模式**：所有 agent 在一个群里，被 @ 才干活；Manager 拆任务并 @ 成员派活（`/chat.html`）
- **Windows 支持**（上游只支持 macOS/Linux）
- **托管 Claude Code / Codex**：在看板卡片里直接对话，被 @ 或派任务时自动唤醒（上游只能托管 DeepSeek Harness）
- DeepSeek Harness 改用官方 API 配置，路径与模型均可用环境变量设置

设计方案与进度见 [docs/DESIGN-agent-hub.md](docs/DESIGN-agent-hub.md)；Windows 安装与配置见 [WINDOWS.md](WINDOWS.md)。

上游原始文档：[README.upstream.md](README.upstream.md) · [README.upstream.zh.md](README.upstream.zh.md)

## 快速开始（Windows）

```bat
git clone https://github.com/zyyu1/agent-hub.git
cd agent-hub
start.bat
```

浏览器打开 http://localhost:8766/chat.html 进入群聊（项目总表在 http://localhost:8766 ）。需要 Python 3.8+；托管成员需要本机已安装并登录对应的命令行工具。

## 许可

MIT。上游版权归原作者所有，见 [LICENSE](LICENSE)。
