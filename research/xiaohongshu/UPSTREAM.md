# 小红书读取器的源码归属

上游项目为 **xiaohongshu-mcp**，由 **xpzouying 及项目贡献者**开发。[上游仓库](https://github.com/xpzouying/xiaohongshu-mcp) · [固定源码版本 `795641f9ef051d8514b0ded54caf5a1658ce01b2`](https://github.com/xpzouying/xiaohongshu-mcp/tree/795641f9ef051d8514b0ded54caf5a1658ce01b2)

`upstream/` 保留该提交中构建本地读取器所需的 Go 文件、依赖清单及许可证。文件内容保留上游原样，校验值记录在 [`upstream.json`](upstream.json) 中。[Apache-2.0 许可证](upstream/LICENSE)

`reader.py` 和 `reader.go` 是 Deep-Web-Research 使用的本地适配器，来自 [xhs-research 的集成版本](https://github.com/Glac1er-M/xhs-research/tree/c0740c092117a5ddcf8f88e561f610fb72bdf774)。适配器通过标准输入输出调用本地进程，支持检查登录、搜索和读取笔记。本仓库集成的是这些操作所需的源码，完整 MCP 服务请见上游仓库。
