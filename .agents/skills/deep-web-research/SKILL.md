---
name: deep-web-research
description: 按用户选定的信源分轮调查、核对证据，并在本机生成带来源链接的报告。
---

从当前仓库根目录读取 `SKILL.md`，按其中的工作流执行调查。使用此克隆中的脚本，并将本次调查文件写入 `reports/` 下的新目录。

知乎和 Linux.do 先检查当前会话实际提供的网页搜索能力。原生搜索受限时，可经明确授权调用项目的可选 Playwright CLI。收到 `action_required` 事件时立即提醒用户在独立 Chromium 中手动处理，并保持进程运行。两者都不可用时接受人工索引。保留每次尝试的后端和状态，使用 `--index` 生成报告，摘要仅作线索。详见 `docs/community-search.md`。
