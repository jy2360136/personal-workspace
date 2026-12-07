# 运行、测试与部署准备

- 更新时间：2026-12-07
- 适用范围：本地开发、媒体任务、验证和腾讯云部署准备

## 本地启动

后端：

~~~powershell
..venvScriptspython.exe -m uvicorn personal_ai_os.main:app --app-dir backend --host 127.0.0.1 --port 8008
~~~

前端：

~~~powershell
cd frontend
npm install
npm run dev -- --host 127.0.0.1
~~~

入口：

- Web：http://127.0.0.1:5173
- API：http://127.0.0.1:8008
- 健康检查：http://127.0.0.1:8008/api/health

开发账号和密码由 `.env` 的 `PERSONAL_AI_OS_ADMIN_USERNAME` / `PERSONAL_AI_OS_ADMIN_PASSWORD` 决定，不要把开发密码用于生产。

## 源代码仓库

- GitHub：https://github.com/jy2360136/personal-workspace
- 默认分支：`main`；本地 `origin` 已连接远程仓库。
- 当前仓库为公开仓库，只提交源码、迁移、测试、脚本、文档、示例配置和长期证据。
- `.env`、本机配置、SQLite 数据库、数据库备份、日志、临时文件、依赖目录和构建产物不得提交。
- 推送认证使用 Git Credential Manager 的浏览器授权，不在远程 URL 或仓库文件中保存凭据。

## 当前关键 API

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 健康检查 |
| POST | `/api/auth/login` | Cookie 登录 |
| POST | `/api/quick-input` | Web 快速输入 |
| GET | `/api/inbox/sources` | 收集箱来源 |
| GET | `/api/sources/{id}` | 来源、章节、知识卡和锚点 |
| POST | `/api/sources/{id}/discard` | 软废弃来源 |
| POST | `/api/sources/{id}/process` | 幂等重处理；可传 `replace_pending` |
| POST | `/api/notes/{id}/accept` | 采纳知识卡 |
| POST | `/api/notes/{id}/reject` | 废弃知识卡；可提交 reason |
| GET | `/api/learning/feedback` | 学习反馈 |
| GET | `/api/learning/profile/latest` | 最新学习画像 |
| POST | `/api/learning/profile/rebuild` | 重建学习画像 |
| POST | `/api/notes/{id}/link-topic` | 关联 Topic |
| POST | `/api/notes/{id}/grilling/start` | 开始深入讨论 |
| POST | `/api/grilling/{id}/chat` | 继续讨论 |
| GET | `/api/topics/tree` | Topic 树 |
| POST | `/api/topics` | 创建 Topic/Subtopic |
| POST | `/api/topics/{id}/research` | 创建研究 Job |
| POST | `/api/ingest/feishu` | 飞书输入入口 |
| POST | `/api/agent/jobs/claim` | Agent 领取 Job |
| POST | `/api/agent/jobs/{id}/heartbeat` | 续租和进度 |
| POST | `/api/agent/jobs/{id}/complete` | 回写正文、章节、锚点、知识卡 |
| POST | `/api/agent/jobs/{id}/fail` | 失败重试/终止 |

## 数据库与迁移

当前开发库：`data/personal_ai_os.db`。

~~~powershell
..venvScriptspython.exe -m alembic current
..venvScriptspython.exe -m alembic upgrade head
..venvScriptspython.exe -m alembic check
~~~

当前 head：`c91d4a7e2b10`。

结构变更前先备份：

~~~powershell
Copy-Item datapersonal_ai_os.db dataackupspersonal_ai_os_before_change.db
~~~

生产 MariaDB 尚未创建和迁移。SQLite 测试结果不能替代 MariaDB 并发、锁和索引验证。

## Local Agent 批处理

统一入口：

~~~powershell
..venvScriptspython.exe scriptsprocess_personal_ai_os_jobs.py
~~~

单任务：

~~~powershell
..venvScriptspython.exe scriptsprocess_personal_ai_os_jobs.py --max-jobs 1
~~~

不自动入队：

~~~powershell
..venvScriptspython.exe scriptsprocess_personal_ai_os_jobs.py --no-enqueue
~~~

处理链：

- 视频优先平台字幕；无字幕时下载音频并调用本地 Qwen3-ASR。
- 文章优先复用已有正文；否则用 Trafilatura。
- 已有字幕/正文可复用，避免重复下载。
- 章节识别与知识卡生成分开。
- 章节 LLM 失败时使用确定性后备切分。
- 成功后调用 Agent Complete API 回写。
- `replace_pending=true` 只替换待审核知识卡。

## 重新处理单个来源

先登录 Web 或使用已有 Cookie，再调用：

~~~http
POST /api/sources/{source_id}/process
Content-Type: application/json

{"replace_pending": true}
~~~

然后运行 Local Agent：

~~~powershell
..venvScriptspython.exe scriptsprocess_personal_ai_os_jobs.py --no-enqueue --max-jobs 1
~~~

## 学习画像

~~~powershell
..venvScriptspython.exe scriptsebuild_learning_profile.py
~~~

需要先积累带原因的废弃反馈。当前没有定时任务。

## 视频与 ASR 配置

关键环境变量可覆盖：

- `QWEN3_ASR_PYTHON`
- `QWEN3_ASR_MODEL`
- ASR 分片目标、最大长度、重叠和显存参数

本地 ASR 使用独立 Python 环境和独立 worker 进程，避免主服务被显存压垮。

参考资料：

- 旧 ASR 详细说明已归档到 `archive/references/current-docs-before-consolidation-2026-12-07/asr-options.md`
- 旧视频处理说明：同目录 `video-processing.md`
- 旧文章处理说明：同目录 `article-processing.md`

## 测试与验收

后端：

~~~powershell
..venvScriptspython.exe -m pytest -q
~~~

前端：

~~~powershell
cd frontend
npm run build
~~~

数据库迁移一致性：

~~~powershell
..venvScriptspython.exe -m alembic check
~~~

UI 验收至少检查：

- 1440×900
- 1200×540
- 1024×768
- 768×1024
- 844×390
- 390×844
- 360×800
- `document.documentElement.scrollWidth <= innerWidth`
- 登录后控制台无非预期错误
- 章节高亮、定位知识卡、返回笔记
- 随想没有章节锚点和定位按钮

## 日志

- 后端：`logs/backend-stderr.log`
- 前端：`logs/frontend-stderr.log`
- Agent 报告：`test-results/<date-topic>/`
- 长期证据：`archive/tasks/<date-topic>/evidence/`

## 腾讯云部署目标

~~~text
腾讯云 4 核 4G
  Nginx -> Vue dist
  Nginx -> FastAPI systemd
  FastAPI -> 独立 personal_ai_os MariaDB
  家里 Windows Local Agent -> HTTPS API
~~~

不使用 Docker、Redis、Celery。

部署前必须完成：

1. MariaDB 独立数据库和最小权限用户。
2. Alembic 生产迁移、备份和回滚演练。
3. 生产 JWT Secret 至少 32 字节随机值。
4. HTTPS、域名、CORS、Cookie Secure/SameSite。
5. 飞书机器人和 Agent Token 生产配置。
6. 真实手机输入 smoke test。
7. 确认旧飞书执行器不会同时运行。
