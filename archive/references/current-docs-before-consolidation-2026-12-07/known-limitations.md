# 当前限制

## 已验证

- FastAPI 本地启动与健康检查。
- Cookie 登录、登出、刷新后恢复登录态。
- 收集箱来源状态与待审核/已归类/未归类/已废弃筛选。
- AI 笔记采纳、废弃、批量操作、关联 Topic。
- Topic 树、Topic/Subtopic 创建、主题研究任务 API。
- 飞书 ingest API、Agent Job Claim/Complete API。
- Alembic 初始迁移可升级到 head。
- 75 项 Python 自动化测试通过。
- Local Agent 批处理脚本通过新 Job API 完成 8 个视频 ASR、3 篇文章和 1 条随想。
- Vue TypeScript 构建通过。

## 尚未验证或未完成

- 腾讯云 MariaDB 实际建库、迁移和并发测试。
- 腾讯云 FastAPI、systemd、Nginx、HTTPS 部署。
- 飞书机器人真实切到新 API 后的手机端到端链路。
- 将本地批处理脚本包装为 Windows 后台服务/托盘程序。
- 研究结果、Evidence 写入、创作发布和通知。
- 多用户、权限、密码找回和完整审计面板。
- “继续深入”目前由运行 FastAPI 的本机进程直接调用 OpenCode Go；如果服务端没有配置 OPENCODE_GO_API_KEY，会返回 503。
- Windows 开机自启、托盘程序和失败重试提醒。
- 已废弃来源暂不支持从 Web 前端恢复。
- 历史来源中仍保留旧的独立疑问卡；新规则只对后续生成和已重分析的来源生效，其余来源需要分批 `replace_pending` 重跑。
- 只有 3 个来源已完成章节与锚点重分析，其余历史来源暂无章节和原文高亮。
- OpenCode Go 偶发空响应；章节和知识卡调用已重试并有确定性后备，但后备标题质量可能不如理想 LLM 输出。
- 学习画像目前需要手动运行 `scripts/rebuild_learning_profile.py`，尚未配置周度定时任务。
- 反馈样本需要达到一定数量后再评估画像有效性，避免单条反馈导致过拟合。
- 语义检索、RAG、知识图谱和自动发布。

## 已知风险

- 当前开发 JWT Secret 为 31 字节，PyJWT 会提示低于 32 字节；生产必须配置至少 32 字节的随机密钥。
- 当前本地库是 SQLite，生产目标 MariaDB 的锁、索引和字符集仍需实测。
- 旧飞书表和旧代码仍存在，不能误把旧表当作新系统主数据。
- 旧飞书执行器仍保留在代码中；当前已验证的新入口是 scripts/process_personal_ai_os_jobs.py，部署时必须确保不启动旧执行器。
- 公众号抓取可能触发环境验证，不能保证所有文章成功。
- ASR 的切片、上下文字段和显存配置需要在实际硬件上按视频长度复测。
