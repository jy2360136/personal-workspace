# 架构选择

## 推荐方案

采用腾讯云服务器上已有的 MariaDB + 后端 API + Vue 3 Web 前端：

```text
手机飞书机器人
  -> 腾讯云 FastAPI
  -> MariaDB（独立 personal_ai_os 数据库）

家里 Local Agent
  -> 腾讯云 FastAPI
  -> 领取任务 / 上传卡片和产物

浏览器 Vue 3 Web 前端
  -> 腾讯云 FastAPI
  -> MariaDB
```

飞书不再是数据库，也不再是工作台，只保留：

- 手机消息输入。
- 任务完成通知。
- 可选的一键打开 Web 页面。

## 为什么不推荐 Web 前端直连多维表格

- 飞书 CLI 是命令进程封装，不适合每个网页请求都启动一次。
- 即使绕过 CLI 直连 OpenAPI，仍然是公网 API 延迟和分页调用。
- 多维表格不能假定数据库事务、外键、原子锁和 CAS。
- 关联关系目前依赖文本 ID 和派生索引，复杂状态流容易不一致。
- 自定义按钮和接口调用受平台 Workflow 能力限制。
- Web 前端若以 Base 为主库，会同时承担 API、缓存、一致性补偿和限流问题。

## 推荐技术栈

- 数据库：复用现有 MariaDB，创建独立 `personal_ai_os` 数据库和独立用户，不新增数据库服务。
- 后端：复用 Python + FastAPI + SQLAlchemy + Alembic + PyMySQL。
- 前端：复用 Vue 3 + Vite + Tailwind/shadcn-vue，不引入 React 或 Ant Design。
- 部署：复用 systemd + Nginx + Python venv，不使用 Docker。
- 飞书机器人：优先与 FastAPI 合并为一个 Python 服务或独立轻量 systemd 服务，调用同一后端。
- Local Agent：轮询后端 Job API，保留 Claim Token、租约和心跳。
- 队列：直接使用 MariaDB jobs 表，不引入 Redis/Celery。

## 现有腾讯云资源实测

- 内存：3.6GiB，总已用约 2.4GiB，可用约 1.2GiB。
- Swap：4GiB，已用约 1.4GiB。
- 磁盘：40GB，已用 35GB，可用约 5.6GB。
- 已运行：`jy-chan-backend`、Nginx、MariaDB。
- Python 3.11.6，Node v22.23.4。

因此最终建议：

- 复用 MariaDB，只新增独立数据库，不安装 PostgreSQL。
- 不安装 Docker。
- 不安装 Redis/Celery。
- 前端采用现有 Vue 3 + Vite + Tailwind/shadcn-vue 技术栈。
- 前端在本地电脑构建，只上传 `dist` 静态文件到服务器，避免在 4G 服务器上跑 `npm build`。
- FastAPI 和飞书机器人优先合并为一个 Python systemd 服务，降低常驻内存。
- 视频、音频和模型仍只放在家里电脑；服务器只保存结构化数据、字幕文本和必要附件。

## 最小数据库模型

- `sources`：灵感、视频、文章原始来源。
- `knowledge_cards`：待审核要点和问题。
- `topic_proposals`：主题候选。
- `topics`：正式主题，含父子关系。
- `jobs`：Agent 任务。
- `devices`：设备与心跳。
- `evidence`：研究证据。
- `drafts`：创作稿件。
- `reviews`：复盘。

## 工作台

- 收集箱：Raw Source + Knowledge Cards。
- 主题深入：Topic 树 + 卡片/问题/证据。
- 创作发布：Draft 状态机。

## 性能判断

对单用户低频场景，多维表格可以工作；但对需要大量按钮、快速审核、任务流转、状态机和多个服务同时读写的场景，传统数据库 + API 更适合，也更可预测。

在现有 4 核 4G 腾讯云上，增量组件预计为：

- MariaDB：复用，不新增常驻进程。
- FastAPI + 飞书机器人：一个 Python 服务，预计增加约 150–300MB 常驻内存（估算，部署后实测）。
- Nginx：复用。
- Vue 前端：生产环境只提供静态文件，无 Node 常驻进程。
- Docker、PostgreSQL、Redis：均不引入。
