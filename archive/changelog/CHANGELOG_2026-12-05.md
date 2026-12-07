# 2026-12-05 技术审计日志

## 实施范围

- 新增 `backend/personal_ai_os/`：配置、SQLAlchemy 模型、认证、来源/AI笔记/Topic/Job/追问 API。
- 新增 `frontend/`：Vue 3 + Vite + Tailwind 工作台，包含收集箱和主题工作区。
- 新增 `migrations/`：Alembic 初始 schema、环境配置和 MariaDB 部署说明。
- 新增 `tests/test_personal_ai_os_api.py`：认证、幂等输入、Agent 回写、Topic 关联、研究任务、追问轮次限制。
- 补充 Agent 设备注册、心跳续租、检查点、失败重试和过期租约跨设备领取。
- 飞书机器人新增新 API 优先入口；未配置时保留旧 Base 回退。
- 左侧导航改为顶部横向导航，释放主内容宽度。
- 删除收集箱重复标题、提示语、统计行和“全部”筛选。
- 将来源状态和笔记状态拆开：来源为待处理/已处理/已废弃，笔记为待审核/已归类/未归类/已废弃。
- 快速输入移动到来源筛选栏右侧，删除单独占据纵向空间的一整行。
- 来源详情增加原文链接和可展开字幕/原始输入。
- AI 笔记增加卡片内评论式“继续深入”区，不限轮数，并将完整对话汇总到笔记记录。
- 参考 Claude DESIGN.md 和旧项目设计规范，新增根目录 design.md，并更新 AGENTS.md。
- 来源筛选和移动导航改为 grid/flex-wrap，修复标签栏横向滚动条。
- 加宽来源区至 360/380px，计数标签预留两位数字宽度，禁止省略号。
- 修复搜索图标覆盖 placeholder 的 CSS 内边距冲突。
- 搜索图标改为相对输入框垂直居中。
- 来源卡片压缩为标题+状态和状态计数两行，删除平台重复行、进度条与已处理比例。
- 来源卡片外链改为独立可点击链接，直接新标签打开原文。
- 主题页删除重复元信息、四个统计卡片和概览页，状态移动到标题右侧。
- 新增 Playwright UI 验收脚本与 npm run verify:ui，输出桌面/移动端截图和几何指标。
- 删除重复的笔记详情弹窗、英文来源小字和“详情”按钮。

## 修复的问题

- 新创建 AI 笔记在 flush 前读取 ID 导致完成接口返回空 ID。
- 新建 Topic、TopicProposal、研究 Job 时审计记录写入了空主键。
- 关联 Topic 后返回关系仍使用旧对象缓存，导致 `primary_topic_id` 为空。
- 刷新或直达主题页时路由守卫早于登录态恢复，错误跳转登录页。
- 状态枚举裸露英文；视频标题外层括号未清理；未归类筛选逻辑错误。
- pytest 配置误扫 archive 历史测试；开发环境缺少 pytest/trafilatura。

## 验证

- `.\.venv\Scripts\python.exe -m pytest -q`：67 passed。
- `frontend> npm run build`：通过。
- `alembic upgrade head`：在临时 SQLite 数据库通过。
- 本机 FastAPI 8008 健康检查通过。
- 浏览器登录、收集箱和主题页直达烟测通过。

## 风险与限制

- 尚未连接腾讯云 MariaDB。
- 尚未部署 FastAPI/Nginx，也未切换生产飞书机器人和 Local Agent。
- 旧飞书 Base 和旧表格仍保留，未执行生产清理。
- 测试告警包括 Starlette TestClient 和 FastAPI on_event 的弃用提示；不影响当前运行，但后续应迁移 lifespan。
