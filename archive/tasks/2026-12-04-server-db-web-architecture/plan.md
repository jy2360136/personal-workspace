# 迁移计划

1. 在现有 MariaDB 创建独立 `personal_ai_os` 数据库和用户。
2. 在现有 Python venv 体系外创建独立 venv 和 systemd 服务，部署 FastAPI + 飞书机器人。
3. 在本地构建 Vue 3 静态前端，只上传 `dist`，由现有 Nginx 提供，服务器不运行 Node。
4. 导入当前 Inbox 11、Sources 9、Thoughts 2。
5. 导入空知识卡片模型，不导入已清空 Notes/Questions。
6. 实现收集箱、主题、创作三个 Web 页面。
7. 飞书机器人改为调用后端 API 创建来源记录。
8. Local Agent 改为通过后端 API 领取任务和回写知识卡片。
9. 连续运行稳定后，把多维表格设为只读归档。
10. 最后决定是否停止飞书 Base 写入。


## 本地实施记录（2026-12-05）

- [x] FastAPI + SQLAlchemy 业务模型。
- [x] Cookie 登录、收集箱、AI 笔记审核、Topic 和 Job API。
- [x] Vue 3 收集箱和主题工作区。
- [x] 飞书 ingest / Agent Claim / Complete 兼容接口。
- [x] Alembic 初始迁移和本地 SQLite 升级验证。
- [x] 68 项后端测试、Vue 构建和浏览器烟测。
- [ ] 创建并迁移腾讯云 MariaDB。
- [ ] 部署 FastAPI/Nginx 静态前端。
- [ ] 切换真实飞书机器人和 Local Agent。
