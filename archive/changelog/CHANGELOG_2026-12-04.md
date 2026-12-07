# 2026-12-04 开发日志

## 审核优先的知识卡片流程

- 新增 `知识卡片` 表，统一承载 AI 生成的要点和问题。
- 新卡片默认进入 `待审核`。
- 新增 `采纳` 和 `拒绝` Button 字段。
- 创建并启用对应 Workflow，真实点击验证通过。
- `待审核`、`已采纳`、`有效卡片` 视图已建立。
- 拒绝卡片不出现在用户有效视图中。
- 视频、文章和文字灵感处理改为写入知识卡片，不再写入 Notes/Questions/Thoughts。

## 历史数据重置

- 清空 Notes 63、Questions 57、Topics 10、Evidence 2、Drafts 1、Reviews 7、Knowledge Links 40。
- 初次重置误清了 Thoughts 2 和 Sources 9；根据用户纠偏，已从备份完整恢复。
- Inbox 11 条原始输入保留并恢复原字段。
- 最终只清空 Notes/Questions/Evidence/Topics/Drafts/Reviews/Knowledge Links 和旧投影。
- 旧收集箱和关键词 Dashboard 移入系统区。
- 重置前完整备份保存在 `test-results/2026-12-04-pre-reset-backup/`。

## 验证

- 采纳按钮状态改为 `已采纳`。
- 拒绝按钮状态改为 `已拒绝`。
- 烟测卡片已删除。
- 自动化测试 60 项通过。
- 工作区卫生检查通过。

## 遗留

- 腾讯云飞书机器人尚未重新部署。
- 11 条 Inbox 原始输入尚未重新解析。
- Topic 候选确认流程尚未实现。

## 架构方向评审

- 结论：Web 前端不建议直连多维表格作为主数据库。
- 推荐复用腾讯云现有 MariaDB + FastAPI + Vue 3 Web 前端。
- 不引入 PostgreSQL、React、Ant Design 或 Docker。
- 飞书机器人保留为手机输入和通知入口。
- Local Agent 改为通过后端 API 领取和回写任务。
- 多维表格后续作为只读镜像或归档，而不是主工作台。
