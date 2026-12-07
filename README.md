# Personal AI OS

个人学习、知识沉淀、研究和创作工作台。

~~~text
飞书机器人：手机快速输入与通知
Vue Web：章节阅读、知识卡审核、主题与研究
FastAPI：业务 API、认证、Job 与 Agent 协调
腾讯云 MariaDB：生产数据主库（目标）
家里 Local Agent：视频、音频、ASR 和重任务执行
~~~

当前本地工作流已跑通，生产腾讯云环境尚未部署。

## 运行入口

- Web：http://127.0.0.1:5173
- API：http://127.0.0.1:8008
- 健康检查：http://127.0.0.1:8008/api/health
- 开发数据库：`data/personal_ai_os.db`

## 启动后端

~~~powershell
.\.venv\Scripts\python.exe -m uvicorn personal_ai_os.main:app --app-dir backend --host 127.0.0.1 --port 8008
~~~

## 启动前端

~~~powershell
cd frontend
npm install
npm run dev -- --host 127.0.0.1
~~~

## 验证

~~~powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m alembic check
cd frontend
npm run build
~~~

## 数据库迁移

~~~powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
~~~

当前 head：`c91d4a7e2b10`。

## 当前产品规则

- AI 只生成待审核知识卡，不再区分 Note/Question。
- 结论和疑问合并，进一步追问附着在知识卡内。
- 视频/文章生成覆盖全文的章节；随想不生成章节锚点。
- 一条有效知识卡只有一个精确原文锚点。
- 采纳不等于自动创建 Topic。
- Topic 由用户命名和确认。
- 原始消息永久保留；同 URL 只创建一个 Source。
- 视频和音频只留在家里电脑，正文、字幕和结果进入云端。

## 文档

- 文档入口：`docs/README.md`
- 项目现状：`docs/current/project-status.md`
- 系统架构：`docs/current/system-overview.md`
- 运行与部署准备：`docs/current/operations.md`
- 当前限制：`docs/current/known-limitations.md`
- 新会话交接：`docs/work/HANDOFF.md`
- 路线图：`docs/work/ROADMAP.md`
