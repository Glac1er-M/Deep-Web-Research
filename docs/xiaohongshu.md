# 小红书接入

Deep-Web-Research 自带原 `xhs-research` 的只读适配器。它支持搜索标题、选读笔记与首批公开文字评论，以及按原关键词复查本机缓存。实时读取在 Windows x64 上运行，使用独立的 Chrome 会话。

## 首次使用

准备 Python 3.12 或更新版本，以及安装在 `Program Files` 中的 64 位 Google Chrome。首次构建读取器还需要 Go 1.27.4 或更新版本。已有 `JobFinderXHS` 环境可以复用本机读取器和登录状态。

在仓库根目录的 PowerShell 中运行：

```powershell
.\research\xiaohongshu\setup.ps1
python -X utf8 -B -m research.xiaohongshu.reader status
```

如果状态是 `logged_in: false`，运行下面的命令，在打开的小红书官方页面完成登录。

```powershell
python -X utf8 -B -m research.xiaohongshu.reader login
```

登录窗口由用户操作。遇到平台验证或访问限制时，停止该来源的联网调查，并在报告中记录原因。支持的其他用户所选信源可以继续调查。

## 搜索与复查

提示词页勾选「小红书」，再把任务交给仓库内的 `$deep-web-research`。也可以从终端直接生成报告：

```powershell
python -X utf8 -B deep_web_research.py "用户指定的主题" --sources xiaohongshu --online --limit 10 --xhs-details 2
```

`--xhs-details` 默认为 `0`。需要精读时选择 `1` 至 `5`，先筛标题，再读取选中的正文、首批公开文字评论和其中的部分回复。报告保留原帖地址与证据范围。

要精读指定搜索结果，先用 `search` 查看标题和 ID，再在相同关键词下用 `collect --note-id` 指定读取对象。多个 ID 可重复传入 `--note-id`。

```powershell
python -X utf8 -B -m research.xiaohongshu.reader search "用户指定的主题" --limit 10
python -X utf8 -B -m research.xiaohongshu.reader collect "用户指定的主题" --note-id <搜索结果中的笔记ID>
python -X utf8 -B -m research.xiaohongshu.reader cache "用户指定的主题"
```

`xhs_setup_required` 表示尚未构建或安装读取器。`xhs_profile_busy` 表示独立 Chrome 正在运行另一个登录或查询，等当前操作完成后再继续。`xhs_cache_missing` 表示本机没有历史缓存。

报告保存在项目的 `reports/`。Chrome 登录状态及长期缓存保存在 `%LOCALAPPDATA%\JobFinderXHS`，报告命令使用隔离的临时 SQLite。临时导航参数只用于当前读取会话，不写入报告或缓存。

## 来源

内置实现来自 [xhs-research 的已审阅版本](https://github.com/Glac1er-M/xhs-research/tree/c0740c092117a5ddcf8f88e561f610fb72bdf774)。首次构建使用 `upstream.json` 固定的 [xiaohongshu-mcp 源码版本](https://github.com/xpzouying/xiaohongshu-mcp/tree/795641f9ef051d8514b0ded54caf5a1658ce01b2)，按文件校验 SHA-256 后编译只读入口，并将上游 Apache-2.0 许可证保存在本机运行目录。
