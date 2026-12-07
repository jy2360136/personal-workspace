# ChatGPT 第二轮：V2 重构实施规格

这次我建议不再讨论概念架构，而是直接把 Personal AI OS 定义为一个可以交给 Codex 执行的 V2 数据模型与业务流程重构项目。

我先明确一个核心原则：

V2 不推翻现有系统，不重写 Local Agent，不更换飞书 Base，不为了架构完整性继续增加大量表。优先消除重复数据、错误主题、重复投影和操作入口分散的问题。

我会做三个重要调整：

减少实体，明确权威数据源。 用户看到的工作台尽可能直接使用业务表视图，而不是再复制一份数据。

主题治理与知识提取分离。 AI 只能提出主题建议，正式 Topic 必须经过确认；Topic 的合并、拆分、封存必须可追溯、可撤销。

业务状态与 Agent 执行状态分离。 Source、Question、Topic、Draft 管自己的业务生命周期；Agent Jobs 只负责执行任务；Actions 负责告诉用户下一步做什么。

另外，有一个实施边界需要提前说明：目前提供的是项目全盘汇总，并没有提供 17 张表的完整字段定义、实际飞书 Base Schema 和所有 126 条记录。因此，下面给出的是 V2 的目标 Schema 和审计规则，而不是假装已经核实了所有现有字段。Codex 必须先读取项目代码、飞书字段映射和实际数据，再生成迁移映射，不能根据本规格擅自猜测历史数据。

Personal AI OS V2 重构实施规格

项目版本

V2.0

项目

	

约束




主数据平台

	

飞书多维表格




执行环境

	

家庭 Windows Local Agent




消息入口

	

腾讯云飞书机器人




数据迁移

	

原地升级，不新建 Base




前端

	

仅飞书原生能力




兼容性

	

现有 Agent Jobs 和解析流程继续可用




数据安全

	

迁移前快照、操作日志、可回滚




核心目标

	

减少用户困惑，提升知识流转可理解性

0. V2 总体设计决策

先把几个容易产生分歧的问题定下来。

设计问题

	

V2 最终决定




Thoughts 是否独立保留

	

废弃独立实体，合并进 Inbox




收集箱是否独立存储

	

不存储，改成 Inbox 视图




主题工作台是否独立存储

	

不存储，改成 Topics 视图




主题深入是否独立存储

	

不再维护重复投影，改成关联视图




创作发布是否独立存储

	

不存储，改成 Drafts 视图




Topic 是否允许父子关系

	

允许，支持多级




Note 是否允许多个 Topic

	

允许，一个 Primary，多个 Secondary




Topic 是否允许自动创建

	

不允许 AI 直接创建正式 Topic




Topic 是否允许合并

	

允许，必须保留操作记录




Topic 是否允许拆分

	

允许，原 Topic 保留为父主题




Note 是否允许重复生成

	

不允许相同来源和提取版本重复生成




Actions 是否作为统一待办

	

新增




Knowledge Links 是否保留

	

保留为关系索引，不作为第二套独立关系真相




是否拆 Base

	

暂不拆




是否增加自定义前端

	

不做

这里有一个重要的架构约束：

同一份业务数据只能有一个权威存储位置。

例如：

Notes 表是 Note 的唯一真实数据源。

Topics 表是 Topic 的唯一真实数据源。

Drafts 表是 Draft 的唯一真实数据源。

主题工作台不能再复制一份 Topic 数据。

创作发布不能再复制一份 Draft 数据。

飞书视图只负责展示和筛选，不负责创建第二套业务数据。

1. 飞书 V2 目标数据表
1.1 最终表清单

我建议 V2 正式使用 14 张业务和系统表，另外保留一张只读关系索引表。

V2 Base 目标表结构

共 15 张表；其中 14 张业务/系统表，1 张关系索引表。

A. 核心知识数据

Inbox

Sources

Notes

Questions

Topics

Evidence

Drafts

Reviews

B. 主题治理和行动

Topic Proposals

Topic Aliases

Topic Operations

Actions

C. Agent 系统数据

Agent Jobs

Agent Devices

D. 关系索引

Knowledge Links

只读派生

其中，关键词统计不再作为核心知识实体，而是作为可重建的统计数据。

如果原来的关键词排行表需要保留，可以放在系统区域，作为统计投影。

1.2 通用字段约定

所有核心实体统一使用以下规则：

字段

	

类型

	

规则




ID

	

文本

	

系统生成，永久不变




Created At

	

日期时间

	

首次创建时间




Updated At

	

日期时间

	

最近更新时间




Created By

	

单选/文本

	

User / AI / Agent / System




Record Version

	

数字

	

每次有效修改递增




Is Deleted

	

复选框

	

默认否，采用逻辑删除

建议 ID 采用有类型前缀的稳定 ID：

纯文本
SRC_xxxxxxxxxxxx
NTE_xxxxxxxxxxxx
QUE_xxxxxxxxxxxx
TOP_xxxxxxxxxxxx
EVD_xxxxxxxxxxxx
DRF_xxxxxxxxxxxx
ACT_xxxxxxxxxxxx
TPR_xxxxxxxxxxxx

ID 不使用飞书 Record ID 作为业务主键。

飞书 Record ID 只作为平台定位符，业务 ID 在飞书重建、迁移、导入导出后仍然保持不变。

另外，Record Version 不是飞书天然提供的乐观锁。它只是版本标记，真正的并发控制由后端操作协调器实现，后面会详细规定。

1.3 Inbox：原始输入收集表
保留并重构

职责：承接机器人、手工输入、URL 等原始提交，并记录处理过程。

字段

	

类型

	

说明




Inbox ID

	

文本，主键

	

INB_xxx




原始输入

	

多行文本

	

用户提交的完整内容




输入类型

	

单选

	

Idea / Video / Article / Web / Other




来源平台

	

单选/文本

	

Bilibili / YouTube / WeChat / Manual




原始 URL

	

URL/文本

	

用户提交的 URL




标准化 URL

	

文本

	

去除无意义参数后的 URL




接收时间

	

日期时间

	

捕获时间




处理状态

	

单选

	

Captured / Pending / Processing / Completed / Failed / Ignored




Source

	

关联 Sources

	

处理后生成的来源




Agent Job

	

关联 Agent Jobs

	

对应执行任务




AI 整理结果

	

多行文本

	

灵感整理结果




处理错误

	

多行文本

	

错误原因




Record Version

	

数字

	

版本号

注意：

Inbox 是入口记录，不是长期知识仓库。

灵感可以先存在 Inbox 中，经过 AI 整理后再生成 Source 和 Note。

废弃 Thoughts 独立表。

原 Thoughts 中的内容迁移到 Inbox 的 AI 整理结果字段；如果其内容已经形成独立知识观点，则在审核后迁移为 Note。

不能简单删除 Thoughts 中的历史数据。

1.4 Sources：原始来源表
保留

职责：保存真正具有追溯价值的原始信息来源。

字段

	

类型

	

说明




Source ID

	

文本，主键

	

SRC_xxx




Source Title

	

文本

	

原始标题




Source Type

	

单选

	

Idea / Video / Article / Web / Book / Document / Other




Source URL

	

URL/文本

	

原始地址




Canonical URL

	

文本

	

规范化地址




Source Platform

	

文本/单选

	

来源平台




Author

	

文本

	

作者




Published At

	

日期时间

	

原始发布时间




Captured At

	

日期时间

	

系统收集时间




Summary

	

多行文本

	

来源摘要




Raw Content Location

	

URL/文本

	

本地文件或学习档案地址




Processing Status

	

单选

	

Pending / Processing / Parsed / Failed / Ready




Fingerprint

	

文本

	

内容幂等指纹




Inbox

	

关联 Inbox

	

原始输入记录




Related Topics

	

关联 Topics，多选

	

相关主题




Record Version

	

数字

	

版本号

特别注意：

Source 不应该复制整篇文章正文、整个视频字幕到飞书单元格里。

原始内容可以保存在本地学习档案或文件系统，飞书保留：

标题。

摘要。

原始链接。

文件位置。

处理状态。

来源指纹。

对于纯文字灵感，Source Type 使用 Idea，原始内容可放在 Raw Content Location 指向的学习档案，或者在 Source 增加可选的 Raw Text 字段。

1.5 Notes：知识笔记表
保留并重点重构

职责：保存 AI 提取或用户整理后的独立知识单元。

字段

	

类型

	

说明




Note ID

	

文本，主键

	

NTE_xxx




Note Title

	

文本

	

知识标题




Note Content

	

多行文本

	

知识内容




Note Type

	

单选

	

Concept / Method / Fact / Opinion / Case / Experience / Summary




Source

	

关联 Sources，多选

	

来源




Source Location

	

多行文本

	

原文段落、时间戳、页码




Original Excerpt

	

多行文本

	

原文摘录




Primary Topic

	

关联 Topics，单选

	

主要归属




Related Topics

	

关联 Topics，多选

	

次要关联




Review Status

	

单选

	

Pending / Confirmed / Rejected




Knowledge Confidence

	

数字

	

0～1，AI 置信度




Extractor Version

	

文本

	

提取器版本




Extraction Key

	

文本

	

幂等键




Created At

	

日期时间

	

创建时间




Updated At

	

日期时间

	

更新时间




Record Version

	

数字

	

版本号

这里有两个重要设计：

第一，Primary Topic 只能有一个。

第二，Related Topics 可以有多个。

例如：

纯文本
Note：Agent 短期记忆机制

Primary Topic：
  Agent 记忆机制

Related Topics：
  AI Agent
  AI 个人知识管理

注意：Parent Topic 不需要重复写入 Related Topics。

父主题通过子主题的层级继承来展示内容。

1.6 Questions：研究问题表
保留并重构

字段

	

类型

	

说明




Question ID

	

文本，主键

	

QUE_xxx




Question Title

	

文本

	

问题标题




Question Content

	

多行文本

	

完整问题




Reason

	

多行文本

	

为什么值得研究




Question Origin

	

单选

	

Source Explicit / AI Extension / Topic Inference / Manual




Question Type

	

单选

	

Factual / Conceptual / Comparative / Analytical / Practical / Hypothesis




Priority

	

单选

	

P0 / P1 / P2




Status

	

单选

	

Pending / Ready / Researching / Insufficient Evidence / Answered / Verified / Rejected / Archived




Sources

	

关联 Sources，多选

	

问题来源




Related Notes

	

关联 Notes，多选

	

相关知识




Topics

	

关联 Topics，多选

	

研究主题




Research Conclusion

	

多行文本

	

最终结论




Answered At

	

日期时间

	

回答时间




Record Version

	

数字

	

版本号

这里不需要把视频原文问题和 AI 延伸问题拆成两张表。

使用 Question Origin 区分即可。

1.7 Topics：主题主表
保留并重点重构

字段

	

类型

	

说明




Topic ID

	

文本，主键

	

TOP_xxx




Topic Name

	

文本

	

正式主题名称




Topic Type

	

单选

	

Domain / Topic




Parent Topic

	

关联 Topics，单选

	

父主题




Description

	

多行文本

	

主题定义




Scope

	

多行文本

	

研究范围和边界




Topic Status

	

单选

	

Active / Dormant / Archived / Merged




Created From

	

单选

	

Manual / Proposal / Migration




Canonical Topic

	

关联 Topics，单选

	

合并后的目标主题




Archived At

	

日期时间

	

封存时间




Archived Reason

	

多行文本

	

封存原因




Merged At

	

日期时间

	

合并时间




Record Version

	

数字

	

版本号

这里我刻意不把 Proposed 放在正式 Topic 状态里。

因为正式 Topic 和候选 Topic 是不同的业务对象。

候选对象应该存在 Topic Proposals 表。

这样就能保证：

Topics 表里出现的全部都是用户确认过的正式主题。

Topic Type 先只使用 Domain 和 Topic。

不需要额外增加 Subtopic，因为子主题的本质是拥有 Parent Topic 的普通 Topic。

例如：

纯文本
AI（Domain）
  └── AI Agent（Topic）
       ├── Agent 记忆机制（Topic）
       └── Agent 工具调用（Topic）

这样未来可以无限扩展层级。

1.8 Evidence：证据表
保留

字段

	

类型

	

说明




Evidence ID

	

文本，主键

	

EVD_xxx




Evidence Title

	

文本

	

证据标题




Evidence Content

	

多行文本

	

事实或原文摘录




Evidence Type

	

单选

	

Quote / Data / Experiment / Case / Official Document / Paper




Source

	

关联 Sources，单选

	

原始来源




Source Location

	

多行文本

	

页码、时间戳、段落




Related Notes

	

关联 Notes，多选

	

支持或修正的观点




Related Questions

	

关联 Questions，多选

	

回答的问题




Stance

	

单选

	

Supports / Refutes / Qualifies / Neutral




Verification Status

	

单选

	

Pending / Verified / Disputed / Rejected




Confidence

	

数字

	

0～1




Record Version

	

数字

	

版本号

特别注意：

Evidence 必须能够追溯 Source。

没有明确来源的 AI 推测不能直接成为 Verified Evidence。

1.9 Drafts：创作和发布表
保留并重构

字段

	

类型

	

说明




Draft ID

	

文本，主键

	

DRF_xxx




Draft Title

	

文本

	

标题




Content Type

	

单选

	

Article / Video / Short Video / Podcast / Other




Draft Status

	

单选

	

Idea / Brief / Research / Outline / Drafting / Review / Approved / Production / Ready / Published / Reviewed / Cancelled




Topic

	

关联 Topics，多选

	

创作主题




Related Notes

	

关联 Notes，多选

	

使用知识




Related Evidence

	

关联 Evidence，多选

	

使用证据




Related Sources

	

关联 Sources，多选

	

原始参考资料




Outline

	

多行文本

	

内容大纲




Content Location

	

URL/文本

	

正文或脚本文件地址




Script Location

	

URL/文本

	

视频脚本




Asset Location

	

URL/文本

	

视频素材




Cover Location

	

URL/文本

	

封面




Publish Platform

	

多选

	

发布平台




Published URL

	

URL/文本

	

发布地址




Published At

	

日期时间

	

发布时间




Record Version

	

数字

	

版本号

不建议在当前阶段额外建立文章表、视频表、发布表。

Draft 先统一管理内容项目。

如果以后确实需要管理一个 Draft 对应多个平台的独立发布记录，再增加 Publishing Records 表。

1.10 其他新增表

Topic Proposals

字段

	

类型

	

说明




Proposal ID

	

文本，主键

	

TPR_xxx




Proposed Name

	

文本

	

建议主题名称




Description

	

多行文本

	

建议定义




Proposed Parent

	

关联 Topics

	

建议父主题




Candidate Existing Topic

	

关联 Topics

	

AI 认为可能已有的主题




Related Notes

	

关联 Notes，多选

	

触发建议的知识




Related Questions

	

关联 Questions，多选

	

触发建议的问题




Related Sources

	

关联 Sources，多选

	

触发建议的来源




Reason

	

多行文本

	

建议理由




Proposal Type

	

单选

	

New / Existing / Subtopic / Merge




Status

	

单选

	

Pending / Accepted / Rejected / Deferred / Expired




Idempotency Key

	

文本

	

幂等键




Result Topic

	

关联 Topics

	

确认后的正式主题




Created At

	

日期时间

	

创建时间

Topic Aliases

字段

	

类型

	

说明




Alias ID

	

文本，主键

	

ALS_xxx




Alias Name

	

文本

	

别名




Canonical Topic

	

关联 Topics，单选

	

正式主题




Alias Type

	

单选

	

Abbreviation / Synonym / Former Name / Spelling Variant




Status

	

单选

	

Active / Deprecated




Confirmed By

	

单选

	

User / AI




Created At

	

日期时间

	

创建时间

别名不能被误认为 Topic 子节点。

Topic Operations

用于合并、拆分、封存、恢复等结构性操作的审计记录。

字段

	

类型

	

说明




Operation ID

	

文本，主键

	

TOP_OP_xxx




Operation Key

	

文本

	

幂等键




Operation Type

	

单选

	

Merge / Split / Archive / Restore / Reparent / Rename




Source Topics

	

关联 Topics，多选

	

被操作主题




Target Topic

	

关联 Topics

	

目标主题




Status

	

单选

	

Planned / Applying / Completed / Failed / Rolled Back




Before Snapshot

	

多行文本

	

操作前状态快照




After Snapshot

	

多行文本

	

操作后状态快照




Operator

	

文本

	

操作者




Error

	

多行文本

	

错误




Created At

	

日期时间

	

开始时间




Completed At

	

日期时间

	

完成时间

Actions

统一待办表。

字段

	

类型

	

说明




Action ID

	

文本，主键

	

ACT_xxx




Action Title

	

文本

	

下一步动作




Action Type

	

单选

	

Process Inbox / Confirm Topic / Research / Verify Evidence / Create Draft / Publish / Review




Related Source

	

关联 Sources

	

相关来源




Related Topic

	

关联 Topics

	

相关主题




Related Question

	

关联 Questions

	

相关问题




Related Draft

	

关联 Drafts

	

相关稿件




Priority

	

单选

	

P0 / P1 / P2




Status

	

单选

	

Pending / Doing / Done / Cancelled




Suggested By

	

单选

	

User / AI / System




Due Date

	

日期时间

	

可选截止时间




Idempotency Key

	

文本

	

防止重复生成




Action URL

	

URL/文本

	

对应工作入口




Completed At

	

日期时间

	

完成时间

注意：Related Object 不做一个动态多态关联字段，而是使用多个可选的真实关联字段。

同一 Action 原则上只设置一个主要关联对象；如果需要关联其他上下文，使用相应的附加关联字段。

1.11 现有表的处理映射

当前表

	

V2 处理




Inbox

	

保留并重构




Agent Jobs

	

保留




Agent Devices

	

保留




Sources

	

保留并重构




Notes

	

保留并重构




Questions

	

保留并重构




Thoughts

	

合并进 Inbox，迁移历史内容




Topics

	

保留并重构




Evidence

	

保留




Drafts

	

保留并重构




Knowledge Links

	

保留为派生关系索引




Reviews

	

保留




收集箱

	

删除独立存储，改为 Inbox 视图




关键词词云

	

保留展示，底层统计可重建




主题工作台

	

删除独立存储，改为 Topics 视图




主题深入

	

删除独立存储，改为原生关联视图




创作发布

	

删除独立存储，改为 Drafts 视图

这里的删除是最终架构中的废弃，不是立即删除现有数据表。

必须在完成数据迁移、视图替换、数据对账后，才能删除旧投影表。

2. Topic 治理机制与操作规则

这是 V2 最重要的业务逻辑。

我建议把 Topic 的所有结构性修改统一交给一个 TopicService 管理。

禁止在以下位置直接创建、合并或删除 Topic：

article_executor.py

video_executor.py

keyword.py

workbench_projection.py

Research Job 执行逻辑

这些模块只能产生 Topic Proposal 或调用 TopicService。

2.1 Topic Proposal：候选主题确认
产生入口

允许以下事件产生 Proposal：

用户手动将一条灵感转为主题。

AI 发现多条 Note 可能形成一个新主题。

AI 发现某个 Question 值得独立研究。

用户从关键词排行发起创建主题。

AI 发现某个 Topic 可能需要拆分。

AI 发现两个 Topic 可能重复。

禁止：

Note 创建后自动创建 Topic。

关键词达到某个频次后自动创建 Topic。

Research Job 没找到 Topic 时自动创建 Topic。

仅凭标题相似就自动创建正式 Topic。

具体处理流程
纯文本
触发 Topic Proposal
        |
        v
检查是否存在相同 Proposal
        |
        v
搜索现有 Topics 和 Aliases
        |
        +------------------------+
        |                        |
        v                        v
找到可能已有主题             没找到相似主题
        |                        |
        v                        v
Existing Topic 建议         New Topic 建议
        |                        |
        +------------+-----------+
                     |
                     v
                 用户确认
                     |
       +-------------+-------------+
       |             |             |
       v             v             v
  关联已有主题    创建新主题     创建子主题
       |             |             |
       +-------------+-------------+
                     |
                     v
                Proposal Accepted
                     |
                     v
                 创建 Action 完成
用户需要看到什么？

一条 Proposal 不应该只是一个主题名称。

至少需要展示：

AI 建议名称。

建议原因。

关联的 Note。

关联的 Question。

AI 认为最接近的现有 Topic。

推荐的父主题。

为什么建议新建，而不是关联旧主题。

用户只需要做一个决策：

这个内容应该归到哪里？

Proposal 幂等规则

Proposal Idempotency Key：

纯文本
SHA256(
  Proposal Type
  + Normalized Candidate Name
  + Sorted Related Object IDs
  + Proposal Version
)

同一个幂等键：

已存在 Pending Proposal：更新建议内容，不新建。

已存在 Accepted Proposal：返回原结果。

已存在 Rejected Proposal：默认不再重复生成。

已存在 Deferred Proposal：达到重新评估条件后允许更新原记录。

这里不建议将 AI 模型输出的完整文本直接参与幂等键，因为模型措辞可能变化。

2.2 Parent Topic：父子主题
规则

Topic 可以有零个或一个直接父主题。

一个父主题可以有多个子主题。

不允许自己成为自己的父主题。

不允许出现循环引用。

允许任意深度，但产品界面建议最多默认展开三层。

父主题和子主题都可以直接关联 Note。

子主题的 Note 不需要复制关联到父主题。

父主题的内容通过后端聚合获得。

修改父主题流程
纯文本
用户选择新 Parent Topic
       |
       v
检查目标是否为自身
       |
       v
检查是否形成循环
       |
       v
检查是否跨越非法状态
       |
       v
写入 Topic Operations
       |
       v
更新 Parent Topic
       |
       v
重建相关 Topic 聚合视图

其中：

Merged Topic 不允许继续修改父子关系。

Archived Topic 默认只允许恢复或查看。

如果需要修改 Archived Topic，必须先执行 Restore。

父子内容聚合规则

建议每个 Topic 有两类内容：

纯文本
Direct Content
Inherited Content

Direct Content：

直接关联该 Topic 的 Note、Question、Source。

Inherited Content：

所有后代 Topic 的内容。

计算方式：

Python
运行
def get_topic_notes(topic_id):
    direct = get_direct_notes(topic_id)
    descendants = get_all_descendant_topics(topic_id)


    inherited = []
    for child in descendants:
        inherited.extend(get_direct_notes(child.id))


    return unique_by_id(direct + inherited)

这里必须区分：

直接关联数量。

子主题继承数量。

去重后的总数量。

用户进入父主题时默认显示去重后的内容，同时可以切换为仅查看直接关联内容。

注意：聚合结果不写回 Notes，不产生新的 Note，不生成重复的 Knowledge Link。

2.3 Alias：主题别名
创建规则

例如：

纯文本
正式主题：AI Agent

Alias：
- Agent
- 智能体
- AI 智能体

允许：

用户手动添加。

AI 提出建议。

合并 Topic 时迁移旧名称为别名。

不允许：

AI 仅凭字符串相似度自动确认别名。

将父子主题名称自动设置为别名。

一个 Active Alias 同时指向多个 Active Topic。

冲突处理

如果：

纯文本
Alias：Agent Memory

已经关联：

纯文本
Topic A：Agent 记忆机制

现在又有人尝试关联：

纯文本
Topic B：Agent 内存管理

系统必须提示冲突，不允许静默覆盖。

处理方式：

保留原别名。

提示用户选择目标。

如果确实是不同概念，创建不同的更精确别名。

如果原归属错误，走显式修改流程并记录操作日志。

2.4 Merge：主题合并

合并是高风险操作。

我建议 V2 第一版只支持：

多个 Topic 合并到一个现有 Topic。

不支持直接将多个 Topic 合并为一个全新 Topic。需要新名称时，先创建正式目标 Topic，再执行合并。

合并前校验

必须检查：

源 Topic 和目标 Topic 是否存在。

是否已经 Merged。

是否形成父子循环。

源 Topic 和目标 Topic 是否属于同一个知识领域，或者是否存在明确合并理由。

是否有未完成的 Topic Operations。

是否存在 Alias 冲突。

是否存在重复的 Note、Question、Source 关联。

是否存在需要重新归属的子主题。

合并流程
纯文本
选择源 Topic A、B
        |
        v
选择目标 Topic C
        |
        v
生成合并预览
        |
        v
展示迁移内容及冲突
        |
        v
用户确认
        |
        v
创建 Topic Operation
        |
        v
迁移直接关联关系
        |
        v
迁移子主题
        |
        v
迁移别名
        |
        v
去重关系
        |
        v
源 Topic 标记 Merged
        |
        v
目标 Topic 更新版本
        |
        v
重建投影
        |
        v
Operation Completed
合并后的数据规则

例如：

纯文本
Topic A：AI 学习
Topic B：AI 时代的自我学习
Topic C：AI 时代的个人知识管理

最终保留 C。

A、B：

纯文本
Status = Merged
Canonical Topic = C

原有 Note 不需要修改 Note ID。

原有 Question 不需要重新创建。

只是更新 Topic 关系。

合并的特殊情况：父子主题

如果：

纯文本
Topic A
  └── Topic B

不能直接把 A 合并到 B。

必须先判断：

B 是否应该成为 A 的新名称？

B 是否应该成为 A 的子主题？

两者是否真的属于同一概念？

合并前生成结构预览，由用户明确确认。

2.5 Split：主题拆分

V2 第一版只支持一种安全的拆分：

保留原 Topic 作为父主题，创建多个新子主题，将选定内容重新归类。

例如：

纯文本
AI Agent

拆分为：

纯文本
AI Agent
  ├── Agent 记忆机制
  ├── Agent 工具调用
  └── Agent 规划能力
操作步骤

用户选择原 Topic。

输入子主题名称及定义。

系统列出该 Topic 直接关联的 Note、Question、Source。

用户逐条或批量分配。

未分配内容保留在原 Topic。

创建新子主题。

更新对应对象的 Topic 关联。

写入 Topic Operation。

重建父主题聚合视图。

特别注意：

父主题不应自动变成空壳。

未明确归属的内容仍然可以直接属于父主题。

V2 不支持删除原 Topic 后将其拆成完全独立的多个 Topic。

如果未来有这个需求，再增加高级拆分操作。

2.6 Archive：主题封存

封存不等于删除。

封存前校验

是否存在进行中的研究 Action。

是否存在 Researching 状态的 Question。

是否存在未完成的 Draft。

是否存在正在执行的 Agent Job。

如果存在，提示用户：

纯文本
当前主题仍有 3 个未完成事项：

- 1 个待研究问题
- 1 个待验证证据
- 1 篇创作稿件

是否仍然封存？

允许强制封存，但必须填写原因。

封存后规则

不再自动关联新 Note。

不再接受新的 AI Proposal 自动归类。

允许查看所有历史知识。

允许手动恢复。

已有 Draft 和 Evidence 关联不受影响。

子主题不自动封存。

封存父主题时，不应该默认封存所有子主题。

恢复
纯文本
Archived → Active

恢复时检查：

父主题是否仍然存在。

Canonical Topic 是否发生变化。

Alias 是否发生冲突。

2.7 幂等、并发、回滚统一规则

这里需要特别强调飞书多维表格的技术限制：

不能把多条飞书记录更新当成数据库事务。

因此不能采用：

纯文本
更新 10 条关联
更新 Topic 状态
更新 Alias
全部成功

然后假设它们一定是原子操作。

推荐实现：单一写入协调器

所有结构性 Topic 操作统一通过：

纯文本
TopicService
  ├── propose()
  ├── confirm()
  ├── reparent()
  ├── merge()
  ├── split()
  ├── archive()
  └── restore()

不要让多个模块分别修改 Topic。

如果腾讯云机器人和 Windows Agent 都需要执行这些操作，应统一调用一个服务端协调入口，而不是分别直接修改同一批记录。

并发控制建议：

使用单一写入协调器。

使用持久化 Operation Ledger。

每个 Topic 操作使用幂等键。

对涉及的 Topic ID 按固定顺序加锁。

检查 Record Version。

发生版本冲突时重新读取并中止本次操作。

不允许自动覆盖用户刚刚修改的数据。

如果项目已有可靠的事务数据库，优先使用它维护 Operation Ledger 和锁。

如果没有，才考虑在腾讯云服务的持久化磁盘上增加一个轻量 SQLite 操作账本。不要把 SQLite 放在 Windows 本地作为全系统锁，因为机器人也可能并发写入。

Operation 执行状态
纯文本
Planned
  ↓
Applying
  ├── Completed
  └── Failed
        ↓
    Compensating
        ↓
    Rolled Back

每一步执行前记录：

目标对象 ID。

原始字段值。

预期新字段值。

当前 Record Version。

已完成的子步骤。

回滚规则

合并、拆分、封存必须支持补偿式回滚。

例如合并 Topic A 到 B：

回滚时：

恢复 A 原始状态。

恢复 A 原来的父主题。

恢复 A 原始 Note、Question、Source 关联。

恢复 Alias 归属。

恢复 B 的原始关联。

重建投影。

将 Operation 标记为 Rolled Back。

注意：如果操作之后用户又修改了相关记录，不能直接覆盖。

应检查当前值是否仍等于本次操作写入的预期值。

如果不一致：

纯文本
Rollback Conflict

停止自动回滚，输出冲突清单，等待人工处理。

失败恢复

不要依赖一次性的大批量更新。

建议每次操作分成小步骤，每个步骤都有独立的执行记录。

例如：

纯文本
Merge Operation
  1. Snapshot Source Topic
  2. Snapshot Target Topic
  3. Move Direct Relations
  4. Move Child Topics
  5. Move Aliases
  6. Mark Source as Merged
  7. Rebuild Projection
  8. Complete

重复执行时：

已完成步骤跳过。

未完成步骤继续。

失败步骤先校验当前数据，再决定重试还是补偿。

不允许直接重新执行整个合并而重复创建关联。

3. 当前数据只读审计与迁移方案

这一阶段是正式开发前的强制门槛。

目前数据规模：

对象

	

数量




Topics

	

10




Notes

	

53




Questions

	

50




Sources

	

8




Evidence

	

2




Drafts

	

1




Knowledge Links

	

40

数据规模不大，完全有必要逐条审计。

不建议用 AI 自动归类后直接写入。

3.1 审计一：Topics

针对 10 条 Topic，输出完整清单。

必须检查：

检查项

	

判断标准




名称重复

	

名称相同或仅存在轻微格式差异




语义重复

	

定义高度相似，但名称不同




Note 标题生成

	

Created From 或历史日志显示由 Note 创建




缺乏主题边界

	

只有一个知识点，没有明确研究范围




应属于子主题

	

内容明显从属于更大的 Topic




缺少父主题

	

已存在明显上位主题但没有 Parent Topic




空主题

	

没有 Note、Question、Source




多个父主题

	

违反单父节点设计




已失效主题

	

长期没有研究价值




合并链异常

	

Merged Topic 指向另一个已合并主题

特别需要检查：

第三方流水口径

是否确实由 Note 标题生成。

如果是，应判断它是否值得作为综合主题的子主题，而不是直接删除。

3.2 审计二：Notes

对 53 条 Note，逐条输出：

纯文本
Note ID
Note Title
Source ID
Primary Topic Candidate
Related Topic Candidates
Current Topic Links
Parent Topic Candidate
Duplicate Group
Confidence
Migration Decision
Reason

重点查找：

同一个 Source 是否生成了完全重复的 Note。

不同 Source 是否生成了语义相同的 Note。

一条 Note 是否同时关联父主题和子主题。

Note 是否错误关联了由自身标题生成的 Topic。

是否存在没有 Source 的 Note。

是否存在没有任何 Topic 关联的 Note。

是否有 Note 内容其实是 Question。

是否有 Note 内容其实是未经验证的 Evidence。

是否存在 Note 标题相同但内容不同的情况。

这里不要把标题相似当成重复。

只有内容和语义均确认重复，才建议合并。

对于不同来源对同一知识点的独立描述，建议保留为不同 Note，或者经用户确认后归并到一个知识观点，并保留多个来源关系。

3.3 审计三：Questions

对 50 条 Question，检查：

检查项

	

说明




来源类型缺失

	

无法确定来自原文还是 AI 延伸




问题重复

	

多条 Question 实际询问同一个问题




主题缺失

	

没有任何 Topic 关联




来源缺失

	

无法追溯提出问题的 Source




Note 转 Question

	

实际是知识描述而不是待研究问题




已经回答

	

现有 Note 或 Evidence 已经能够回答




低价值问题

	

仅仅是 AI 为了凑数量产生的问题




研究状态异常

	

已完成但仍然显示 Pending




问题粒度异常

	

一个 Question 同时包含多个独立问题

特别注意：

视频原文问题和 AI 延伸问题不能因为文字相似就直接合并。

它们可以是同一个问题，但要保留不同的产生来源。

3.4 审计四：Knowledge Links

40 条 Knowledge Links 全部检查。

至少包含：

From Object Type。

From Object ID。

Relation Type。

To Object Type。

To Object ID。

检查：

指向不存在的对象。

相同关系重复存在。

Relation Type 不符合业务语义。

已合并 Topic 仍然存在活动关联。

Note 和 Topic 的关联方向不一致。

父子主题关系被错误记录为普通关联。

Evidence 没有 Source。

Draft 没有正确关联研究材料。

3.5 审计输出文件

要求 Codex 在以下目录生成审计文件：

纯文本
docs/migrations/v2/
├── audit-summary.md
├── topic-audit.csv
├── note-audit.csv
├── question-audit.csv
├── source-audit.csv
├── evidence-audit.csv
├── knowledge-link-audit.csv
├── duplicate-candidates.csv
├── topic-migration-map.csv
├── note-topic-migration-map.csv
├── question-topic-migration-map.csv
├── alias-migration-map.csv
├── migration-plan.json
└── rollback-plan.json

这些文件必须由真实数据库和飞书数据导出生成。

不能让模型凭项目摘要生成虚构审计结果。

Topic Migration Map

建议字段：

字段

	

说明




Old Topic ID

	

原始 ID




Old Topic Name

	

原始名称




New Topic ID

	

目标 ID




New Topic Name

	

目标名称




New Parent ID

	

目标父主题




Migration Action

	

Keep / Rename / Reparent / Merge / Archive




Confidence

	

AI 判断置信度




Human Approved

	

是否人工确认




Reason

	

迁移原因

Note Topic Migration Map

字段

	

说明




Note ID

	

原始 Note




Old Topic IDs

	

旧关联




New Primary Topic ID

	

新主要归属




New Related Topic IDs

	

新次要关联




Remove Parent Direct Link

	

是否移除冗余父主题关联




Decision

	

Keep / Reassign / Review




Reason

	

迁移原因

注意：

这里的 Remove Parent Direct Link 只针对确实属于继承关系的冗余直接关联。

如果 Note 本身确实同时属于两个独立主题，则必须保留多归属。

Question Topic Migration Map

逻辑与 Note 类似，但必须额外保留：

Question Origin。

Question Type。

Priority。

原始状态。

3.6 迁移执行顺序
只读导出所有数据
生成审计报告
生成迁移映射
人工确认 Topic 结构
备份飞书数据与代码
创建 V2 新字段和新表
迁移 Topic 主数据
迁移 Alias 和 Parent
迁移 Note 关联
迁移 Question 关联
迁移 Evidence 和 Draft
重建 Knowledge Links
重建工作台视图
数据对账与验收
切换 V2

执行时必须分为两个阶段：

阶段 A：只读审计。

不允许修改任何飞书记录。

阶段 B：人工确认后的正式迁移。

只有迁移映射文件通过检查，才允许运行写入脚本。

数据迁移注意事项

所有现有业务 ID 保持不变。

不要重新生成 Note、Question、Source ID。

新建 Topic 时使用新的 Topic ID。

合并 Topic 时保留源 Topic ID，标记 Merged。

关系迁移时先创建目标关系，再删除冗余关系。

所有操作写入迁移日志。

旧投影表保留至少一个稳定验收周期。

迁移期间暂停所有可能写入 Topic 关系的自动任务。

3.7 迁移验收标准
必须全部通过

验收项

	

标准




Topic 数量

	

有明确解释的增减，无无故丢失




Note 数量

	

53 条全部可追溯




Question 数量

	

50 条全部可追溯




Source 数量

	

8 条全部可追溯




Evidence 数量

	

2 条全部可追溯




Draft 数量

	

1 条全部可追溯




业务 ID

	

原有 ID 不变




关联关系

	

所有目标对象均存在




Topic 树

	

无循环、无孤儿合并关系




Alias

	

无活动别名冲突




重复 Note

	

同一 Topic 聚合视图内不重复




父子主题

	

父主题正确继承后代内容




Topic 合并

	

原始 Topic 仍可追溯




回滚

	

至少完成一次真实演练




旧投影

	

与新视图核对通过

尤其是数据数量：

不要强行要求迁移前后总数永远相同。

例如合并重复 Topic 后，正式 Topic 数量可能减少。

但必须保证每条旧记录都有：

原始记录 ID。

最终去向。

迁移操作记录。

无法自动迁移时的人工待处理状态。

4. P0 / P1 / P2 代码实施清单

我建议 Codex 严格按照以下顺序实施，不允许跳过依赖阶段。

P0：修复架构基础和数据正确性
最高优先级

目标：确保 V2 的数据模型正确，不继续产生错误数据。

编号

	

任务

	

依赖

	

风险




P0-01

	

审查现有 Schema 和代码写入入口

	

无

	

低




P0-02

	

完成只读数据审计

	

P0-01

	

低




P0-03

	

生成迁移映射并人工确认

	

P0-02

	

中




P0-04

	

创建 V2 字段和新增表

	

P0-03

	

中




P0-05

	

实现 TopicService

	

P0-04

	

高




P0-06

	

禁止自动创建正式 Topic

	

P0-05

	

高




P0-07

	

实现 Topic Proposal

	

P0-05

	

中




P0-08

	

实现 Parent Topic 和层级校验

	

P0-05

	

高




P0-09

	

实现 Note / Question 主题归属规则

	

P0-08

	

高




P0-10

	

实现 Topic 聚合去重

	

P0-09

	

中




P0-11

	

执行历史数据迁移

	

P0-02～P0-10

	

高




P0-12

	

修复工作台投影

	

P0-11

	

中

P0 代码文件建议
纯文本
backend/phase0_agent/
├── topic_service.py
├── topic_proposal.py
├── topic_hierarchy.py
├── topic_operations.py
├── topic_repository.py
├── topic_projection.py
├── knowledge_repository.py
└── migration/
    ├── audit_v2.py
    ├── export_v2.py
    ├── migrate_v2.py
    ├── validate_v2.py
    └── rollback_v2.py

以上是建议结构。

如果现有项目已经有对应模块，应优先扩展，不要为了符合目录示例而重复创建功能。

P0 必须实现的自动化测试

Topic 树测试

自己不能成为自己的父主题。

不能把父主题设置为自己的子孙。

可以创建多级主题。

已合并主题不能继续创建子主题。

封存主题不能被 AI 自动归类。

多主题关联测试

一条 Note 可以关联多个独立 Topic。

一条 Note 只能有一个 Primary Topic。

父子继承不产生新的 Note。

父主题聚合结果按 Note ID 去重。

不同子主题下的不同 Note 正常显示。

Proposal 测试

相同 Proposal 不重复创建。

已拒绝 Proposal 不会立即重新生成。

已确认 Proposal 不会再次创建 Topic。

AI 找到已有主题时优先推荐关联。

操作测试

Merge 成功。

Merge 中途失败后可以恢复。

Merge 回滚后关系正确。

Split 成功。

Archive 不删除历史数据。

并发操作发生版本冲突时不覆盖用户修改。

P0 回滚策略

数据库/飞书迁移前完整导出。

保留旧字段。

保留旧投影表。

每个 Topic Operation 保存 Before Snapshot。

迁移失败时停止自动写入，不继续扩大影响范围。

P0 完成后，不应再出现新的错误 Topic。

P1：统一工作台和行动队列
第二优先级

目标：用户不再需要在多个表之间寻找下一步操作。

编号

	

任务

	

依赖

	

风险




P1-01

	

新增 Actions 表

	

P0-04

	

低




P1-02

	

实现 Action 幂等生成

	

P1-01

	

中




P1-03

	

建立 Inbox 原生视图

	

P0-12

	

低




P1-04

	

建立 Topics 原生视图

	

P0-12

	

低




P1-05

	

建立主题深入视图

	

P0-12

	

中




P1-06

	

建立 Questions 研究视图

	

P0-04

	

低




P1-07

	

建立 Drafts 创作视图

	

P0-04

	

低




P1-08

	

建立我的工作台 Dashboard

	

P1-01～P1-07

	

低




P1-09

	

将旧投影表替换为视图

	

P1-03～P1-08

	

中




P1-10

	

完成旧投影表退役

	

P1-09

	

中

Actions 自动生成规则

建议先实现以下几种：

触发条件

	

生成 Action




Inbox 新建且需要处理

	

Process Inbox




Topic Proposal Pending

	

Confirm Topic




Question Pending 且值得研究

	

Research




Evidence Pending

	

Verify Evidence




Draft Idea

	

Confirm Brief




Draft Approved

	

Prepare Production




Draft Ready

	

Publish




Draft Published

	

Review

这里有一个重要限制：

不要为每条 Note 都生成 Action。

否则用户又会陷入待办泛滥。

Action 应当代表需要用户执行的动作，而不是所有系统状态的镜像。

Action 生命周期
纯文本
Pending
  ↓
Doing
  ├── Done
  └── Cancelled

如果对应对象状态发生变化，应同步关闭或更新关联 Action。

不要通过每天扫描所有业务表反复创建相同 Action。

P1 测试

相同业务事件不重复生成 Action。

完成 Action 后不再显示待办。

取消 Action 不删除原始业务对象。

主题封存时处理未完成 Action。

Draft 状态变化后 Action 正确更新。

用户手工修改 Action 不被自动任务覆盖。

P2：增强研究、创作与智能化
第三优先级

这些能力暂时不要影响 V2 主流程。

编号

	

任务

	

依赖

	

说明




P2-01

	

Topic Alias 管理 UI

	

P0-05

	

主题别名




P2-02

	

Topic Merge 操作界面

	

P0-05

	

用户确认合并




P2-03

	

Topic Split 操作界面

	

P0-05

	

用户拆分




P2-04

	

Topic Archive / Restore

	

P0-05

	

主题生命周期




P2-05

	

Question 研究自动化

	

P1-06

	

研究任务生成




P2-06

	

Evidence 证据验证

	

P2-05

	

支持和反驳




P2-07

	

Draft 完整生产状态机

	

P1-07

	

文章和视频




P2-08

	

发布复盘

	

P2-07

	

反馈闭环




P2-09

	

关键词语义聚类

	

P0 稳定后

	

关键词优化




P2-10

	

知识缺口发现

	

P2-05

	

AI 主动研究建议

P2 不能成为 P0、P1 的前置依赖。

例如，即使 AI 语义聚类还没有完成，用户也必须能够手动建立 Topic、关联 Note 和开展研究。

全阶段回滚要求

每个代码任务至少提供：

变更前的字段和接口快照。

变更后的 Schema 说明。

自动化测试结果。

迁移脚本。

失败后的回滚方法。

对旧版 Agent Job 的兼容性说明。

不要把回滚理解成简单的 Git revert。

如果代码已经写入了飞书数据，必须同时考虑数据补偿。

5. 最终飞书用户目录和原生视图

这一部分我会做一个比较大的减法。

不再按照 15 张底层表创建 15 个用户入口。

用户目录应该围绕每天的实际使用场景。

5.1 最终目录
纯文本
Personal AI OS
│
├── 00 我的工作台
│
├── 01 信息收集
│   ├── 收集箱
│   ├── 待确认主题
│   └── 最近收集
│
├── 02 知识与主题
│   ├── 主题总览
│   ├── 主题深入
│   ├── 知识笔记
│   └── 关键词探索
│
├── 03 研究中心
│   ├── 待研究问题
│   ├── 研究中
│   └── 证据库
│
├── 04 创作中心
│   ├── 创作选题
│   ├── 稿件管理
│   ├── 视频制作
│   └── 发布复盘
│
└── 99 系统管理（勿动）
    ├── Agent Jobs
    ├── Agent Devices
    ├── Topic Operations
    ├── Knowledge Links
    ├── Topic Aliases
    └── 数据统计

注意：

这里的目录是飞书云文档、多维表格入口的逻辑组织方案，不假设可以自定义 Base App，也不依赖自定义前端、插件或未确认的权限。

5.2 每个工作台对应什么原生视图？
00 我的工作台

数据来源：

Actions

Inbox

Topics

Questions

Drafts

建议原生组件：

多维表格仪表盘。

待办视图。

最近收集视图。

进行中主题视图。

待发布稿件视图。

视图配置：

区域

	

来源

	

筛选

	

排序




今日待办

	

Actions

	

Pending / Doing

	

Priority、Due Date




最近收集

	

Inbox

	

最近 7 天

	

接收时间倒序




进行中主题

	

Topics

	

Active

	

Updated At 倒序




待研究问题

	

Questions

	

Pending / Ready

	

Priority




创作进度

	

Drafts

	

非 Published / Cancelled

	

Updated At 倒序

不要在 Dashboard 上重复展示全部 15 张表的统计数据。

优先展示待办和需要用户决策的信息。

01 信息收集

视图一：收集箱

来源：Inbox。

Captured

Pending

Processing

Failed

默认隐藏：

Inbox ID

Job ID

Fingerprint

Record Version

用户可见：

输入类型

原始输入

来源平台

接收时间

处理状态

AI 整理结果

视图二：待确认主题

来源：Topic Proposals。

筛选：

纯文本
Status = Pending

展示：

Proposed Name

Proposal Type

Reason

Related Notes

Candidate Existing Topic

Proposed Parent

创建时间

视图三：最近收集

来源：Inbox。

筛选：

纯文本
Created At = 最近 7 天

排序：

纯文本
Created At DESC
02 知识与主题

视图一：主题总览

来源：Topics。

推荐视图：

表格视图：全部主题。

看板视图：按 Topic Status 分组。

画册视图：如果飞书当前版本支持且主题有封面，可以作为可选展示。

展示：

Topic Name

Parent Topic

Topic Type

Topic Status

Description

直接 Note 数量

子主题数量

最后更新时间

视图二：主题深入

来源：Topics + Notes + Questions + Sources。

这里我需要明确一个飞书能力边界：

普通多维表格视图并不等于真正的树形知识图谱。

不能假设飞书可以在一个普通视图里自动递归展示任意深度的父子主题及其后代记录。

所以 V2 推荐采用两层展示：

Topics 表中的 Parent Topic 关联字段，支持用户浏览父子关系。

主题关联记录视图，查看该 Topic 直接关联的 Notes、Questions、Sources。

对于父主题的完整后代聚合，暂时通过 Local Agent 生成只读聚合结果。

如果飞书当前版本支持满足要求的关联记录展示，可以优先使用原生关联视图；否则使用一张只读 Topic Content Index 投影表，但必须明确它是派生数据，不允许用户直接编辑，也不作为第二份知识数据。

视图三：知识笔记

来源：Notes。

建议视图：

全部笔记。

最近新增。

待确认。

按 Primary Topic 分组。

无主题归属。

展示：

Note Title

Note Content

Note Type

Primary Topic

Related Topics

Source

Review Status

视图四：关键词探索

来源：关键词统计。

建议保留：

关键词。

出现频次。

关联 Note 数。

关联 Source 数。

标准关键词。

是否存在关联 Topic。

关键词词云只负责发现兴趣方向，不直接负责创建 Topic。

用户通过关键词排行发起 Proposal。

03 研究中心

视图一：待研究问题

来源：Questions。

筛选：

纯文本
Status = Pending
OR
Status = Ready

分组：

纯文本
Priority

视图二：研究中

来源：Questions。

筛选：

纯文本
Status = Researching
OR
Status = Insufficient Evidence

展示：

问题

来源类型

问题性质

关联主题

已关联 Evidence 数

研究结论

视图三：证据库

来源：Evidence。

建议按 Verification Status 分组：

Pending

Verified

Disputed

Rejected

展示：

Evidence Title

Source

Source Location

Related Notes

Related Questions

Stance

Verification Status

04 创作中心

视图一：创作选题

来源：Drafts。

筛选：

纯文本
Draft Status = Idea
OR
Draft Status = Brief

视图二：稿件管理

来源：Drafts。

按 Draft Status 分组：

纯文本
Research
Outline
Drafting
Review
Approved

视图三：视频制作

来源：Drafts。

筛选：

纯文本
Content Type = Video
OR
Content Type = Short Video

展示：

标题

脚本地址

素材地址

封面地址

制作状态

发布平台

视图四：发布复盘

来源：Drafts + Reviews。

筛选：

纯文本
Draft Status = Published
OR
Draft Status = Reviewed

展示：

标题

发布平台

发布地址

发布时间

复盘记录

99 系统管理

全部技术表放这里。

普通用户日常不需要进入。

尤其不要在主目录暴露：

Job ID

Device ID

Fingerprint

Operation Key

内部关联 ID

执行日志

这些属于系统管理字段。

5.3 飞书原生能力的边界与替代方案

这里不应该让 Codex 误以为多维表格可以实现一个完整的自定义应用。

用户需求

	

推荐实现

	

不应假设




主题列表

	

原生表格视图

	

自定义树组件




Topic 父子关系

	

关联记录字段

	

自动递归树




Topic 内容聚合

	

原生关联视图或只读投影

	

任意动态跨表查询




主题状态看板

	

原生看板视图

	

自定义交互看板




我的待办

	

Actions 表视图

	

自动跨所有表执行复杂联查




统计图表

	

原生仪表盘

	

自定义动态图表




关键词词云

	

现有词云能力

	

点击词云自动执行后台操作




复杂 AI 操作

	

机器人指令 / Local Agent

	

任意视图内嵌 Agent




主题合并

	

机器人确认或操作脚本

	

原生关联字段自动完成事务




视频制作

	

Drafts + 文件地址

	

多维表格直接完成剪辑

我建议尽量用：

原生表格视图。

原生看板视图。

原生仪表盘。

关联记录字段。

筛选和分组。

机器人自然语言交互。

对于飞书原生视图无法完成的复杂动作，统一交给 TopicService 和 Local Agent。

不要为了绕过原生视图限制而维护大量重复数据表。

6. 给 Codex 的实施约束

这一部分建议作为开发任务的强制规则，而不是普通参考意见。

6.1 必须遵守的架构原则

不得直接删除现有数据表。

不得擅自修改现有业务 ID。

不得根据 Note 标题自动创建正式 Topic。

不得将父子继承关系写成重复的 Note 关联。

不得在多个模块分别实现 Topic 合并逻辑。

不得将 Agent Job 状态与业务对象状态混用。

不得将投影表作为权威业务数据源。

不得让关键词统计直接修改 Topic。

不得自动合并语义相似但不确定的 Topic。

所有结构性操作必须可追溯、可恢复。

所有自动生成记录必须有稳定幂等键。

所有涉及多条记录的操作必须考虑部分成功和并发冲突。

6.2 推荐代码架构
纯文本
backend/phase0_agent/
│
├── domain/
│   ├── source.py
│   ├── note.py
│   ├── question.py
│   ├── topic.py
│   ├── evidence.py
│   ├── draft.py
│   └── action.py
│
├── services/
│   ├── topic_service.py
│   ├── topic_proposal_service.py
│   ├── topic_operation_service.py
│   ├── knowledge_service.py
│   ├── action_service.py
│   └── projection_service.py
│
├── repositories/
│   ├── feishu_repository.py
│   ├── topic_repository.py
│   ├── note_repository.py
│   ├── question_repository.py
│   └── action_repository.py
│
├── orchestration/
│   ├── job_executor.py
│   ├── operation_ledger.py
│   └── idempotency.py
│
├── migration/
│   └── v2/
│       ├── audit.py
│       ├── export.py
│       ├── plan.py
│       ├── migrate.py
│       ├── validate.py
│       └── rollback.py
│
└── workbench/
    ├── inbox_views.py
    ├── topic_views.py
    ├── research_views.py
    └── draft_views.py

这是目标模块边界，不要求机械地新建所有文件。Codex 应先检查现有代码，尽量复用现有 repository、executor 和 API 封装。

6.3 实施顺序和交付物

我建议把整个 V2 拆成五个独立交付任务：

交付批次

	

内容

	

是否允许写入正式数据




V2-00

	

代码和飞书 Schema 审计

	

否




V2-01

	

数据模型设计及迁移映射

	

否




V2-02

	

TopicService 和数据迁移

	

经人工批准后允许




V2-03

	

Actions 和工作台重构

	

是




V2-04

	

研究创作流程完善

	

是

特别是 V2-00 和 V2-01，必须先完成。

不允许 Codex 一拿到规格就开始改写飞书数据。

7. 最终验收：什么才算 V2 真正完成？

我不希望最后的验收变成：

新增了多少张表。

新增了多少个字段。

新增了多少个 AI 功能。

写了多少行代码。

真正应该检查的是用户能否顺畅使用系统。

我建议以下场景作为 V2 验收用例。

V2 核心验收场景

收到一篇新的公众号文章

用户发送 URL，Agent 处理后生成一个 Source、若干 Note 和 Question。

不会自动生成一堆正式 Topic。

AI 发现已有主题可以关联

AI 推荐现有 Topic，用户确认后建立关联，不产生重复主题。

用户想创建子主题

能够从现有 Topic 创建子主题，父子关系正确，原有 Note 不复制。

用户进入综合主题

可以查看所有后代主题的知识，但同一 Note 只展示一次，并且可以区分直接关联和继承关联。

用户发现两个主题重复

能够查看合并预览，执行合并，保留旧 Topic ID、别名和历史操作记录，必要时可以回滚。

用户想把一个大主题拆分

创建多个子主题，将选定 Note、Question 重新归类，原主题保留。

用户完成一个研究主题

可以封存主题，保留历史内容，不影响关联的 Draft 和 Evidence。

用户打开飞书

可以直接看到待处理收集、待确认主题、待研究问题、进行中主题和待发布稿件。

用户开始创作

从 Topic 或 Question 发起 Draft，关联已有 Note、Evidence 和 Source，不重新复制知识数据。

最终的阶段性完成标准

指标

	

V2 要求




正式 Topic 自动创建

	

AI 自动创建次数为 0




Note 数据重复

	

不因主题关联产生重复记录




父子主题循环

	

0




合并关系丢失

	

0




Note 来源可追溯

	

100% 或明确列入人工修复




Topic 操作日志

	

100%




重复 Action

	

同一幂等键不重复




工作台重复投影

	

不再作为权威数据维护




旧 Agent 流程

	

不因 V2 重构而中断




回滚演练

	

至少通过一次

8. 我建议你现在直接交给 Codex 的第一条任务

最后，我建议你不要把整个 V2 一次性扔给 Codex，让它自行决定先改什么。

先让它执行下面这个任务。

写作
Task V2-00：Personal AI OS V2 只读架构审计
一、任务目标

对现有 Personal AI OS 项目进行一次完整的只读审计，为 V2 数据模型重构和历史数据迁移提供真实依据。

本任务只允许读取代码、配置、飞书 Schema 和业务数据，不允许修改任何正式业务数据，不允许执行迁移。

二、审计范围
1. 项目代码

重点检查：

backend/phase0_agent/

backend 其他业务模块

tools/

scripts/

docs/current/

docs/work/

重点关注：

飞书 Base API 封装

所有表的字段映射

所有数据写入入口

Topic 自动创建逻辑

Note / Question 创建逻辑

Knowledge Links 写入逻辑

workbench_projection.py

Agent Jobs 执行流程

幂等机制

失败重试机制

2. 飞书数据

读取当前 17 张表的实际 Schema 和数据。

重点核实：

Topics：10 条

Notes：53 条

Questions：50 条

Sources：8 条

Evidence：2 条

Drafts：1 条

Knowledge Links：40 条

同时检查 Inbox、Thoughts、Agent Jobs、Agent Devices、Reviews 和现有投影表。

实际数量与项目汇总不一致时，以实时数据为准，并报告差异。

三、必须完成的审计
A. 数据模型

输出每张表：

表名

Table ID

字段名

字段类型

是否主键

是否关联字段

关联目标

是否为权威数据

是否为投影数据

绘制当前实体关系图。

B. Topic 专项审计

对全部 Topic 逐条分析：

创建来源

当前名称

当前关联 Note

当前关联 Question

当前关联 Source

潜在父主题

潜在子主题

疑似重复主题

是否由 Note 标题直接生成

是否建议合并、拆分、封存或保留

只生成建议，不修改数据。

C. Note 专项审计

对全部 Note 检查：

是否有 Source

是否有 Topic

当前 Topic 关联

是否同时关联父子 Topic

是否存在重复知识

是否与 Question 混淆

是否具有原文定位信息

D. Question 专项审计

对全部 Question 检查：

来源类型

问题性质

当前状态

主题归属

来源追溯

重复问题

已有结论

是否值得继续研究

E. 写入入口审计

找出所有可以：

创建 Topic

修改 Topic

创建 Note

创建 Question

创建 Evidence

修改 Knowledge Links

的代码位置。

重点找出所有绕过统一服务直接修改数据的代码。

四、审计输出

生成：

docs/migrations/v2/audit-summary.md

docs/migrations/v2/current-schema.md

docs/migrations/v2/current-relationships.md

docs/migrations/v2/topic-audit.csv

docs/migrations/v2/note-audit.csv

docs/migrations/v2/question-audit.csv

docs/migrations/v2/knowledge-link-audit.csv

docs/migrations/v2/write-entry-points.md

docs/migrations/v2/risks-and-conflicts.md

五、禁止事项

不修改任何飞书业务记录。

不创建正式 Topic。

不修改 Note 和 Question 关联。

不删除旧投影表。

不重写现有 Agent 执行流程。

不擅自创建 V2 新表。

不根据 AI 推测直接生成迁移数据。

不为了完成任务而修改现有业务代码。

如果某些数据无法读取，必须明确列出缺失项，不得使用推测值补齐。

六、最终报告

完成后必须回答：

当前真实数据模型是什么？

当前有哪些重复或错误关联？

为什么出现 Note 在父子主题中重复展示？

哪些 Topic 应该保留、合并、拆分或封存？

哪些现有字段可以复用？

哪些表可以改为原生视图？

哪些代码需要修改才能实现 V2？

实际迁移可能遇到什么风险？

是否具备开始 V2-01 的条件？

本任务验收标准：所有结论都有真实代码或真实数据依据，且没有任何正式业务数据被修改。

我的最终建议是：先完成 V2-00，不要同时启动其他开发任务。

因为你现在最重要的事情不是再设计一套看起来完美的数据模型，而是让 Codex 把现有 17 张表、126 条结构化知识和实际代码之间的关系彻底查清楚。

拿到审计结果后，再把上面这份 V2 规格与真实 Schema 对齐，生成最终迁移映射。

这样才能保证这次重构是一次可控的架构升级，而不是又一次推倒重建。