# 设计

## 数据模型草案

新增 `source_sections`：

- source_id
- ordinal
- title
- summary
- start_quote / end_quote
- start_offset / end_offset

扩展 `ai_notes`：

- section_id
- anchor_quote
- anchor_prefix
- anchor_suffix
- anchor_start
- anchor_end

## 生成链

~~~text
完整字幕 / 文章正文
  -> LLM 识别主题变化
  -> 章节标题 + mini-brief + 边界引用
  -> 后端把边界吸附到完整句子并校验覆盖率
  -> LLM 生成聚合知识卡和精确证据句
  -> 后端校验证据句唯一匹配
  -> 保存章节、锚点和知识卡
~~~

## 章节质量校验

- coverage：所有字符恰好属于一个章节。
- order：章节顺序与原文一致。
- boundary：章节起点和终点位于句子/段落边界。
- size：只对异常过短或过长章节给出告警，不设置硬性章节上限。
- summary：核心观点、支撑点、证据限制和例子缺一不可。

## 开源调研

- Chonkie：MIT，轻量文本切分库，可作为长文后备切分器。
- text-splitter：MIT，Rust/Python，适合长度受限的后备切分。
- dom-anchor-text-quote：MIT，文本 quote 与 DOM Range 转换参考。
- Apache Annotator：Apache-2.0，完整注释基础设施，对本项目偏重。
- W3C Web Annotation：文本引用和注释设计参考。

## 当前数据可行性

- 两个最新重分析来源的 8 条知识卡原文摘录全部唯一精确匹配。
- 旧来源存在大量改写摘录，不能直接全量启用跳转。
- 需要优先保证新生成数据质量，再分批重分析旧来源。
