# 文档入口

## 新会话先读

1. `AGENTS.md`：开发、验证、安全和文档规则。
2. `design.md`：前端设计系统与交互契约。
3. `docs/current/project-status.md`：产品目的、当前进度、数据与缺口。
4. `docs/current/system-overview.md`：架构、模块、数据模型和真实数据流。
5. `docs/current/operations.md`：本地启动、API、测试、媒体处理、部署准备。
6. `docs/current/known-limitations.md`：当前限制、风险与未验证事项。
7. `docs/work/HANDOFF.md`：新会话/新开发者交接。
8. `docs/work/ROADMAP.md`：下一步优先级。

## 当前目录边界

~~~text
docs/current/      当前真实事实，只保留 4 个入口文档
docs/work/         当前交接和路线图
docs/work/tasks/   新任务；完成后移动到 archive/tasks/
docs/work/open-issues/ 独立开放问题
archive/tasks/     已完成任务与长期证据
archive/references/ 原始需求、外部资料、旧版 current/work 文档
archive/changelog/ 技术日志与用户更新日志
~~~

## 历史资料

收敛前的全部 current 文档已归档到：

- `archive/references/current-docs-before-consolidation-2026-12-07/`

旧飞书、ASR、视频、文章、PRD 差异、阶段验证等资料在该目录中保留，仅作历史参考，不再作为当前事实入口。

## 文档原则

- 当前状态只在 `docs/current/` 维护。
- 未完成事项只在 `docs/work/` 维护。
- 已完成任务和旧设计进入 `archive/`。
- 若代码、测试或运行结果与文档冲突，先记录冲突和证据，不静默修改事实。
