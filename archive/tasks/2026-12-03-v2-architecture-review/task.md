# V2 架构评审与重构设计

- 创建日期：2026-12-03
- 状态：Topic 父子层级写入和投影重建已完成
- 范围：飞书数据模型、Topic 治理、用户工作台、知识流转状态机

## 需求

基于 `docs/current/PROJECT_SNAPSHOT.md` 对当前 Personal AI OS 做一次系统性架构评审，回答：

1. 当前数据流为什么难以理解。
2. 为什么同一条 Note 会在 `主题深入` 中出现多次。
3. 如何设计 Topic 层级、别名、合并、拆分和封存。
4. 个人飞书用户不依赖 Base App 时，如何组织真正可用的工作台。
5. 从灵感到研究、创作和发布的完整状态机。
6. 给出可执行的分阶段重构计划。

## 非目标

- 本轮不重写 Local Agent、视频解析、ASR、文章抓取或飞书机器人。
- 本轮不新建独立前端。
- 本轮不拆分为多个 Base。
- 本轮不直接修改或删除历史飞书数据。
- 本轮不引入 Neo4j、向量数据库或复杂知识图谱。

## 验收标准

- 明确当前 17 张表中哪些是权威业务表、系统表、派生投影和可废弃设计。
- 明确 Topic 的父子、别名、合并、拆分、封存规则。
- 明确 `主题深入` 同一条 Note 多行展示的根因与修复原则。
- 明确每个用户工作台对应的原生视图和可见字段。
- 产出一个先只读审计、后人工确认迁移的实施计划。
- 所有结论区分已验证事实、推断和待验证假设。

## 进度

- [x] 生成当前项目全盘汇总。
- [x] 发送给 ChatGPT 做第一轮架构诊断。
- [x] 追问可实施的 V2 重构规格。
- [x] 保存两轮外部评审全文。
- [x] 提炼项目内部可执行结论。
- [x] 用户确认 V2 方向。
- [x] 完成 P0 只读审计；见 `audit-result.md`。
- [x] 用户确认 Topic 迁移映射。
- [x] 进入 P0 写入阶段。
- [x] 新增 Topics.`Parent Topic ID` 和投影层级字段。
- [x] 将 6 个单 Note Topic 设为子主题。
- [x] 清理 Note 对父主题的冗余直接关联。
- [x] 重建 `主题工作台` 和 `主题深入`，重复对象降为 0。

## 审计结论

- 当前 17 张表中，10 个 Topic 有 6 个是“名称等于 Note 标题”的单 Note Topic。
- 这 6 个 Topic 都与 `二次元游戏厂商竞争与长线运营` 共享同一条 Note，正好造成 `主题深入` 的 6 组重复展示。
- 53 条 Note 中有 47 条没有 Topic，50 条 Question 中有 35 条没有 Topic；这体现的是“未归类积压”，不是重复数据。
- 35 条未归类 Question 中，15 条缺少来源类型，无法区分视频、文章、主题推演或手工提出。
- `Topics.Parent Topic ID` 已新增并写入；仍缺 Aliases、Canonical Topic。Base 仍缺 Topic Proposals、Topic Aliases、Topic Operations、Actions。
- Knowledge Links 当前未发现悬空 ID、重复关系或缺失关系。
- 工作台只保留 3 个主入口，不按 ChatGPT 建议拆成 5 个工作台；研究与证据是主题深入的子视图。
- 已完成父子层级写入：父主题 `二次元游戏厂商竞争与长线运营` 下挂 6 个子主题。
- `主题深入` 投影由 32 行降至 26 行，父子重复对象为 0。
- 父主题在 `主题工作台` 中汇总 6 条 Note，但直接 Note 数为 0；内容通过子主题聚合。
- Note、Question、Source 等总数保持不变，未删除知识记录。

## 外部评审证据

- `archive/references/chatgpt-v2-architecture-review-2026-12-03/chatgpt-round1-analysis.md`
- `archive/references/chatgpt-v2-architecture-review-2026-12-03/chatgpt-round2-v2-spec.md`

## 遗留问题

- 实际飞书字段 Schema 尚未全部导出，因此 V2 字段清单是目标设计，不是现状事实。
- 当前 10 个 Topic 的历史来源和父子关系尚未逐条审计。
- 需要确认飞书当前版本对关联记录、分组视图、聚合和 Dashboard 的原生能力边界。
