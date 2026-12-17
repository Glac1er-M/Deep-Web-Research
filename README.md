# Deep-Web-Research 0.4 · 多轮检索与证据评估

Deep-Web-Research 是一个由 AI Agent 驱动的本机调查工具。用户选择信源、搜索强度和关注维度，Agent 规划查询与交叉验证，Python 汇总材料并输出 Markdown、HTML 和结构化证据。

## 快速开始

### 1. 下载项目和 Python

先[下载并安装 Python](https://www.python.org/downloads/)，选 3.12 或更高版本。装完后打开一个新终端，输入 `python --version`，能看到版本号就可以了。macOS 或 Linux 上如果用的是 `python3`，下面的命令也用 `python3`。

在 [GitHub 项目主页](https://github.com/Glac1er-M/Deep-Web-Research) 点 **Code → Download ZIP**，下载后解压。如果你已经装了 [Git](https://git-scm.com/downloads)，也可以在终端运行：

```shell
git clone https://github.com/Glac1er-M/Deep-Web-Research.git
cd Deep-Web-Research
```

### 2. 打开提示词网页

在终端进入下载好的项目文件夹，也就是能看到 `theme_server.py` 的那一层。运行：

```shell
python -B theme_server.py --open
```

浏览器会打开提示词网页。如果没自动打开，就在浏览器访问 [http://127.0.0.1:38479/](http://127.0.0.1:38479/)。用网页时保持这个终端开着。

### 3. 填问题，复制提示词

在「你想调查什么？」里写下问题，勾选想查的来源，搜索强度可以先用默认的「标准」。比如输入「比较 Playwright 和 Selenium，哪个更适合写 Python 浏览器测试？」并勾选 GitHub。右侧会出现完整任务，点 **复制提示词**。

### 4. 把提示词发给 Agent

用 Codex 或其他能打开本机文件夹、运行终端命令的 Agent 打开同一个项目文件夹。新建会话，把刚复制的提示词完整粘贴进去并发送。

如果 Agent 不认识 `$deep-web-research`，就在提示词前加一句「请先读取这个项目根目录里的 `SKILL.md`，再执行下面的任务。」查完后，到网页顶部点 **调查结果**，也可以直接在 [`reports/`](reports/) 里打开生成的报告。

### 选了这些来源时，再装对应的工具

**小红书实时搜索（Windows 64 位）**。首次使用要安装 [64 位 Google Chrome](https://www.google.com/chrome/)（安装到 `Program Files`）和 [Go 1.27.4 或更高版本](https://go.dev/doc/install)。然后在项目文件夹里打开 PowerShell，运行下面两行。在弹出的小红书网页里完成登录，再把任务发给 Agent。[小红书详细说明](docs/xiaohongshu.md)

```powershell
.\research\xiaohongshu\setup.ps1
python -X utf8 -B -m research.xiaohongshu.reader login
```

**知乎或 Linux.do 的浏览器回退**。Agent 会先用自己的网页搜索。如果你想让它在自己的搜索工具用不了、或无法检索所选网站时打开专用浏览器，在项目文件夹里运行下面两行，再在提示词网页勾选 **允许浏览器回退**。遇到 Google 验证时，Agent 会提醒你在弹出的浏览器里手动处理。[社区搜索详细说明](docs/community-search.md)

```shell
python -m pip install -r requirements-browser.txt
python -m playwright install chromium
```

## 参考项目

- 参考 Reach-MCP 的多平台信源目录与适配器设计，用于梳理各平台的读取路径、依赖和接入成本。[Reach-MCP 源码（调研版本）](https://github.com/xyonium/reach-mcp/tree/bb919145b3b07eb69d383c3f7926c017bddcee21)
- 参考 last30days-skill 的 Agent Skill 与 Python 分工、多轮查询、候选去重和来源追溯，用于设计本项目的检索和报告流程。[last30days-skill 源码（调研版本）](https://github.com/mvanhorn/last30days-skill/tree/736e2ea715d52645f14542f448980166d49d5a05)
- 小红书检索和笔记读取基于 **xpzouying 及项目贡献者**开发的 `xiaohongshu-mcp`。本仓库从附带的上游源码构建本地只读读取器。[上游仓库](https://github.com/xpzouying/xiaohongshu-mcp) · [源码归属与许可](research/xiaohongshu/UPSTREAM.md)

## 图形化检索入口

在提示词页填写问题，勾选信源，选择搜索强度、偏好与格式。可复制任务到 Agent 会话，也可以下载提示词 Markdown。选择知乎或 Linux.do 时，可在任务里明确授权浏览器回退。该选项只写入提示词，由 Agent 在需要时启动专用 Chromium。页面本身只处理表单输入。

快速档给每个信源一次发现查询。标准与深入档分别为 8 和 12 个总查询轮次，包含首轮发现，后续可按证据缺口分配。选用本机 RSS 时需要填写 XML 文件路径。

提示词页和报告共用本机主题偏好。初次打开默认为深色，可用任一页右上角的月亮／太阳按钮切换。运行 `python -B theme_server.py` 后，从 `http://127.0.0.1:38479/` 打开提示词页，或从 `http://127.0.0.1:38479/reports/<目录>/report.html` 打开报告。保存在项目内的 HTML 也可以直接从文件管理器打开并参与同步。单独复制到别处的报告内含主题样式，可以离线阅读。设计依据见 [DESIGN.md](docs/DESIGN.md)。

## 证据评估

可为每条关键结论登记适用对象、城市、团队或分店、岗位、职级和时间。用来源与材料 ID 连接实际材料，填写证据方向、材料性质、短摘录和独立性。程序复核引文、比较范围和生成解释。未知项显示为待核实，索引摘要不绑定直接引语，同帖回复和已识别的转载不自动计为独立证据。

报告分别列出支持、反证、背景材料和待核实项。出现相反观点时保留分歧。评级描述材料对特定结论的支持程度，无法认证发帖人的身份。新调查只使用用户明确选择的信源。

## P1 多轮流程

先分源发现候选，再按覆盖缺口安排补查和反证检索。Agent 按技能决定搜索词和优先级，Python 处理标题筛选、证据合并和覆盖记录。每次查询保留独立报告。合并时，同一帖子保留更完整的版本及轮次，标题和评论不计为新的正文或摘要。

- `deep_web_research.py --scope` 支持 `require`（每组至少命中一个）、`exclude`（命中任一个就排除）与 `prefer`（只调整小红书精读顺序）。选帖仍会漏掉标题没有关键信息的相关帖。
- 小红书补查可指定 `--prior <合并报告>/evidence.json`，跳过本次调查已经打开的笔记。原有单轮命令仍可用。
- `rounds.py <清单.json>` 检查预算、轮次覆盖、新增材料和候选缺口。加 `--save` 自动保存合并报告，也可以用 `--out <全新目录>` 指定位置。连续两轮成功搜索没有新增正文或摘要、预算用完、信源受阻等信息用于判断是否继续。不能把候选提及次数当成排名。清单格式见 [技能](SKILL.md)。
- 自动可信度评分和作者身份验证仍未实现。原生网页搜索由当前 Agent 会话发起。

## 开发者入口

| 位置 | 用途 |
| --- | --- |
| [`research/`](research/) | 信源适配、相关性筛选、证据评估、多轮合并和报告生成 |
| [`web/`](web/) | 提示词网页、HTML 报告模板、共享主题样式和本机服务 |
| [`tests/`](tests/) | 自动化测试与模拟数据 |
| [`docs/`](docs/) | 设计文档 |
| [`examples/`](examples/) | 离线演示数据 |
| [`reports/`](reports/) | 本机调查输入与输出，生成文件由 Git 忽略 |
| [`SKILL.md`](SKILL.md) | Agent 调查技能入口 |

从仓库根目录运行 `deep_web_research.py`、`rounds.py` 或 `theme_server.py`。

测试使用临时目录和模拟数据，可直接运行 `python -X utf8 -B -m unittest -v`。检索默认离线，联网读取需要显式启用 `--online`。

## P0 检索方式

- 知乎和 Linux.do 优先用当前 Agent 实际可调用的网页搜索。能力缺失或受限时，显式调用可选的 Playwright 搜索器，或在两种路径均受阻时人工导入。三种方式共用 `--index`，摘要均为公开索引。Playwright 使用独立的 Chromium，安装、授权和失败处理见 [社区搜索](docs/community-search.md)。已有 `--online` 站内接口保留供直接调用，Agent 工作流使用上述三种路径。
- 小红书指定 --online 后改为实时检索，先检查登录，再取标题。--xhs-details 按标题含全部关键词的先后顺序选读 0 至 5 篇，默认 0。临时索引数据库在本轮结束时清理，原有缓存不变。遇到验证停止该平台，已获取部分会保留。无 --online 时只读本地缓存。注意旧命令中同时选小红书与其他联网源也会启动实时搜索。
- coverage 中 empty 表示过滤后为空，partial 或 error 表示未完成，命令退出码为 1。评论和回复计入材料条数。报告可能含个人信息，请注意分享范围。

## 运行

从仓库根目录运行。首次检索某个主题时先准备索引或选用支持的在线入口。单轮调查默认保存到 `reports/` 下的独立子目录，也可用 `--out` 指定新目录。

```powershell
python -B -m unittest -v
python -B deep_web_research.py "研究主题" --sources github hackernews --limit 3 --online
python -B deep_web_research.py "离线演示" --sources rss --rss examples/demo-feed.xml
```

- 离线 xiaohongshu 只读现有 JobFinderXHS 数据库，关键词需与此前查询完全相同。可通过[内置小红书入口](docs/xiaohongshu.md)读取指定笔记并更新长期缓存。报告只索引已读正文及本地关联评论，评论可能来自多次读取。
- rss 读取本机 UTF-8 RSS 2.0 文件，最大 4 MB。其他三个在线入口分别将关键词发送到 GitHub 仓库搜索、Algolia 的 Hacker News 索引、Sov2ex。只选择需要的入口。每源取 1 至 20 条，公共索引和 RSS 逐词匹配标题与摘要，限制可能造成漏检。错误与空结果分开记录。
- evidence.json 保存材料组与出处，report.md 和 report.html 用同一组编号。较长且仅空白差异的相同正文合并展示，仍保留所有出处。近似匹配只提示复核，无法自动确认转发关系、独立人数或真伪。
- 主题默认输出候选材料。需归纳时，按 evidence.json 中 origins 的 source、id 及原文摘录整理结论，用 `--review <结论文件>` 指定后再次运行。脚本检查引文存在性，不验证推论。联网结果发生变化时可能需要重新核对。标签为简单规则，不能当作可信度分数。
- 资料在本地明文保存，分享前检查评论和身份信息。
