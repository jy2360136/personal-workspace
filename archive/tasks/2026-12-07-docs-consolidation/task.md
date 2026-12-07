# 文档收敛与交接重组

## 用户需求

1. 当前上下文很长，需要把项目介绍完整写入 docs/current。
2. 在 docs/work 写一份可直接交给新 AI/开发者的交接文档。
3. 合并、缩减 docs/current 和 docs/work，删除或归档过时文档。

## 目标结构

docs/current 只保留：

- project-status.md：产品目的、当前进度、数据、缺口。
- system-overview.md：架构、模块、数据流、Web/Agent 行为。
- operations.md：本地启动、测试、媒体处理、配置和部署目标。
- known-limitations.md：当前限制、风险和未验证事项。

docs/work 只保留：

- HANDOFF.md：新会话/新开发者交接。
- ROADMAP.md：下一步优先级。

## 归档

- 旧 current 文档统一归档到 archive/references/current-docs-before-consolidation-2026-12-07/。
- 旧 work 状态和开放问题归档到 archive/references/work-before-consolidation-2026-12-07/。
- 已完成或已被当前架构取代的 task 目录移动到 archive/tasks/。
- 不物理删除历史证据。

## 验收

- docs/current 不超过 4 个 Markdown 文件。
- docs/work 根目录不超过 2 个 Markdown 文件。
- docs/README 能准确导航新结构。
- 根 README、AGENTS、design 中不存在失效文档链接。
- 当前前后端运行正常。

## 完成结果

- docs/current 收敛为 4 个当前事实文档。
- docs/work 根目录收敛为 HANDOFF.md 和 ROADMAP.md。
- 旧 current 文档全部归档到 archive/references/current-docs-before-consolidation-2026-12-07/。
- 旧 work 状态、open-issues 和已完成任务全部归档。
- 根 README、docs/README、AGENTS 和设计文档中的当前入口保持一致。
- 前后端健康检查通过。
