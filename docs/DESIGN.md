---
name: Deep-Web-Research
reference: OpenAI public website
analyzedBy: getdesign.md
license: "getdesign.md License — https://getdesign.md/license"
---

# Deep-Web-Research 界面主题

GetDesign 的 OpenAI 条目是第三方设计分析。Deep-Web-Research 使用其黑白阅读界面、浅灰辅助区域、细分隔线、胶囊控制和小圆角内容块。界面保留 Deep-Web-Research 的品牌、内容和任务结构。

- `theme.css` 集中维护颜色、字体、间距和通用控件。默认使用深色主题，页眉的月亮／太阳按钮由 `theme.js` 管理。提示词页和报告从同一个回环服务获取主题偏好，服务关闭时可使用浏览器本地偏好。页眉下方无分割线，打印使用浅色。正文使用 `Inter` 或系统无衬线字体，中文使用系统字体回退。字体均从本机读取。
- 提示词预览、报告说明区和结论卡片使用共用的 24px 面板圆角。表格、筛选结果与小型选项保留各自的结构和间距。
- 提示词页左侧编排任务，右侧预览和复制。窄屏下按表单、预览的顺序排列。保留明确的键盘焦点、原生输入及操作反馈。
- HTML 报告以单栏阅读为主，来源与结论通过证据编号关联。报告生成时内嵌主题，移动 HTML 文件也可离线查看。外部来源在新标签页打开。
