# 新会话交接

- 交接时间：2026-12-07
- 当前阶段：本地端到端工作流已验证，准备腾讯云生产部署
- 前端：http://127.0.0.1:5173
- 后端：http://127.0.0.1:8008

## 新会话先读

1. `AGENTS.md`
2. `design.md`
3. `docs/README.md`
4. `docs/current/project-status.md`
5. `docs/current/system-overview.md`
6. `docs/current/operations.md`
7. `docs/current/known-limitations.md`
8. `docs/work/ROADMAP.md`

## 当前产品

Personal AI OS 是个人学习 Harness：

~~~text
飞书/Web 输入
  -> FastAPI
  -> Source + Job
  -> 家里 Local Agent
  -> 字幕/ASR/文章正文 + 章节 + 知识卡
  -> Vue 收集箱审核
  -> Topic/研究/创作
~~~

飞书是移动输入入口，Vue 是主工作台，云端数据库是生产事实源，家庭电脑只负责重任务和本地媒体。

## 当前数据快照

- RawMessage：13。
- Source：13（10 待处理、3 已废弃）。
- AI 笔记：129（122 待审核、6 已采纳、1 已废弃）。
- SourceSection：14。
- 精确锚点知识卡：22。
- Jobs：24（23 completed、1 failed）。
- Topic：2 个节点。
- 学习反馈：0；等待真实废弃原因。
- 当前数据库：`data/personal_ai_os.db`。

## 最近完成

- Vue 收集箱、知识卡审核、Topic 树、深入研究。
- 来源软废弃、类型化原文标题、随想图标和上传时间。
- 视频/文章章节阅读、原文高亮、知识卡双向跳转、返回笔记。
- 精确定位：quote + prefix + suffix + Unicode offsets。
- 章节数量自适应；LLM 失败时有主题转折词/句群后备。
- 每章单独生成知识卡；同实体/相似主题合并。
- 商业推广和结尾互动文案过滤。
- 学习反馈与版本化学习画像 API。
- 本地 Batch Agent 支持已有字幕/正文复用和 `replace_pending`。
- 三个核心来源完成章节与锚点重分析。

## 已验证

~~~powershell
..venvScriptspython.exe -m pytest -q
cd frontend
npm run build
~~~

结果：

- pytest：75 passed。
- Vue build：通过。
- Alembic：`c91d4a7e2b10 (head)`，check 无待生成迁移。
- Playwright：七档视口、无横向溢出、高亮/定位/返回链路通过。

## 本地启动

后端：

~~~powershell
..venvScriptspython.exe -m uvicorn personal_ai_os.main:app --app-dir backend --host 127.0.0.1 --port 8008
~~~

前端：

~~~powershell
cd frontend
npm run dev -- --host 127.0.0.1
~~~

## 本地任务处理

~~~powershell
..venvScriptspython.exe scriptsprocess_personal_ai_os_jobs.py
~~~

单任务：

~~~powershell
..venvScriptspython.exe scriptsprocess_personal_ai_os_jobs.py --no-enqueue --max-jobs 1
~~~

学习画像：

~~~powershell
..venvScriptspython.exe scriptsebuild_learning_profile.py
~~~

## 下一步优先级

1. 腾讯云 MariaDB 建库、迁移、备份和回滚演练。
2. 腾讯云 FastAPI/nginx/systemd/HTTPS。
3. 飞书机器人和 Local Agent 切生产 API，真实手机 smoke test。
4. Local Agent 包装成 Windows 后台/托盘入口。
5. 历史来源分批重分析，补齐章节、锚点和卡片合并。
6. 学习画像周度任务。
7. Evidence、研究执行、创作发布和通知。

## 当前关键风险

- 还没有生产部署。
- 只有 3 个来源具备章节和锚点。
- 历史来源中仍有独立疑问卡。
- OpenCode Go 偶发空响应；依赖重试和确定性后备。
- 学习反馈样本为 0，画像尚未真实验证。
- 当前开发 JWT Secret 曾警告低于 32 字节；生产必须更换。
- 旧飞书 Base/CLI/执行器仍存在，禁止误认为当前主链路。

## 关键文件

- 数据库模型：`backend/personal_ai_os/models.py`
- API 与 Agent 回写：`backend/personal_ai_os/main.py`
- 章节/知识卡 Prompt：`backend/phase0_agent/video/analysis.py`
- 本地批处理：`scripts/process_personal_ai_os_jobs.py`
- 学习画像：`scripts/rebuild_learning_profile.py`
- Vue 收集箱：`frontend/src/views/InboxView.vue`
- 章节阅读器：`frontend/src/components/SourceChapterReader.vue`
- 知识卡：`frontend/src/components/NoteCard.vue`
- 设计规范：`design.md`

## 不要做

- 未经用户确认不要部署生产。
- 不要物理删除原始消息、Source 或用户反馈。
- 不要用模糊相似句伪造锚点。
- 不要恢复“结论卡 + 问题卡”双分支。
- 不要把旧飞书 Base 当主数据库。
- 不要把密钥写入仓库、日志、前端或飞书。
