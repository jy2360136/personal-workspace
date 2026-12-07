# 实施计划

- [x] 创建 Phase 3～5 表、字段和核心飞书视图。
- [x] 扩展配置和 LarkCli 通用能力。
- [x] 实现 KnowledgeService 与 SQLite FTS5 索引。
- [x] 实现 ResearchExecutor、Evidence 和外部资料 Adapter。
- [x] 实现 CreationExecutor、Draft 和云文档。
- [x] 实现 ReviewService、周报/月报、缺口、主题建议和复习。
- [x] 实现主题关系、观点演变和学习路径。
- [x] 扩展机器人研究/创作/复盘路由和 CLI。
- [x] 增加 Phase 3～5 自动化测试。
- [x] 真实运行 Research、Creation、Weekly、Monthly、Gaps、Topics。
- [x] 真实提交 Relations、Evolution、Learning Path 任务。
- [x] 重新部署腾讯云飞书机器人。
- [x] 验证腾讯云机器人和 jy_chan 健康。
- [x] 更新 current 文档和 PRD 差距。

## 验证命令

```powershell
.\.venv\Scripts\python.exe scripts\setup-phase3-phase5.py --config config\local.json
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe scripts\check_workspace_hygiene.py
.\.venv\Scripts\personal-ai-os.exe knowledge index --config config\local.json
.\.venv\Scripts\personal-ai-os.exe knowledge search --config config\local.json --query "存量竞争"
```

## 后续

- 按用户 UI/UX 意见整理飞书视图和仪表盘。
- 增加大纲确认和稿件版本。
- 配置搜索 Key、语义 RAG 和关系可视化。
- 做并发领取与断网恢复压测。
