# 知乎与 Linux.do 社区搜索

## 选择搜索方式

1. 优先使用当前 Agent 会话实际提供的网页搜索能力。一次查询一个已选社区，限定 `site:zhihu.com` 或 `site:linux.do`。记录工具给出的标题、原帖链接、摘要和可得日期。有效零命中使用 `empty`，可在预算内调整关键词。结果范围外或格式不可用时，记录 `source_unavailable` 或 `format_error`。
2. 原生搜索缺失或受限时，可在用户明确授权后运行可选的 Playwright CLI。怀疑原生索引覆盖不足时，可用 `--cross-check` 复核一次有效零命中。遇到 Google 人机验证时会提醒用户手动处理。访问拒绝或登录提示会结束本次尝试。已有足够原生结果时可直接导入。
3. 两种路径受阻时，用户可以提供人工索引。填入查询词、社区键、标题、原帖 URL 和搜索摘要。使用 `manual` 记录人工导入，保留此前的后端记录。

## 安装与执行

只有使用浏览器回退时才需要安装以下依赖。支持有桌面的 Windows、macOS 和 Linux，具体系统版本和系统依赖以 [Playwright 官方文档](https://playwright.dev/python/docs/intro#system-requirements) 为准。Linux 缺少系统依赖时，可按官方说明运行 `python -m playwright install --with-deps chromium`。

```sh
python -m pip install -r requirements-browser.txt
python -m playwright install chromium
```

在仓库根目录执行以下命令。`--source` 接受 `zhihu` 或 `linuxdo`，`--query` 填原始查询词，CLI 自动限定域名。`--limit` 接受 1 至 20，默认 10。每个查询使用不同的输出文件。已有 Agent 记录时加 `--prior-index <索引文件>`。有效空结果的跨后端复核另加 `--cross-check`。

```sh
python -X utf8 -B -m research.browser_search --source zhihu --query "Python 类型标注" --limit 5 --out reports/my-study/zh-browser-index.json
python -X utf8 -B deep_web_research.py "Python 类型标注" --sources zhihu --index reports/my-study/zh-browser-index.json --out reports/my-study/zh-01
```

CLI 会在标准输出返回 JSON，其中 `status` 是机器可读状态，`count` 是符合域名和原帖格式的去重结果数，`path` 指向索引。`ok` 和 `empty` 退出码为 0，搜索失败为 1，参数错误为 2，中断为 130。安装缺失时会返回指引。即使搜索失败，也可将含状态的索引交给单轮 CLI 保存覆盖记录，再把 `evidence.json` 加入现有 `rounds.py` 清单。

配置目录位于 Windows 的 `%LOCALAPPDATA%\Deep-Web-Research\browser-profile`、macOS 的 `~/Library/Application Support/Deep-Web-Research/browser-profile` 或 Linux 的 `$XDG_DATA_HOME/deep-web-research/browser-profile`（默认 `~/.local/share`）。浏览器由项目启动并关闭，采用专用配置。日常浏览器的会话和配置与它独立。索引仅保存查询、状态和可见结果字段。

浏览器适配器默认使用 [Google 公开搜索页](https://developers.google.com/search/docs/monitor-debug/search-operators/all-search-site)。查询使用 `site:` 限定，标题和摘要取自可见的结果。对 Google 自身的结果跳转链接，仅提取地址中已有的原帖目标，再按社区和帖子格式验证。覆盖、页面结构和访问限制因查询与网络环境而异。每次导航超时 15 秒，仅在导航超时或网络错误时重试一次。有效空结果、网络超时、登录或验证、仅有范围外结果、无法解析页面及依赖缺失分别记录。

### 手动通过人机验证

检测到 Google 验证页时，CLI 立即向 stderr 输出 `action_required` JSON 事件，包含信源和等待秒数，并激活专用 Chromium 的验证标签页。Windows 会尝试播放一次系统提示音。由 Agent 启动时，Agent 应在进程仍在运行时把该事件转达给你。

请在显示验证的标签页操作。Google 返回原查询的结果页后，程序自动继续提取，无需重新提交命令。默认等待 120 秒。可用 `--verification-wait 300` 延长到 5 分钟，或者用 `--verification-wait 0` 在无人值守时立即记录拦截。最长可设 600 秒。超时或手动关闭标签页会保留 `verification_required`。正常输出仍是 stdout 上的一条最终 JSON。

### 联网验证记录

Windows 上使用独立 Chromium 实测 `site:zhihu.com 松鼠` 和 `site:linux.do 松鼠`，Google 两次都转到了 `/sorry/` 验证页面，记为 `verification_required`。此次未取得可导入的原帖。此前相同查询在 Bing 都得到范围外结果。macOS 和 Linux 尚未实测。

## 现有索引格式

```json
{
  "topic": "Python 类型标注",
  "results": {
    "zhihu": [
      {"url": "https://www.zhihu.com/question/123", "title": "标题示例", "snippet": "摘要示例"}
    ]
  },
  "search": {
    "zhihu": [
      {"backend": "agent", "query": "site:zhihu.com Python 类型标注", "status": "ok"}
    ]
  }
}
```

`topic` 须与单轮 CLI 的查询词一致。`results` 只列出当轮选中的社区。每条结果须有 `url`、`title` 和 `snippet`，工具有提供日期时可加 `date` 字符串。没有摘要时用空字符串。上面的链接和文字仅作格式示例。

旧索引可省略 `search`。新批次按顺序记录 `agent`、`playwright` 或 `manual`，`results` 对应最后一次尝试。`ok` 须至少有一条有效原帖，`empty` 和失败状态使用空数组。常见失败状态包括 `tool_unavailable`、`source_unavailable`、`format_error`、`permission_denied`、`network_error`、`timeout`、`verification_required`、`login_required`、`parse_error`、`dependency_missing`、`browser_missing`、`launch_failed` 和 `profile_busy`。人工索引保留为 `公开索引`。搜索摘要只用于发现线索，读过并保存的原文需单独记录。

合并报告会保留每个批次的查询、后端与状态。一个批次至少占一轮，两个后端都尝试查询时占两轮。缺工具、浏览器未安装或启动失败等查询前状态不额外占轮次。网络重试属于同一个浏览器查询。
