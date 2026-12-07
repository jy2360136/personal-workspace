# 系统概览

Personal AI OS 是个人学习与知识沉淀工作台，不是团队协作系统。

## 当前模块

| 模块 | 状态 | 职责 |
|---|---|---|
| Vue Web 工作台 | 本地可用 | 收集箱、主题树、AI 笔记审核、研究入口 |
| FastAPI | 本地可用 | 认证、来源、AI 笔记、Topic、Job、追问 API |
| SQLAlchemy 模型 | 本地可用 | RawMessage、Source、AiNote、Topic、Job、Evidence、Draft 等 |
| 本地 SQLite | 开发可用 | 当前本机验证数据库 |
| Alembic | 迁移骨架可用 | 生成初始 schema，生产 MariaDB 待执行 |
| 飞书机器人 | 待迁移 | 手机输入；目前旧 Base 路径仍存在 |
| Local Agent | 部分可用 | Job Claim/Complete API 已有；视频执行器待切换 |
| 视频与 ASR | 已有旧管线 | B 站/YouTube 字幕、无字幕 ASR 和文章抓取能力保留 |
| 创作发布 | 第一版置灰 | 后续根据真实笔记与主题积累再开放 |

## 用户工作台

1. 收集箱：看来源、看 AI 笔记、采纳、废弃、填写废弃反馈、关联主题。
2. 主题工作区：展开主题树，查看主题内笔记和证据，发起研究。
3. 创作发布：第一版不启用。

## 运行入口

- 后端开发地址：`http://127.0.0.1:8008`
- 前端开发地址：`http://127.0.0.1:5173`
- 文档入口：`docs/README.md`
