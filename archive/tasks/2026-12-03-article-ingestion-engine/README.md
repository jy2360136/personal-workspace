# 文章正文抽取引擎选型

- 调研日期：2026-12-01
- 状态：已实现（2026-12-03）

## 目标

用户发送文章 URL 后，系统自动提取正文、标题、作者、发布时间等元数据，并生成单一学习档案、Notes 和 Questions。

## GitHub 候选

### Trafilatura

- 仓库：https://github.com/adbar/trafilatura
- 语言：Python
- License：Apache-2.0
- 调研时 Stars：约 7.2k
- 最近更新：2026-11-27
- 优点：专为网页正文抽取设计，支持 metadata、Markdown/TXT/JSON 输出、CLI 和 Python API；适合现有 Python 后端。
- 缺点：少数重度 JavaScript 页面和反爬页面可能需要浏览器渲染或外部 Reader 回退。

### Mozilla Readability

- 仓库：https://github.com/mozilla/readability
- 语言：JavaScript
- License：Apache-2.0
- 调研时 Stars：约 11.6k
- 优点：Firefox Reader View 同源，正文识别成熟。
- 缺点：Node.js 集成，需要额外运行时，当前项目主后端是 Python。

### Jina Reader

- 仓库：https://github.com/jina-ai/reader
- 语言：TypeScript
- License：Apache-2.0
- 调研时 Stars：约 12.3k
- 优点：URL -> LLM-friendly Markdown，适合复杂页面、PDF 和 Office 文件；可自托管或使用公共接口回退。
- 缺点：默认依赖第三方服务；隐私、限流和长期可用性需要评估。

### Newspaper4k

- 仓库：https://github.com/AndyTheFactory/newspaper4k
- 语言：Python
- License：MIT
- 调研时 Stars：约 1.2k
- 优点：新闻文章标题、正文和元数据抽取。
- 缺点：通用页面覆盖不如 Trafilatura，活跃度和生态较弱。

### Goose3

- 仓库：https://github.com/goose3/goose3
- 语言：Python
- License：Apache-2.0
- 优点：成熟的新闻/文章正文抽取。
- 缺点：维护活跃度和现代页面兼容性弱于 Trafilatura。

## 推荐方案

1. 主引擎：Trafilatura，本地执行，不产生额外服务依赖。
2. 回退一：Mozilla Readability，可在后续增加 Node helper。
3. 回退二：Jina Reader，仅在用户显式允许或页面需要 JavaScript 时使用。
4. 不把 Newspaper4k/Goose3作为首选。

## 目标 Pipeline

```text
文章 URL
  -> URL 安全校验
  -> HTTP 抓取
  -> Trafilatura 正文与 metadata
  -> 失败时记录失败原因
  -> 用户可选 Jina Reader 回退
  -> Source + 学习档案
  -> Notes / Questions
  -> 用户决定是否转 Topic
```

## 安全与版权

- 只抓取公开可访问页面。
- 阻止 localhost、私网和云元数据地址。
- 保存来源 URL、抓取时间和正文抽取引擎。
- 不绕过登录、付费墙或访问控制。
- 用户私人文章内容默认不在未经允许时发送到第三方 Reader。

## 验收结果

- 常见新闻、博客、公众号可读页面正文抽取成功。
- 生成唯一学习档案文档。
- Article URL 不会自动创建 Topic。
- 抽取失败时有清晰失败原因和重试入口。


## 实现结果

- 已接入 Trafilatura 2.4.0。
- 微信公众号文章已真实解析。
- 生成 Source、单一学习档案、Notes 和 Questions。
- 文章不会自动创建 Topic。
