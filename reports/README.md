# 本机调查结果

每次调查使用一个新目录。省略 `deep_web_research.py` 的 `--out` 或给 `rounds.py` 加 `--save` 时，工具会自动创建子目录。手动整理的检索索引、清单和素材也可以放在同一次调查的目录下。

- `report.html` 是可在浏览器打开的报告。
- `report.md` 是便于编辑的 Markdown 版本。
- `evidence.json` 保存来源、证据和调查覆盖情况。

运行 `python -B theme_server.py --open`，然后在提示词页点击「调查结果」即可浏览报告。本目录中的调查文件由 `.gitignore` 排除。
