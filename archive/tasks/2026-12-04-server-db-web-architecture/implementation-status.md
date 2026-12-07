# 本地实施状态

- 日期：2026-12-05
- 结论：Web 工作台和 API 已在本地可运行，但生产环境尚未部署。

## 可运行入口

- FastAPI：`http://127.0.0.1:8008`
- Vue：`http://127.0.0.1:5173`
- 开发库：`data/personal_ai_os.db`

## 已验证

- 登录、刷新保持登录、直达主题页。
- 收集箱统计、中文状态、标题清洗、待审核/已采纳/未归类筛选。
- AI 笔记采纳、拒绝、批量操作、关联 Topic。
- Topic/Subtopic 创建、主题研究任务。
- 重复 URL 保留多条 RawMessage 但只创建一个 Source。
- 68 项 Python 测试通过。
- 前端 TypeScript 构建通过。
- Alembic upgrade head 在 SQLite 测试库通过。

## 仍需真实环境验证

- MariaDB 建库、权限、迁移和并发领取。
- 腾讯云 systemd、Nginx、HTTPS 和浏览器跨域。
- 手机飞书消息 → 新 API → Agent → 回写的完整链路。
