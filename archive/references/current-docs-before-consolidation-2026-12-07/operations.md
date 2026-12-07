# 运行与换机流程

## 设备分工

- 家里高性能 Windows：唯一 Local Agent 与本地 ASR 执行节点。
- 公司低性能笔记本：只安装飞书客户端或访问网页，不运行 Agent，不下载 ASR 模型。
- 手机：直接私聊飞书机器人录入文字或视频链接。

## 首次在家里电脑运行

```powershell
powershell -ExecutionPolicy Bypass -File scripts\bootstrap.ps1
```

脚本会：

1. 安装飞书 CLI 的 Node 依赖。
2. 创建主项目 `.venv`。
3. 创建独立的 `data\envs\qwen3-asr` 环境并下载 Qwen3-ASR-1.7B。
4. 生成 `.env` 和 `config\local.json`。
5. 启动飞书 OAuth。

没有 NVIDIA GPU 时可跳过本地 ASR：

```powershell
powershell -ExecutionPolicy Bypass -File scripts\bootstrap.ps1 -SkipLocalASR
```

Windows 上如出现 TPM/DPoP 签名错误，先执行：

```powershell
node node_modules\@larksuite\cli\scripts\run.js config set dpop disabled
```

然后重新登录。凭证仍保存在本机 `.auth/`，不提交仓库。

## 检查

```powershell
.\.venv\Scripts\personal-ai-os.exe doctor
.\.venv\Scripts\personal-ai-os.exe connect --check-only
node node_modules\@larksuite\cli\scripts\run.js event consume im.message.receive_v1 --as bot --dry-run
```

## 注册并运行主力 Agent

```powershell
.\.venv\Scripts\personal-ai-os.exe agent register --config config\local.json --device-name home-pc
.\.venv\Scripts\personal-ai-os.exe agent run --config config\local.json --interval 15
```

公司笔记本不执行以上命令。

## 启动飞书机器人

前台：

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start-feishu-bot.ps1
```

后台：

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start-feishu-bot.ps1 -Background
```

日志：

```powershell
Get-Content logs\feishu-bot.log -Tail 100
```

机器人使用飞书 WebSocket，不需要公网地址。

## 飞书机器人路由

- 文字：写入 Inbox；如果 OpenCode Go 已配置，同时整理并回写结果。
- Bilibili / YouTube 链接：写入 Inbox，并创建 `视频处理` Agent Job。
- 默认只接受私聊和白名单发送者。
- 去重状态：`config\feishu-bot-state.local.json`。

## 提交视频任务（CLI 备用入口）

```powershell
.\.venv\Scripts\personal-ai-os.exe job submit `
  --config config\local.json `
  --title "视频学习" `
  --job-type "视频处理" `
  --priority P1 `
  --input '{"url":"https://www.youtube.com/watch?v=...","focus":"重点关注..."}'
```

## ASR 配置

默认值：

- 目标切片 180 秒。
- 最大切片 240 秒。
- 切点搜索 8 秒。
- 音频重叠 2 秒。
- context 120 字。
- 显存比例 0.88。

可在 `.env` 覆盖：

```env
ASR_PROVIDER=local-qwen3
QWEN3_ASR_PYTHON=D:\personal-workspace\data\envs\qwen3-asr\Scripts\python.exe
QWEN3_ASR_MODEL=D:\personal-workspace\data\models\Qwen3-ASR-1.7B
ASR_TARGET_CHUNK_SECONDS=180
ASR_MAX_CHUNK_SECONDS=240
ASR_OVERLAP_SECONDS=2
ASR_CONTEXT_CHARS=120
ASR_ENERGY_SCAN_SECONDS=8
ASR_MEMORY_FRACTION=0.88
```

未来换更强显卡时，优先调整 `ASR_TARGET_CHUNK_SECONDS`、`ASR_MAX_CHUNK_SECONDS` 和 `ASR_MEMORY_FRACTION`，不需要改代码。

## 目录

- 密钥：`.env`，不提交。
- 本地配置：`config\local.json`，不提交。
- Device UUID：`config\device.local.json`，不提交。
- 机器人去重：`config\feishu-bot-state.local.json`，不提交。
- 任务产物：`data\jobs\<job_id>\`，不提交。
- ASR 独立环境：`data\envs\qwen3-asr`。
- ASR 模型：`data\models\Qwen3-ASR-1.7B`。
- 日志：`logs\`。

## 腾讯云常驻机器人

目标服务器：`43.139.12.187`（连接信息以 `D:\jy_chan\docs\current\deployment.md` 为准）。

隔离部署：

- `/opt/personal-ai-os-bot`
- systemd：`personal-ai-os-bot`
- 独立用户：`personalaios`
- 不修改 `/opt/jy_chan`
- 不修改现有 Nginx、MariaDB 或缠论服务
- 不开放新的公网端口；机器人主动建立飞书 WebSocket

部署命令：

```powershell
powershell -ExecutionPolicy Bypass -File scripts\deploy-feishu-bot-tencent.ps1
```

该脚本先检查私钥：

```text
C:\Users\Administrator\.ssh\jy_chan_tencent2
```

私钥不存在时会立即停止，不会连接或修改服务器。

部署后：

```bash
systemctl status personal-ai-os-bot
journalctl -u personal-ai-os-bot -n 100 --no-pager
```

机器人 Base 写入优先使用应用身份。需要在飞书开放平台为应用开通：

- `base:field:read`
- `base:record:create`
- `base:record:read`
- `base:record:update`
- `base:table:read`

## Phase 3～5 初始化与验证

首次在新飞书 Base 中启用知识管理、研究、创作和复盘能力：

```powershell
.\.venv\Scripts\python.exe scripts\setup-phase3-phase5.py --config config\local.json
```

脚本是幂等的，会补充缺失的数据表、字段和核心视图；飞书 API 限流时会自动重试。已存在的表和字段不会被删除。

创建/修复三个用户工作台：

```powershell
.\.venv\Scripts\python.exe scripts\setup-learning-workbenches.py --config config\local.json
```

重建本地知识索引：

```powershell
.\.venv\Scripts\personal-ai-os.exe knowledge index --config config\local.json
.\.venv\Scripts\personal-ai-os.exe knowledge search --config config\local.json --query "要搜索的内容"
```

## 知识管理命令

```powershell
# 将 Thought 转为 Topic
.\.venv\Scripts\personal-ai-os.exe knowledge promote `
  --config config\local.json `
  --thought-id thought-xxx `
  --topic-name "主题名称" `
  --topic-type "研究主题"

# 建立实体与 Topic 的关系
.\.venv\Scripts\personal-ai-os.exe knowledge link `
  --config config\local.json `
  --record-type note `
  --record-id note-xxx `
  --topic-id topic-xxx `
  --relation supports
```

`record-type` 支持 `source`、`note`、`thought`、`question`、`evidence`、`draft`。

## 研究与创作

```powershell
# 研究任务；--url 可以重复，用于手工指定公开资料
.\.venv\Scripts\personal-ai-os.exe research start `
  --config config\local.json `
  --query "要研究的问题" `
  --title "研究标题" `
  --topic-id topic-xxx `
  --url "https://example.com/reference"

# 创作任务
.\.venv\Scripts\personal-ai-os.exe draft start `
  --config config\local.json `
  --title "文章标题" `
  --content-type "文章" `
  --topic-id topic-xxx `
  --evidence-id evidence-xxx `
  --instruction "写作要求"
```

外部自动搜索可选配置以下任一 Key，不配置时仍支持手工 URL 和已有知识：

```env
TAVILY_API_KEY=...
BRAVE_SEARCH_API_KEY=...
```

Key 只放 `.env` 或云服务安全环境，不写入飞书。

## 复盘、复习和学习路径

```powershell
.\.venv\Scripts\personal-ai-os.exe review weekly --config config\local.json
.\.venv\Scripts\personal-ai-os.exe review monthly --config config\local.json
.\.venv\Scripts\personal-ai-os.exe review gaps --config config\local.json
.\.venv\Scripts\personal-ai-os.exe review topics --config config\local.json
.\.venv\Scripts\personal-ai-os.exe review relations --config config\local.json
.\.venv\Scripts\personal-ai-os.exe review evolution --config config\local.json
.\.venv\Scripts\personal-ai-os.exe review path --config config\local.json
.\.venv\Scripts\personal-ai-os.exe review due --config config\local.json
.\.venv\Scripts\personal-ai-os.exe review mark --config config\local.json --note-id note-xxx
```

这些任务会进入 Agent Jobs，由家里电脑领取；腾讯云只负责创建任务。

## 机器人新增指令

- `研究：问题或主题`：创建 Research Job。
- `创作：标题或要求`：创建 Creation Job。
- `周报` / `月报`：创建复盘 Job。
- `知识缺口`：创建知识缺口分析 Job。
- `主题建议`：从未归类内容建议 Topic。
- `主题关系`：根据共同资料建议主题间关系。
- `观点演变`：基于 Thoughts 时间线生成观点变化报告。
- `学习路径`：生成阶段性学习路径。

## 最终自检

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe scripts\check_workspace_hygiene.py
.\.venv\Scripts\personal-ai-os.exe doctor
```

云端机器人：

```bash
systemctl is-active personal-ai-os-bot
journalctl -u personal-ai-os-bot -n 100 --no-pager
```

同时确认原有缠论服务不受影响：

```bash
systemctl is-active jy-chan-backend
curl -fsS http://127.0.0.1/api/health
```



## 2026-12-03 用户工作台与本地启动工具

重建用户工作台投影：

```powershell
.\.venv\Scripts\python.exe scripts\setup-workbench-projections.py --config config\local.json
.\.venv\Scripts\python.exe scripts\rebuild-workbench-projections.py --config config\local.json
```

本地运行工具：

```text
D:\personal-workspace\tools\PersonalAIOS.exe
```

双击后会：

1. 检查飞书待处理任务。
2. 启动本地 Agent 逐个处理。
3. 重建工作台投影。
4. 弹出处理完成提示。

安装/移除登录自启：

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install-agent-autostart.ps1
powershell -ExecutionPolicy Bypass -File scripts\uninstall-agent-autostart.ps1
```

当前登录自启通过 Windows Startup 文件夹快捷方式实现，不需要管理员权限。

关键词升级主题：

1. 打开 `01 收集箱 / 收集箱关键词词云` Dashboard 或 `关键词词云` 表。
2. 在 `关键词排行` 中把目标关键词的 `转为主题` 改为 `待处理`。
3. 运行 `PersonalAIOS.exe`。
4. 工具会创建 Topic、回写 Topic ID，并刷新工作台投影。

公众号文章入口：

- 私聊机器人发送 `https://mp.weixin.qq.com/...`。
- 机器人创建 `文章分析` Job。
- 家里 Agent 使用 Trafilatura 抽取正文，生成学习档案、Notes 和 Questions。
