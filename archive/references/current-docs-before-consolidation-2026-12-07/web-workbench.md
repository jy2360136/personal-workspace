# Web 工作台与 API

## 本地启动

后端：

~~~powershell
C:\python311\python.exe -m uvicorn personal_ai_os.main:app --app-dir backend --host 127.0.0.1 --port 8008
~~~

前端：

~~~powershell
cd frontend
npm install
npm run dev
~~~

浏览器打开 `http://127.0.0.1:5173`。

本地开发默认用户由 `PERSONAL_AI_OS_ADMIN_USERNAME` 和 `PERSONAL_AI_OS_ADMIN_PASSWORD` 决定；不要把开发默认密码带到生产。

## 主要 API

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 健康检查 |
| POST | `/api/auth/login` | Cookie 登录 |
| POST | `/api/quick-input` | Web 快速输入 |
| GET | `/api/inbox/sources` | 收集箱来源 |
| GET | `/api/sources/{id}` | 来源详情、章节、AI 笔记和锚点 |
| POST | `/api/sources/{id}/discard` | 软废弃来源，保留原始消息 |
| POST | `/api/sources/{id}/process` | 幂等创建重新解析任务；可传 `replace_pending` |
| POST | `/api/notes/{id}/accept` | 采纳笔记 |
| POST | `/api/notes/{id}/reject` | 废弃笔记，可提交 `reason` |
| GET | `/api/learning/feedback` | 查询学习反馈 |
| GET | `/api/learning/profile/latest` | 读取最新学习画像 |
| POST | `/api/learning/profile/rebuild` | 根据废弃原因重建学习画像 |
| POST | `/api/notes/{id}/link-topic` | 关联主题 |
| POST | `/api/notes/{id}/grilling/start` | 开始 AI 笔记深入会话 |
| POST | `/api/grilling/{id}/chat` | 继续追问并返回 AI 分析 |
| GET | `/api/topics/tree` | 主题树 |
| POST | `/api/topics` | 创建 Topic/Subtopic |
| POST | `/api/topics/{id}/research` | 创建主题研究任务 |
| POST | `/api/ingest/feishu` | 飞书机器人入口 |
| POST | `/api/agent/devices/register` | 注册/更新设备 |
| POST | `/api/agent/devices/heartbeat` | 设备心跳 |
| POST | `/api/agent/jobs/claim` | Local Agent 领取任务 |
| POST | `/api/agent/jobs/{id}/heartbeat` | 续租并更新阶段/进度 |
| POST | `/api/agent/jobs/{id}/checkpoint` | 保存检查点 |
| POST | `/api/agent/jobs/{id}/complete` | 回写正文、章节、锚点与 AI 笔记 |
| POST | `/api/agent/jobs/{id}/fail` | 失败重试或终止 |

## 认证边界

- 用户接口使用 HttpOnly Cookie。
- 飞书入口和 Agent 接口使用 `x-agent-token`。
- Agent 完成任务必须携带领取时返回的 `x-claim-token`。
- 密钥不进入前端、飞书表格或日志。

## 验收方式

1. 登录并刷新页面，确认仍停留在当前页面。
2. 在左侧来源区切换待处理、已处理、已废弃；在右侧 AI 笔记区切换待审核、已归类、未归类、已废弃。
3. 点击一张笔记的采纳、废弃、关联主题；废弃时填写原因。
4. 新建 Topic 和 Subtopic。
5. 在主题页点击开始研究，确认 Job 进入队列。
6. 在来源头部确认类型化文稿标题、上传时间，展开字幕/正文，并测试“废弃”位于“打开原文”左侧。
7. 在 AI 笔记卡片内点击“继续深入”，直接输入判断并确认返回分析；讨论不限轮数。
8. 检查正文完整展示；点击“废弃”填写原因并确认；查询 `/api/learning/feedback` 验证原因已持久化。
9. 用浏览器计算样式确认来源摘要 15px、字幕 14px、AI 笔记标题 16px、正文 15px。
10. 视频/文章应显示章节和独立滚动区；点击高亮原文跳到知识卡，点击“定位原文”跳回并显示“返回刚才的笔记”。随想不应有高亮或定位按钮。
11. 用 API 测试确认重复 URL 只保留一个 Source，但保留多条 RawMessage。
