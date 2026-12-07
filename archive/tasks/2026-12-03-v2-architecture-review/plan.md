# V2 实施计划

## P0：只读审计与数据正确性（已完成）

1. 导出并核对全部飞书表字段、主键、关联字段和实际记录。
2. 审计 10 个 Topic：名称重复、Note 标题来源、空主题、缺少父主题、错误多归属、合并链异常。
3. 审计 53 条 Note：Source 缺失、Topic 缺失、父子主题重复关联、疑似重复内容、实际是 Question/Evidence 的记录。
4. 审计 50 条 Question：来源性质、问题类型、Topic 缺失、来源缺失、重复和已解决状态。
5. 审计 40 条 Knowledge Links：悬空引用、重复关系、方向错误、父子关系误记为普通关联。
6. 生成迁移映射，但不得写入飞书。
7. 用户逐项确认迁移映射后，再创建 V2 字段和新增表。
8. 实现 `TopicService`、Topic Proposal、父子校验、主题聚合去重。
9. 禁止 Note 标题、关键词频次和 Research Job 自动创建正式 Topic。
10. 执行迁移并验证：原 ID 不变、关系目标存在、无循环、无孤儿合并、聚合按 Note ID 去重。

执行证据：

- 迁移脚本：`scripts/migrate_topic_hierarchy.py`。
- 迁移前备份：`test-results/2026-12-03-v2-topic-migration/backup.json`。
- 写入后验证：`test-results/2026-12-03-v2-topic-migration/verification.json`。
- 写入后审计：`test-results/2026-12-03-v2-audit-post-migration/audit-summary.md`。
- 结果：`主题深入` 32 行降至 26 行，父子重复对象为 0。
- 回滚：`python scripts/migrate_topic_hierarchy.py --rollback <backup.json>`。

## P1：工作台与 Actions

1. 新增 `Actions` 表，幂等生成真正需要用户处理的待办。
2. 收集箱改为 Inbox 原生视图。
3. 主题总览改为 Topics 视图。
4. 主题深入改为 Topics 关联视图或只读聚合索引；问题、证据和研究状态作为其子视图，不新增“研究中心”工作台。
5. 创作发布改为 Drafts 视图。
6. 在现有三个工作台顶部提供摘要：今日待办、最近收集、进行中主题、待研究问题、创作进度；不新增独立首页工作台。
7. 旧投影表在新视图验收通过后退役，不立即删除。

## P2：研究、创作和智能化

1. Question 研究生命周期。
2. Evidence 与 Source、Note、Question 的可追溯关系。
3. Draft 完整生产状态机。
4. 发布复盘闭环。
5. Topic Alias、Merge、Split、Archive 的管理界面。
6. 关键词语义聚类。
7. Knowledge Gap Detection。

## 验证计划

### 单元测试

- Topic 不能成为自己的父主题。
- 父主题不能指向自己的后代。
- 多级主题合法。
- Note 只能有一个 Primary Topic。
- 父主题聚合按 Note ID 去重。
- Proposal 幂等。
- Merge 失败后可恢复，回滚冲突时停止覆盖。
- Archive 不删除历史数据。

### 集成验证

- 用真实飞书测试表验证关联字段和分组视图。
- 用现有 10/53/50 条数据做只读审计。
- 在副本或测试 Base 完成一次合并、拆分、封存和回滚演练。
- 对同一 Note 多 Topic 归属验证 UI 能解释原因。

### 回滚

- 迁移前完整导出飞书数据。
- 保留旧字段和旧投影表。
- 每个 Topic Operation 保存 Before/After Snapshot。
- 任一步失败停止自动写入，不继续扩大影响。
- 数据补偿与代码回退分开处理。
