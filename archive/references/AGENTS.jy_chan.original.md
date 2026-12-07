# jy_chan project rules

## Source of truth

- 文档入口与阅读边界以 `docs/README.md` 为准。
- 当前架构与业务事实：优先阅读 `docs/current/`，尤其是 `docs/current/system-overview.md`。
- 前端页面、组件、视觉与交互改动：先阅读根目录 `design.md`，以 `frontend/src/assets/theme.css` 和现有组件为事实来源；优先复用/扩展现有组件，并在开发预览页验证状态与响应式。
- 单次任务统一使用 `docs/work/tasks/YYYY-MM-DD-topic/` 目录，内部至少包含 `task.md`；同一天同类任务可使用 `YYYY-MM-DD-HHmm-topic/`。
- 任务完成后的变更记录：`archive/changelog/CHANGELOG_YYYY-MM-DD.md`。
- 用户提供但暂不需要阅读的参考资料：`archive/references/`。
- 数据库事实：ORM 当前模型 + Alembic revisions + 实际 schema；AI memory 仅作线索。

## Deploy

- Linux 生产部署以 `docs/current/deployment.md` 为准。
- 一键部署入口为 `scripts/linux_bootstrap.sh` 和 `start_server.py`；Windows 本地入口为 `start_server_win.py`。
- 功能完成后检查依赖、环境变量、数据库迁移、前端构建和服务启动流程是否变化；如有变化，同步脚本、runbook 和测试。

## Local dev startup（Windows + Linux 一致规则）

- **测试 / 联调时统一走一键启动脚本**——Windows `start_server_win.py`、Linux `start_server.py`。**禁止**手动 `python main.py` + `npm run dev` 凑出来当作"项目启动方式"。
- **一键脚本会**：(1) `ensure_backend_env` 写 `DEBUG_MODE=true`；(2) **启动 nginx**（`find_nginx_executable` + `subprocess.Popen(nginx.exe)`）作为反向代理；(3) `kill_port_process(8001)` 清掉残留；(4) 拉起 backend；(5) `webbrowser.open("http://localhost")`。
- **项目正式入口是 `http://localhost`（nginx 80 端口代理），不是 `http://127.0.0.1:5173`（vite dev 直连）也不是 `http://127.0.0.1:8001`（FastAPI 直连）**。给用户报地址时只报 `http://localhost`。
- **手动起 backend / frontend dev 只能用于"看实时 logger / 调试"场景**；起完后必须验证 nginx 是否也已起来（脚本会 `check_nginx_process`）；如果只是手 `python main.py` 没启 nginx，frontend 静态资源 + 反代就全断了。
- **不要再忘记 nginx**。`start_server_win.py::start_nginx` 是必经步骤；任何"启动后端让用户测"的会话都必须先 `find_nginx_executable()` 看是否可执行。

## 用户验证交接（AI 必须重启并保持服务运行）

- **每次改完后端代码要交给用户验证时，AI 必须先自行重启后端并保持运行**：Windows 用 `python start_server_win.py`、Linux 用 `python start_server.py`，确认 `http://localhost` 可访问后再交付；**禁止把“让用户手动运行启动脚本”当作交接方式**。
- 一键脚本会自动 `kill_port_process(8001)` 清理旧后端再拉起，重复执行是安全的；nginx 未运行时脚本会负责启动。
- 交接前至少做一次健康检查（`GET /api/health`）与关键 API smoke；涉及前端改动时先 `npm run build` 再启动。
- 验证结束后如无特殊要求，保持服务运行，不要主动关停；确需停止时，明确告知用户已停止以及恢复方式。
- 给用户报地址只报 `http://localhost`，不报 vite 直连或 8001 直连地址。

## Worktree usage

- 小功能、单点修复、局部样式调整和小范围文档修改，默认直接在当前主工作区完成，不创建 worktree。
- 只有需求复杂、开发周期长、需要并行隔离或存在较高重构风险时，才可以考虑 worktree。
- 即使属于复杂需求，使用 worktree 前也必须先向用户说明原因、隔离范围和合并方式，并取得明确确认。
- 已有 worktree 在完成、合并和验证后应及时删除，避免后续 AI 在多个路径之间混淆当前开发入口。

## Before work

- 检查 cwd、Git root、分支和未提交变更。
- 新需求先建立 `docs/work/tasks/` 文件，记录需求、非目标、验收、风险、进度与遗留项。
- 涉及建表、删表、字段、索引、约束和数据迁移，先讨论业务语义、接口影响、性能、兼容和回滚；未确认前不得执行数据库结构变更。

## Code review handoff

- 完成任何代码、测试、配置、脚本、文档或 migration 修改后，最终回复必须列出所有修改文件及关键修改位置，行号为最终工作区中的 1-based 起始行号。
- **代码位置必须是可点击 Markdown 超链接**，显示文本使用项目相对路径，链接目标使用由当前工作区解析出的绝对路径；禁止只写行内代码路径或裸文本。标准格式：`[path/to/file.py:42](<workspace>/path/to/file.py:42)`。文档位置同理。该绝对路径只用于回复链接，不得写死到源码、配置、脚本或文档内容中。
- 同一文件存在多个独立关键修改位置时应分别列出，不得只给文件名、目录名或笼统变更摘要；每个位置需简要说明改了什么以及为什么修改。
- 修改清单应区分生产代码、测试、文档和数据库 migration，并同时报告验证证据、数据库/部署影响及未解决风险；删除文件无法跳转时，应明确列出原路径和删除原因。
- 在 commit 前后都以最终文件内容重新核对行号；不得引用已经过时的 diff 行号或无法点击的外部 URI。

## Learning-first collaboration

- 用户以 AI 产品经理学习为目标。开始开发、架构设计或编写实施计划前，先用通俗语言补齐与本任务直接相关的前置知识。
- 前置知识至少说明：核心名词、组件职责、真实调用链、为什么采用该设计、可选方案与取舍、关键评估指标，以及它在本项目中的对应文件或模块。
- 复杂概念优先按“通俗类比 → 准确定义 → 项目实例 → 常见误区 → 如何验收”的顺序讲解；英文缩写首次出现时给出中文全称或中文含义。
- 教学内容应服务于当前产品和技术决策，不堆砌无关理论；用户明确已掌握或要求跳过时可以简化。
- 新增 spec/plan 时增加“前置知识与决策依据”章节，记录已讨论的业务假设、公式、数据口径、替代方案和未确认项；涉及缠论核心规则时仍须遵守算法确认门禁。
- 未经回测、标注集或其他证据支持的观点不得写成已证实结论。例如“放量提高买卖点成功率”应先标记为待验证假设，并给出指标定义与回测方案。

## AI 协作边界与证据纪律

- AI 适合加速代码库梳理、方案比较、实现、整理和收敛，但不能替代用户对业务规则、缠论算法、安全边界、接口契约和高风险迁移做最终决定。
- 开始工作前区分四类信息：用户已确认事实、代码/数据库/测试反映的事实、AI 推断、尚未验证的假设。推断不得写成结论，假设不得静默变成业务规则。
- 复杂工作默认按“事实核对 → 假设与风险 → 方案与验收 → 实施 → 复核”推进；用户要求快速执行时可以压缩步骤，但必须在回复中说明跳过了哪些确认。
- 二进制、ABI、协议字段与顺序、安全字段、时区、数据血缘、旧系统兼容和历史行为原因必须通过源码、产物、脚本、测试、日志或实际运行复核，不得仅凭模型记忆或命名猜测。
- 当文档、代码、ORM、migration、测试或实际运行结果冲突时，先记录冲突和证据，不得静默选择一方并把另一套状态写成现行事实。
- 出现方向变化、从讨论进入实现、第二次大范围返工或上下文跨越多个独立功能时，应拆分新线程，并以 `docs/current/` 和相关代码为事实源重新建立上下文。
- 完成后不只交付代码：应同步更新适用测试、当前事实文档、任务记录、当日 changelog 和验收证据；长期结论进入 `docs/current/`，一次性过程进入 `archive/`。
- AI 是加速器和整理器，不是事实制造器；无法验证的内容必须明确标注“未验证”或“待确认”。

## Project work workflow

- 代码修改开始前，必须在 `docs/work/tasks/YYYY-MM-DD-topic/` 创建或更新 `task.md` 和 `plan.md`，并在 `docs/work/STATUS.md` 标注当前阶段。
- 可以继续使用外部 planning/implementation skill 作为方法，但项目内 task/design/plan 必须写入同一个任务目录，禁止写入 `docs/superpowers/` 或其他工具目录。
- 新任务使用 `docs/work/tasks/YYYY-MM-DD-topic/`，内部放 `task.md`，按需放 `design.md` 和 `plan.md`；未关闭问题使用 `docs/work/open-issues/`。并行 AI 对话必须使用不同任务目录。
- 不直接上来写代码。新增功能、行为变更、复杂文档或架构调整，先做简短设计和验收标准确认。
- 复杂任务先写人可读设计草案，再写 TDD 友好的实施计划。
- 实施阶段按小步任务拆分；只有任务可并行、写入范围清晰且不阻塞主线时才派发 subagent，并由主会话集成与复核。
- 功能/修复默认先写或更新测试，执行真实红/绿 TDD；遵守 YAGNI、DRY，不通过删除失败测试换取全绿。
- 遇到 bug、测试失败或异常行为，先复现、收集证据、定位根因，再改代码。
- 完成前自行验证：相关测试、构建、健康检查、Playwright/截图（前端）、数据库/迁移核对、文档与 changelog。
- 任务完成后，先提炼长期事实到 `docs/current/`，再把整个任务目录移动到 `archive/tasks/YYYY-MM-DD-topic/`，不得重新拆成 design/plan/task 三个平级目录。
- 不要在项目根目录长期保留 `task_plan.md`、`progress.md`、`findings.md` 等草稿。
- 模块/业务专项交接信息写入对应 current/work/archive 文档，不写入本文件。
## Chanlun algorithm changes

- 任何涉及缠论分型、笔、中枢、买卖点的修正、缺陷处理或行为变更，在修改生产代码和算法断言前，必须先完成根因分析并向用户展示完整计算链路；不得根据局部图形、单个端点或旧测试断言直接修改核心算法。
- 计算链路应按实际涉及范围展示：原始 K 线与 OHLC/编号 → 包含处理 → 分型识别 → 直接严格成笔 → 代理证明 → 自然延伸 → 共享连接点归位 → 中枢 → 买卖点，并明确区分哪些步骤实际发生、哪些步骤未发生。
- 必须给出完整公式、价格区间、raw/显示编号映射、比较符号、边界是否接触、候选点与证明点，以及每个判断条件的 True/False 结果，回答“为什么会出现这个结果或 bug”。
- 必须说明拟修改规则、影响范围、可能改变的后续笔/中枢/买卖点和回归风险，并让用户明确确认算法理解与修改方案；用户确认前只能诊断、记录证据和提出方案，不得修改算法实现。
- 用户确认后再按 TDD 修改：先建立能表达已确认业务规则的回归测试并验证 RED，再最小修改实现并验证 GREEN；用户可能不记得全部算法细节，AI 不得代替用户自行裁定核心缠论规则。

## Database

- Alembic 是唯一 schema migration 入口；应用运行时禁止 `Base.metadata.create_all()`、隐式建表、补字段或执行历史 SQL runner。
- 已执行 revision 不得修改；所有后续 schema 或数据变化新增 revision。
- 空库使用 `python -m app.db.migrate upgrade`；未版本化旧库必须在备份和复制库演练后使用 `python -m app.db.migrate adopt`。
- 禁止对未版本化的非空数据库直接 upgrade，禁止用手工 `stamp head` 绕过 adopt 校验。
- 应用启动只检查 Alembic head；部署时先 upgrade/check，再启动或重启后端。
- 同步更新模型、接口、spec、测试和部署步骤，并验证空库安装与旧版本升级路径。
- 涉及行情/信号时检查原始数据时间、派生数据、快照时间及算法 family/version 一致性。

## Backend done

- 运行相关测试。
- 只重启本项目后端，禁止宽泛杀死所有 Python/Node 进程。
- 执行健康检查和关键 API smoke test。
- 长任务验证幂等、断点续跑、连接回收和日志计数。

## Frontend done

- 新增或调整任何用户可见功能时，需求/设计确认阶段必须主动询问并明确响应式方案，至少覆盖桌面、平板、手机横竖屏的布局、导航、弹层、触控目标、滚动与状态保持；用户已给出明确方案时不得重复追问，应将其整理为可验收规则。
- 响应式设计不得只把桌面 CSS 等比缩小；应根据任务流决定重排、分步、抽屉或全屏交互，并在项目约定的固定 viewport 上验证关键路径、无重叠、无越界和可返回性。
- 运行测试并执行生产构建，确认 `frontend/dist` 可生成；dist 是否提交遵循 Git 规则。
- 使用 Playwright 在固定 viewport 验证关键流程并截图，检查 console/network/UI。
- E2E 使用隔离测试数据并在 finally/teardown 中清理，禁止污染真实业务数据。

## Encoding and platforms

- 源码与 Markdown 使用 UTF-8；禁止乱码与无意 BOM。
- 不通过不可靠的 Windows shell 管道写入中文；落盘后用 Python 按 UTF-8 解码验证。
- 兼容 Windows 开发和 Linux 生产；路径、shell、换行、权限、host 绑定和服务管理分别核对。

## Timezone and audit timestamps

- 当前全模块口径：应用数据库 `DATETIME` 均表示北京时间（`Asia/Shanghai`），包括回测、知识库、聊天、Memory、留言、策略和行情；由 `beijing_now_naive()` 显式生成当前时间，禁止新增 `CURRENT_TIMESTAMP`、`func.now()`、UTC 裸值或服务器本地时钟写入。
- 外部带时区输入使用 `to_beijing_naive()` 规范化后入库；Unix 秒、`time.time()`、`monotonic()`、JWT 协议 UTC 各保留明确语义，不为统一数据库时间而对数字机械加八小时。纯交易日期不做时区位移。
- 历史时间迁移必须先停写、备份并在复制库演练；检查 MySQL `ON UPDATE` 的副作用，不能凭“差八小时/生命周期超过六小时”猜测来源。混合列逐单元格记录 keep/set 和证据，未知原值如实报告，不伪造恢复。
- 已执行的 `20261029_01..03` 不得修改、重跑或手工 stamp；非空旧库跨越这些历史迁移会被 preflight 拒绝，不得关闭保护绕过。当前修复入口为新增 `20261029_04` 和审核清单，详情见 `docs/current/engineering-contracts.md` 与部署 runbook。本地验收不代表公网已迁移。
- 用户可见的审计时间必须由 API 输出带明确时区的 ISO-8601 字符串，统一使用 `Asia/Shanghai (UTC+08:00)` 展示；禁止把无时区 `datetime.isoformat()` 直接返回给前端。
- 前端禁止直接 `replace('T', ' ')`、`slice(0, 19)` 或使用浏览器本地时区显示审计时间；统一使用 `frontend/src/utils/formatAuditDateTime.js`，固定 `Asia/Shanghai`。
- 新增或修改用户、邮件、同步任务、登录、权限、通知等时间字段时，必须增加 UTC/北京时间边界回归测试，并检查 UTC、`America/New_York`、`Asia/Shanghai` 浏览器时区显示结果一致。
- `kline_data.trade_time` 是行情发生时间，不是审计时间；后端 Unix 时间戳和前端行情时间格式化必须分别显式使用 `Asia/Shanghai`，不能复用审计时间转换工具，也不能调用浏览器本地时区的 `Date#getHours()`/`toLocaleString()` 显示 K 线时间。

## Python version compatibility

- 本机开发与 CI 默认 Python 3.12+；但服务器（OpenCloudOS / CentOS / Ubuntu LTS 自带）实际 Python 普遍在 3.10 / 3.11。任何 Python 3.12-only 语法都会让 systemd 反复 exit-code 1、8001 没人监听、nginx 返回 502，且这种 502 与依赖缺失无关，看 `journalctl -u jy-chan-backend` 会看到 `SyntaxError`。
- 禁用 PEP 701（3.12 f-string 重写）语法糖，除非有显式版本守卫：
  - **f-string 表达式里禁止包含反斜杠转义**。例如：

    ```python
    # 以下在 Python 3.10 / 3.11 上直接 SyntaxError
    title = f"{code_match.group(1)}{'\u3001'.join(terms)}\u5224\u65ad"
    # 正确写法：先提取变量再拼接
    joined_terms = '\u3001'.join(terms)
    title = f"{code_match.group(1)}{joined_terms}\u5224\u65ad"
    ```

  - 其他 3.12 才放开的语法（嵌套 f-string 表达式重用同一引号、跨多行 f-string 表达式、`type` 语句等）默认禁止；如必须用，在 `requirements.txt` 与 `start_server.py` 中加 Python 版本判断。
- **改动 Python 代码后必须跑跨版本语法检查**（无第三方依赖，CI 里加一条 step 即可）：

  ```bash
  python -c "import ast, pathlib
  for p in pathlib.Path('backend').rglob('*.py'):
      s = p.read_text(encoding='utf-8', errors='replace')
      for minor in (10, 11):
          ast.parse(s, feature_version=(3, minor))"
  ```

  这条检查必须在 PR 阶段挡住；下游服务器不可能天天跑。
- `ast.parse(feature_version=...)` 不能完整识别 PEP 701 的 f-string 表达式反斜杠限制；涉及 f-string 时还必须使用真实 Python 3.10/3.11 执行 `python -m py_compile` 或 `python -m compileall -q backend`。本地只有 Python 3.12 时，可在目标 Linux 服务器或 CI 的 Python 3.11 环境补做真实编译检查。
- 提交 Python 改动时必须在 commit message 写明已对 3.10 / 3.11 做 `ast.parse` 及真实 Python 3.11 编译检查（适用时），否则视为不完整 PR。
- 新增 Python 依赖必须在同一 commit 把包名加进 `backend/requirements.txt`，并核对服务器 venv 是否需要 `pip install -r requirements.txt`（`start_server.py` 自动做；手动 `git pull` + 重启不会做——见 `docs/current/deployment.md` 踩坑记录）。

## Documentation

- 重大架构变化同步更新 `docs/current/`，再更新当前工作记录和当天详细 changelog。
- 当前文档只描述当前状态；历史决策、已完成任务和旧实现只进入 `archive/`。
- 当前文档不得链接 `archive/`、旧 task 或旧 plan。
- 文档修改后运行 `python scripts/check_docs.py` 和 `tests/test_docs_structure.py`。
- 任务过程中更新任务进度；完成后记录验证、数据库/部署影响和遗留问题。

## User-facing changelog

- 每次完成用户可感知的功能、修复或交互变化时，必须同时更新两份日志：当天详细 `archive/changelog/CHANGELOG_YYYY-MM-DD.md` 和统一用户日志 `archive/changelog/CHANGELOG.md`。
- 两份日志职责固定：每日详细日志供开发、测试、运维和审计追溯，保留实现、测试、部署、迁移与风险事实；统一日志只面向普通用户。
- 统一更新日志按日期倒序维护；最新日期固定追加在文件顶部。若同一天已有章节，更新原章节，不重复创建日期。
- 统一日志只写用户能理解的新功能、问题修复和体验改进，按主题合并同类小项；不得写测试命令、部署过程、接口/数据库/组件/算法实现、文件命名、内部类名或敏感配置。
- 每章的 `published_at` 注释用于公告已读判定，新增或修订日期必须保留带时区的时间。用户日志历史日期不得因改版删除。
- 每日详细 CHANGELOG 继续作为技术审计记录，不得因生成统一日志而删除、覆盖、压缩或合并掉原文件。
- 更新日志版本以统一文件顶部最新日期为准；更新后必须运行 `tests/test_user_facing_changelog.py`，并验证 `GET /api/changelog` 与前端更新日志模态框能按 UTF-8 正确加载和渲染最新内容。

## Artifact output contract

测试脚本、运行产物和长期证据必须按以下唯一边界存放：

| 产物 | 唯一落点 | 生命周期 |
|---|---|---|
| 永久 Python 测试和 fixtures | `tests/` | Git tracked，长期维护 |
| 永久前端单元/E2E 测试 | `frontend/tests/` | Git tracked，长期维护 |
| 可复用诊断、基准和运维脚本 | `scripts/` | 只有在至少一个独立任务仍会复用、且通过代码审查后才可进入 |
| 当前任务临时脚本和中间文件 | `tmp/<YYYY-MM-DD-topic>/` | 任务结束前删除 |
| 当前任务测试截图、报告、JSON、日志和诊断输出 | `test-results/<YYYY-MM-DD-topic>/` | 任务结束前删除 |
| 需要长期审计的提炼证据 | `archive/tasks/<YYYY-MM-DD-topic>/evidence/` | 跟随任务归档，只保存少量有长期价值的脚本、结论、哈希或证据 |

强制规则：

- 禁止在项目根目录创建 `tmp_*`、截图、日志、JSONL、一次性脚本、`test_output/` 或 `backend/test_output/`。
- 单次任务脚本不得直接写入 `scripts/`；只有确认可复用后才提升，否则放 `tmp/<date-topic>/` 并在任务结束删除。
- 普通 pytest 使用 `tmp_path`，不得把单元测试临时文件写进仓库 `tmp/`。
- 浏览器测试和接口验证的截图、trace、报告必须写 `test-results/<date-topic>/`；不得写到仓库根目录、`frontend/` 根目录或当前工作目录。
- 代码中的输出路径必须从项目根目录或显式配置构造，禁止依赖启动命令的当前目录。
- 任务结束前必须先提炼长期资产到 `archive/tasks/<date-topic>/evidence/`，再删除 `tmp/` 和 `test-results/` 中的任务产物；不能把整批截图或日志直接当长期证据。
- 每个任务完成前必须运行 `python scripts/check_workspace_hygiene.py`；检查失败不得声明任务完成。
- 最终回复必须列出本任务产生的临时路径、已清理内容和仍保留的长期证据。

## Cleanup and Git

- `tmp/` 只供当前任务临时使用，不是源码、文档或长期证据的存放处。任务结束前必须列出本任务写入过哪些 `tmp/` 路径，完成归档或验证后及时清理，不得把临时脚本、截图、日志和诊断 JSON 长期留在 `tmp/`。
- 新生成的测试证据和浏览器截图统一写入 `test-results/`；`test_output/` 已退休。若发现程序重新创建 `test_output/`，先修复写入路径，不得重新把它加入忽略规则。
- `tmp/backups/`、数据库备份、migration 审核快照和事故证据不按普通缓存处理；批量删除前必须核对 manifest、校验和、恢复方式、仓库外副本和用户确认。
- `tests/`、`scripts/`、缓存、日志、测试输出、构建输出和本次任务临时文件，仅在确认无引用、无审计价值后清理。
- 不得把 `tests/`、`scripts/` 整个目录视为临时目录；删除被 Git 跟踪的文件前检查用途、引用、替代方案和历史，并取得用户确认。
- 不通过删除失败测试换取全绿；只有旧契约已废弃且有替代测试时才允许删除。
- 不在项目根目录长期保留 `task_plan.md`、`progress.md`、`findings.md` 等工具草稿；有效内容合并到 `docs/work/tasks/` 后清理。
- 完成定义：代码 + 测试 + 重启/构建 + Playwright/截图 + 数据库核对 + 文档 + 清理。
- 完成并确认无误后可以 commit；未经用户明确要求不得 push 或部署。

## Data verification

- 数据同步必须记录起止时间、股票数、成功数、失败数。
- 后台任务必须支持恢复和断点续跑。
