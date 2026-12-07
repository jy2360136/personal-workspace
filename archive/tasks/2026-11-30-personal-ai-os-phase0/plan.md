# 实施计划

1. 读取完整 PRD 和通用协作规范。
2. 清理项目专属的缠论、股票和 nginx 内容，形成通用 `AGENTS.md`。
3. 按 `archive/docs/backend/tests/test-results/logs/tmp/tools` 重组目录。
4. 迁移 Model Adapter、飞书 CLI 封装和拉取式同步代码到 `backend/`。
5. 建立 Inbox、Agent Jobs、Agent Devices 最小数据表。
6. 实现换电脑固定安装和连接流程。
7. 实际验证：飞书读取 -> OpenCode Go -> 飞书回写。
8. 运行自动化测试和平台 smoke test。
9. 更新 `docs/current/`、任务记录和 changelog 草案。
10. 清理根目录临时产物，归档任务。