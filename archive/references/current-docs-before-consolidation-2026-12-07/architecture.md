# 当前架构

## 当前边界

当前代码分三层：

~~~text
输入层：飞书机器人 / Vue 快速输入
应用层：FastAPI + SQLAlchemy
执行层：家里 Local Agent
~~~

飞书不再承担数据库事务和工作台职责；它只保留手机输入与后续通知。Vue 网页负责日常审核和主题操作。

## 当前调用链

~~~text
手机飞书消息
  -> POST /api/ingest/feishu（Agent Token）
  -> raw_messages + sources + jobs

Vue 快速输入
  -> POST /api/quick-input（Cookie 登录）
  -> raw_messages + sources + jobs

Local Agent
  -> POST /api/agent/jobs/claim
  -> 执行视频、字幕、ASR、文章或灵感解析
  -> 独立章节识别 + 章节级知识卡提炼
  -> POST /api/agent/jobs/{job_id}/complete
  -> source_sections + ai_notes（含精确原文锚点）

用户
  -> 章节阅读 / 原文高亮 / 知识卡双向跳转
  -> 采纳 / 废弃 / 关联已有或新建 Topic
  -> 废弃时可填写原因，进入 learning_feedback
  -> Topic 研究任务

下一次 Local Agent 分析
  -> 读取最近 learning_feedback + 最新 learning_profiles
  -> 将个人学习偏好注入 Prompt
~~~

## 数据权威边界

- 开发环境：`data/personal_ai_os.db`。
- 生产目标：独立 `personal_ai_os` MariaDB 数据库，复用腾讯云现有 MariaDB 服务。
- 本地目录只保存视频、音频、缓存、日志和可重建中间产物。
- 长文本、字幕、摘要、研究结果和状态必须进入云端数据库。
- 密钥只放环境变量或安全存储，不写数据库、飞书表格、日志或仓库。

## API 约定

- 用户登录：HttpOnly Cookie。
- Agent 与飞书入口：`x-agent-token`。
- Job 领取后的完成操作：必须携带 `x-claim-token`。
- 用户可见时间统一使用 `Asia/Shanghai`；数据库审计时间保存带时区信息。
- 任务领取在 MariaDB 上使用行锁和 Claim Token；SQLite 只用于本地测试，不能据此声称生产并发已验证。

## 部署目标

~~~text
腾讯云 4 核 4G
  Nginx -> Vue dist
  Nginx -> FastAPI systemd
  FastAPI -> 现有 MariaDB（独立数据库）
  家里 Windows Local Agent -> HTTPS API
~~~

不引入 Docker、Redis、Celery；前端在本地构建，服务器只上传 `frontend/dist/`。

## 当前未接通

- 飞书机器人仍保留旧飞书 Base 写入路径，尚未完全切到新 API。
- 本地批处理器已经完成新 Job 适配；仍需包装成 Windows 后台服务/托盘入口。
- 生产 HTTPS、跨域、域名和 Nginx 路由尚未配置。
