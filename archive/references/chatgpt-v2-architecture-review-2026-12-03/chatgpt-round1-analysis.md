# ChatGPT 第一轮：现状与架构诊断

我认真看完了这份项目全盘汇总。先说我的总体判断：

你的 Personal AI OS 已经度过了最初的技术验证阶段，现在真正需要解决的不是 AI 能力不足，而是知识组织模型和用户工作流开始失控。

目前你已经具备：

多渠道信息采集（机器人、视频、公众号、文字）。

Local Agent 异步任务处理。

AI 结构化提取（Note、Question、关键词）。

Topic 主题管理。

飞书多维表格数据存储和展示。

本地 Agent 自动化调度。

初步的研究、创作能力。

这些基础设施已经足以支撑一个可用的个人知识系统。

但是，现在出现了一个非常典型的问题：系统越来越聪明，用户反而越来越不知道应该在哪里操作、应该看什么、下一步应该做什么。

我认为这也是你接下来应该重点解决的事情。

我会从产品架构、数据模型、飞书工作台、知识生命周期四个层面分析。最后给出一份可以直接交给 Codex 执行的重构路线。

一、首先重新定义 Personal AI OS

我建议你先把整个系统的设计理念从：

收集箱 → AI 提取 → 主题深入 → 创作发布

升级成：

信息采集 → 知识沉淀 → 问题驱动研究 → 知识组织 → 内容创作 → 发布复盘

两者看起来差不多，但背后的设计思想完全不同。

前一种是以数据流转为核心，后一种是以用户认知活动为核心。

这是一个很重要的区别。

1.1 六种核心对象分别代表什么？

你现在有 Source、Note、Question、Topic、Evidence、Draft 六种核心对象。

我认为这六种对象应该保留，但必须重新明确它们的职责。

Personal AI OS 核心知识模型

Source · 信息来源

原始视频、文章、网页、书籍、外部资料、用户原始灵感。

回答：这些信息从哪里来？

Note · 知识笔记

从信息中提取的知识点、观点、方法和事实。

我知道了什么？

Question · 待研究问题

从信息中产生的疑问、假设、待验证事项。

我还想知道什么？

Topic · 知识主题

将多个 Source、Note、Question 组织起来的长期研究领域。

这些知识之间有什么联系？

Evidence · 证据

支持、反驳或限定某个观点的可追溯材料。

凭什么这么认为？

Draft · 创作稿件

将知识和研究结果组织成可发布的内容。

我想表达什么？

这里面有一个特别重要的认知：

Topic 不是 Note 的上级目录，Topic 是组织知识的研究上下文。

例如，你看了一期讲 AI Agent 的视频。

AI 从中提取出：

Note A：Agent 可以通过工具调用完成外部操作。

Note B：Agent 的短期记忆可以通过上下文压缩实现。

Note C：Skill 可以将特定工作流程封装为可复用能力。

Question A：Agent 如何实现跨会话记忆？

Question B：Skill 和 MCP 的职责边界是什么？

这些内容可能都属于一个综合主题：

AI Agent 技术体系

但是它们也可能分别属于：

Agent 架构

Agent 记忆机制

Skill 与 MCP

这就引出了你当前最核心的数据模型问题。

二、重新设计 Source / Note / Question / Topic / Evidence / Draft 的关系

我认为这是整个重构最重要的一部分。

2.1 当前数据流为什么会混乱？

根据你提供的实例，我认为当前系统存在三个设计问题。

问题一：Topic 被错误地当成了 Note 的分类标签。

例如：

纯文本
Note：第三方流水口径

AI 提取 Note
  ↓
自动创建 Topic：第三方流水口径
  ↓
又将 Note 关联到综合 Topic：二次元游戏厂商竞争与长线运营

这里实际上发生了一件错误的事情：

AI 把一个知识点的标题，直接当成了一个长期研究主题。

但知识点和主题不是同一个概念。

一个知识点可以是一个主题的组成部分，却不一定值得独立成为一个 Topic。

问题二：Topic 同时承担了两个职责。

目前 Topic 既承担：

知识分类：这个 Note 属于哪个领域？

研究项目：我要围绕什么问题持续研究？

这两个概念需要区分。

比如：

AI Agent 是一个知识领域。

如何设计可靠的 Agent 记忆机制 是一个研究主题。

前者可能长期存在，后者可能在研究完成后封存。

如果全部塞进 Topic，就会产生大量生命周期不同、粒度不同的主题。

问题三：不同对象之间缺少明确的关系语义。

目前 Knowledge Links 40 条，但如果关系只是简单的：

纯文本
A 关联 B

那么未来很难判断：

这条 Note 是属于 Topic，还是仅仅提到了 Topic？

这条 Evidence 是支持 Question，还是支持 Note 中的观点？

这个 Draft 引用了哪些知识？

一个 Question 是从 Source 中发现的，还是 AI 自己推演出来的？

我建议重新设计关系模型。

2.2 推荐的数据关系

我建议采用下面这套结构：

核心实体关系图

Source

原始信息来源

Note

结构化知识

Question

研究问题
Source 与 Note、Question 建立来源关系

Topic

通过关联表组织多个 Note、Question、Source

Evidence

证据和出处

Draft

研究成果与创作
Evidence 关联被验证的观点或问题；Draft 引用 Note、Evidence、Source 和 Topic

这里要强调：图中是业务关系示意，不代表所有对象必须通过父子关系连接。

我建议具体采用以下关系。

关系

	

基数

	

说明




Source → Note

	

1:N

	

一个来源产生多个知识笔记




Source → Question

	

1:N

	

一个来源产生多个问题




Note ↔ Topic

	

N:M

	

一个知识点可以服务多个主题




Question ↔ Topic

	

N:M

	

一个问题可以被多个主题研究




Source ↔ Topic

	

N:M

	

一个来源可以服务多个研究主题




Evidence → Source

	

N:1

	

每条证据必须能够追溯来源




Evidence ↔ Question

	

N:M

	

证据可以支持或反驳问题的假设




Evidence ↔ Note

	

N:M

	

证据可以支持或修正知识观点




Draft ↔ Topic

	

N:M

	

一篇创作可以综合多个主题




Draft ↔ Note

	

N:M

	

一篇创作可以引用多个知识点




Draft ↔ Evidence

	

N:M

	

一篇创作可以引用多个证据

我特别建议：Evidence 不要直接等同于 Note

这是一个容易被忽略的设计问题。

假设你看了一篇文章，AI 提取出：

Note：

Agent 的记忆系统可以通过短期记忆和长期记忆的分层实现。

这是一条知识归纳。

但它并不意味着这条知识已经得到充分验证。

如果后续你找到：

一篇论文解释记忆分层架构。

一份官方文档描述某种 Agent 的记忆实现。

一个实际项目的代码实现。

这些才是能够支撑这个观点的 Evidence。

我建议 Evidence 最少包含：

字段

	

说明




Evidence ID

	

唯一 ID




证据内容

	

原文摘录或事实描述




Evidence Type

	

原文引用 / 数据 / 实验 / 案例 / 官方文档




Source

	

来源




Source Location

	

页码、URL 锚点、视频时间戳等




关联观点

	

被支持或反驳的 Note




关联问题

	

被回答的 Question




立场

	

支持 / 反驳 / 补充 / 中立




可信度

	

AI 初判或人工评价




验证状态

	

待验证 / 已验证 / 存疑

这样未来你做研究时，AI 才能真正区分：

我在某个视频里听到了这个观点。

我找到了一份资料支持这个观点。

我找到了相反的证据。

我目前仍然无法确定这个观点是否正确。

这会让 Personal AI OS 从普通的 AI 摘要工具，真正变成一个研究系统。

2.3 我建议增加一个 Source Fragment 概念吗？

这里我有一个建议，但不建议你现在就实施。

假设你看了一个 2 小时的视频。

它产生了 20 条 Note。

未来你想知道某条 Note 在视频的什么地方出现。

如果 Source 只有一个整体 URL，那么只能知道来源视频，不能精确定位。

可以增加一个可选的 Source Fragment：

纯文本
Source
  ├── Fragment 1：00:05:21 - 00:08:10
  ├── Fragment 2：00:12:30 - 00:15:40
  └── Fragment 3：00:35:20 - 00:38:00

Note 通过 Fragment 追溯原始出处。

但我不建议目前增加一张独立飞书表。

可以先在 Note 中增加：

原文摘录

来源定位

视频起止时间

原文段落序号

等到证据追溯成为高频需求，再升级为独立实体。

三、彻底解决 Topic 综合主题和子主题重复展示的问题

这部分我认为是你现在最需要修复的具体 Bug。

但我不建议只在 workbench_projection.py 中做去重。

因为那样只是解决了展示问题，没有解决知识组织问题。

3.1 首先区分三种 Topic

我建议 Topic 增加一个字段：

Topic Type

包含三种类型。

类型

	

示例

	

作用




领域 Domain

	

人工智能、投资、历史

	

长期知识领域




主题 Topic

	

AI Agent 技术体系

	

综合性研究主题




子主题 Subtopic

	

Agent 记忆机制

	

更具体的研究方向

注意：这三种类型不一定都要做成严格的三层结构。

未来也可能出现：

纯文本
人工智能
  └── Agent
       └── Agent 记忆机制
            └── 跨会话记忆

甚至：

纯文本
投资
  └── A股市场
       └── 缠论
            └── 笔中枢算法

所以不要把 Topic 层级写死成三层。

3.2 父子 Topic 应该如何关联？

Topics 表增加：

字段

	

类型

	

说明




Topic ID

	

文本

	

唯一标识




Topic Name

	

文本

	

正式名称




Parent Topic

	

关联 Topics

	

父主题




Topic Type

	

单选

	

Domain / Topic / Subtopic




Topic Status

	

单选

	

Proposed / Active / Dormant / Archived / Merged




Topic Description

	

多行文本

	

主题定义




Topic Scope

	

多行文本

	

研究范围和边界




Canonical Topic

	

关联 Topics

	

合并后的正式主题




Aliases

	

关联别名表

	

其他名称




Created From

	

单选

	

手工 / Note / Question / Keyword / AI 建议

这里有一个重要的设计：

Parent Topic 只代表层级关系，不代表 Note 的归属关系。

比如：

纯文本
二次元游戏厂商竞争与长线运营
  ├── 第三方流水口径
  ├── 游戏长线运营策略
  └── 二次元游戏商业化

其中：

第三方流水口径

可以是一个独立的子主题。

但它不需要重新创建一条 Note。

原来的 Note 只保留一条：

纯文本
Note ID：N001
标题：第三方流水口径

它可以关联到子主题：

纯文本
N001 → 第三方流水口径

而父主题通过继承子主题的内容，自动展示这条 Note。

3.3 如何解决同一条 Note 在父子主题重复出现？

这是整个架构里非常关键的地方。

我建议采用：

直接关联 + 层级继承 + 展示去重。

例如：

Topic 树

二次元游戏厂商竞争与长线运营

综合主题

第三方流水口径

子主题

Note N001：第三方流水口径

Note N002：流水统计方法

父主题工作台展示

继承子主题内容

自动聚合

Note N001：第三方流水口径

子主题内容
只展示一次，不重复生成数据

具体实现：

假设一个 Note 直接关联了两个 Topic：

纯文本
N001 → Topic A
N001 → Topic B

父主题 A 又有子主题 B。

那么：

Topic B：直接展示 N001。

Topic A：展示 N001，但标记为继承内容。

Topic A 的总 Note 数量：按 Note ID 去重。

全局 Note 库：永远只有 N001 一条记录。

这需要在投影生成阶段引入两个概念：

纯文本
direct_notes
descendant_notes

然后：

Python
运行
display_notes = unique_by_note_id(
    direct_notes + descendant_notes
)

但有一个更重要的产品决定：

综合主题不应该重复展示子主题的所有内容作为一份新的内容，而应该展示一个去重后的知识汇总。

子主题负责深入研究，父主题负责全局概览。

这样用户进入父主题时看到的是：

子主题列表。

各子主题的研究进度。

全部关联知识的去重汇总。

尚未归类的知识。

综合研究问题。

综合研究成果。

而不是把所有内容简单堆在一起。

3.4 一条 Note 可以属于多个主题吗？

我的答案是：可以，而且应该允许。

例如：

Agent 短期记忆机制

可以同时关联：

AI Agent 技术体系

AI 个人知识管理

Agent 上下文工程

但这里建议增加一个关系字段：

关联类型

关联类型

	

含义




Primary

	

主要归属




Secondary

	

次要关联




Context

	

背景关联




Reference

	

仅供引用

每条 Note 最多一个 Primary 关联，但允许多个 Secondary 和 Context。

这样能够区分：

这条知识主要属于哪里？

还有哪些主题可以使用它？

不要因为一条 Note 出现在两个主题里，就认为它是重复数据。

数据允许多归属，界面负责解释多归属。

四、Topic 的别名、合并、拆分和封存机制

我认为你目前的 Topic 系统最缺少的是生命周期管理。

Topic 不能只是一个创建之后永远存在的文件夹。

它应该像一个可以不断调整的知识节点。

4.1 Topic 别名机制

建议单独增加一张表：

Topic Aliases

字段

	

示例




Alias

	

AI Agent




Canonical Topic

	

智能体技术体系




Alias Type

	

缩写 / 同义词 / 曾用名




Source

	

AI 识别 / 用户添加




Confirmed

	

是 / 否

例如：

纯文本
正式主题：AI Agent

别名：
- Agent
- 智能体
- AI 智能体
- 人工智能代理

这里注意：

别名不是子主题。

例如：

纯文本
AI Agent
Agent
智能体

如果是同一个概念，就应该归一到一个 Topic，而不是创建三个 Topic。

但是：

纯文本
Agent 记忆机制
Agent 工具调用
Agent 规划能力

它们是不同的子主题，不应该被合并成别名。

4.2 Topic 合并

假设你现在有：

纯文本
Topic A：AI 学习
Topic B：AI 时代的学习
Topic C：AI 时代的自我学习

AI 认为这三个主题可能重复。

不要直接自动删除。

建议提供一个合并流程：

发现疑似重复

AI 根据名称、描述、已有 Note、Question、Source 计算相似程度。

生成合并建议

展示三个 Topic 的名称、描述、关联知识数量、子主题和研究进度。

用户选择正式主题

例如保留 AI 学习。

迁移关联关系

将其他 Topic 的 Note、Question、Source、子主题等关联迁移到保留的 Topic，并去重。

原 Topic 标记为 Merged

保留历史记录，并记录合并目标，不直接删除。

特别注意：合并 Topic 时，不能简单把两个 Topic 的直接关联全部拼起来。

如果原 Topic 有不同的子主题层级，应该先检查是否需要调整树结构。

4.3 Topic 拆分

反过来，也可能出现一个主题越来越大。

例如：

纯文本
AI Agent

最初只有几个 Note。

后来变成：

Agent 架构

Agent 记忆

Agent 工具调用

Agent 规划

Agent 评估

这时候可以拆分。

我建议提供：

拆分 Topic

拆分时允许：

保留原 Topic 作为父主题。

新建多个子主题。

根据 Note、Question、Source 分配到新子主题。

原 Topic 继续承担综合主题职责。

不建议拆分时直接把原 Topic 删除。

4.4 Topic 封存

建议状态：

状态

	

含义

	

用户操作




Proposed

	

AI 建议，尚未确认

	

确认 / 拒绝




Active

	

正在关注或研究

	

正常使用




Dormant

	

暂时没有进展

	

重新激活




Archived

	

已完成或长期不关注

	

查看历史 / 恢复




Merged

	

已合并到其他主题

	

查看合并目标

这里特别要注意：

Dormant 和 Archived 不一样。

例如：

你正在研究 AI Agent，但最近一个月没时间研究：Dormant。

你已经完成一项研究，形成了一篇文章：Archived。

Merged 也不应该等同于 Archived，因为它有明确的替代节点。

4.5 一个非常重要的限制：不要自动创建 Topic

我建议你立即修改当前的 AI Topic 生成规则。

当前有几个危险入口：

Note 标题直接变 Topic。

关键词排行直接转 Topic。

Research Job 自动创建 Topic。

我建议全部改成：

纯文本
AI 发现潜在主题
    ↓
Topic Proposal
    ↓
用户确认
    ├── 关联已有 Topic
    ├── 创建新 Topic
    ├── 创建已有 Topic 的子主题
    └── 暂不处理

AI 可以无限提出建议，但正式 Topic 必须由用户确认。

这是避免 Topic 数量失控最有效的办法。

五、飞书原生视图限制下，如何做真正好用的工作台？

这是我认为最容易被技术人员忽略、但对你最重要的产品问题。

你目前已经建立：

收集箱

主题工作台

主题深入

创作发布

关键词词云

我觉得方向没有问题。

但是现在的设计存在一个问题：

你在按照数据表组织工作台，而不是按照用户每天的工作场景组织工作台。

你每天打开 Personal AI OS，真正想做的事情是什么？

我认为主要是：

看看最近收集了什么。

看看 AI 已经处理了什么。

看看有哪些值得研究的问题。

继续推进某个主题。

把研究成果变成文章或视频。

查看自己还有什么事情没有完成。

这六件事才应该成为工作台的一级入口。

5.1 我建议重新规划飞书目录

我推荐调整为以下结构：

Personal AI OS

推荐结构

00 我的工作台

今日待办 / 最近动态 / 快捷入口

01 信息收集

收集箱

待确认的主题建议

最近收集记录

02 知识与主题

主题总览

主题深入

知识笔记

研究问题

关键词探索

03 研究中心

待研究问题

证据库

研究任务

04 创作中心

创作选题

稿件管理

视频制作

发布记录

99 系统管理

技术数据 / Agent 任务 / 设备 / 日志 / 配置

这里的重点是：

一级目录不直接暴露技术表。

用户按照自己的认知活动进入系统。

技术数据全部隐藏在系统管理区域。

研究和创作不再混在主题深入里面。

5.2 真正的工作台应该长什么样？

我建议把 00 我的工作台 设计成一个 Dashboard。

它不应该只是几个统计图表。

它应该是一个能够告诉你：

现在有什么事情值得我做？

例如：

早上好，今天想研究点什么？

PERSONAL AI OS · MY WORKSPACE

9

待处理收集

5

待研究问题

3

进行中主题

2

待发布稿件

下一步建议

优先处理

收集箱

一篇公众号文章已经完成解析

AI 提取了 8 条知识笔记和 4 个研究问题，还有 2 个主题关联待确认。

继续研究

AI Agent

Agent 跨会话记忆机制

已有 3 条知识笔记，缺少实际工程案例。

可以创作

创作中心

AI 时代的个人知识管理

已有 6 条 Note、2 条 Evidence，可以尝试生成文章初稿。

快捷入口

记录灵感

开始研究

新建创作

示意数据，仅用于展示工作台信息架构。

注意，我这里并不是建议你在飞书里真的去实现一个自定义 Web Dashboard。

你目前使用飞书多维表格，应该充分利用它的原生能力。

5.3 飞书多维表格应该如何落地？

我的建议是：

一个工作台页面 = 多个视图 + 少量 Dashboard + 明确的操作入口。

不要为了让界面好看而创建大量重复投影表。

例如：

工作台区域

	

数据来源

	

建议视图




今日待办

	

Actions

	

按优先级排序




最近收集

	

Inbox

	

最近创建时间倒序




待确认主题

	

Topic Proposals

	

待确认筛选




进行中主题

	

Topics

	

Active 筛选




待研究问题

	

Questions

	

Pending 筛选




待发布稿件

	

Drafts

	

Publishing 阶段




最近知识

	

Notes

	

最近创建时间倒序

如果 Dashboard 不支持你想要的交互，就不要强行实现。

用原生视图解决数据筛选，用机器人消息解决交互，用本地 Agent 执行复杂任务。

这是个人用户最实际的方案。

5.4 我特别建议增加一个统一的 Actions 表

这是我认为比继续完善关键词词云更有价值的功能。

你目前有一个问题：

任务散落在不同地方。

Inbox 有待处理内容。

Topics 有待研究主题。

Questions 有待解决问题。

Drafts 有待完善稿件。

Agent Jobs 有待执行任务。

用户需要不断切换页面，才能知道下一步该做什么。

我建议新增：

Actions

这张表是整个系统的统一行动队列。

字段

	

说明




Action ID

	

唯一标识




Action Title

	

下一步要做什么




Action Type

	

处理收集 / 确认主题 / 研究 / 创作 / 发布 / 复盘




Related Object

	

关联 Source / Topic / Question / Draft




Priority

	

P0 / P1 / P2




Status

	

Pending / Doing / Done / Cancelled




Due Date

	

可选




Suggested By

	

AI / 用户 / 系统




Action URL

	

对应飞书文档或记录

例如：

纯文本
待办事项

[高优先级]
确认：AI Agent 是否值得建立独立主题
研究：Agent 跨会话记忆机制
补充：第三方流水口径的可靠数据来源

[中优先级]
整理：最近收集的 3 篇公众号文章
创作：AI 时代的个人知识管理

[低优先级]
复盘：上个月的学习记录

这里要注意：

Actions 不是把其他表的数据复制一份。

它是一张任务表，记录的是用户需要执行的动作。

一条 Note 可以对应多个 Action，但同一个待办事项只能有一个权威的 Action ID。

对于简单的状态性动作，可以直接由相关对象状态生成；需要人工处理、跨多个步骤的动作，再创建独立 Action。

未来你每天只需要打开一个工作台，就能知道系统希望你做什么。

六、从灵感到研究、创作、视频发布的完整状态机

这是第二个非常值得认真设计的地方。

我建议不要设计一条贯穿所有对象的超级状态机。

因为 Source、Topic、Question、Draft 的生命周期不同。

例如：

Source 解析完成，不代表研究完成。

Topic 创建完成，不代表所有 Question 已经解决。

Question 已经回答，不代表 Draft 已经完成。

Draft 已经发布，不代表整个 Topic 已经封存。

所以应该采用：

对象独立状态机 + Action 统一调度。

6.1 信息采集 Source 状态机
用户提交灵感 / 视频 / 文章
Inbox：待处理
Agent Job：待执行
Processing：处理中
Parsed：解析完成
Failed：处理失败
用户确认 / AI 关联建议
KnowledgeReady：知识已沉淀
Ignored：忽略

Source 状态建议：

Captured：已收集

Pending：待处理

Processing：处理中

Parsed：解析完成

Failed：失败

Ready：知识已沉淀

Archived：归档

注意：Source 的 Ready 不要求用户已经创建 Topic。

你看完一个视频，觉得它很有价值，但暂时没有研究计划。

完全可以先保存 Source 和 Note，而不创建 Topic。

6.2 Note 状态机

Note 不需要复杂。

建议：

纯文本
AI Extracted
    ↓
Pending Review
    ├── Confirmed
    ├── Modified
    └── Rejected
          ↓
      Active
          ↓
      Archived

实际可以简化为：

Pending Review

Confirmed

Rejected

Archived

不要让每条 Note 都需要人工确认。

可以采用 AI 置信度分层：

高置信度：自动确认。

中置信度：等待用户抽查。

低置信度：等待用户确认。

6.3 Question 状态机

Question 是整个研究系统的核心。

建议：

Question Created
Pending
Ready to Research
Researching
Evidence Collected
是否已经回答？
Answered
Insufficient Evidence
Verified / Accepted
Open：仍有争议
Archived
是
否

这里我建议保留两个重要字段：

Question Origin

Source Explicit：视频或文章原文明确提出。

AI Extension：AI 延伸问题。

Topic Inference：围绕主题推演。

Manual：用户手工提出。

Question Type

Factual：事实问题。

Conceptual：概念问题。

Comparative：比较问题。

Analytical：分析问题。

Practical：实践问题。

Hypothesis：假设验证。

为什么需要这两个字段？

因为 AI 延伸的问题，不一定值得立即研究。

例如视频原文提到：

Agent 如何管理长期记忆？

AI 可能延伸出：

LangGraph 如何实现跨会话记忆？

Mem0 和传统 RAG 有什么区别？

长期记忆是否需要向量数据库？

Agent 记忆是否应该支持遗忘？

这四个问题可能有价值，但它们不应该与视频原文提出的问题拥有相同的优先级。

所以：

来源类型决定问题的产生背景，问题类型决定问题的研究方法。

两者不要混为一个字段。

6.4 Topic 状态机

Topic 不应该因为某个 Research Job 完成就自动标记完成。

建议：

纯文本
Proposed
    ↓ 用户确认
Active
    ↓
Researching
    ↓
Consolidating
    ↓
Dormant / Archived

其中：

Researching：正在围绕主题收集证据、解决问题。

Consolidating：已经积累一定知识，正在总结。

Dormant：暂时搁置。

Archived：阶段性研究结束。

我甚至建议不要把 Topic 的研究进度完全交给 AI 自动判断。

可以同时存在：

用户设置的状态。

AI 推断的进展建议。

最终状态由用户决定。

6.5 Draft 从创作到视频发布的状态机

你目前创作发布只有一条 Draft。

但如果未来要真正支持视频创作，它需要覆盖整个内容生产流程。

我建议 Draft 状态：

Idea：创作选题
Brief：选题确认
Research：素材准备
Outline：大纲
Drafting：初稿
Review：审核修改
Approved：确认定稿
Production：视频制作
Ready：待发布
Published：已发布
Review：发布复盘

对应状态：

状态

	

含义




Idea

	

灵感或选题




Brief

	

已明确内容定位




Research

	

素材收集和证据准备




Outline

	

已形成大纲




Drafting

	

正在写作




Review

	

审核修改




Approved

	

已确认定稿




Production

	

视频制作中




Ready

	

已准备发布




Published

	

已发布




Reviewed

	

已复盘

这里还需要考虑一个问题：

文章和视频并不完全是同一种生产流程。

我建议 Draft 作为内容项目，后续增加子类型：

Article

Video

Short Video

Podcast

Other

对于视频，再增加可选字段：

视频脚本

分镜

配音

素材目录

剪辑状态

封面

发布平台

视频 URL

但现在不需要马上全部实现。

6.6 完整的业务闭环

把以上状态机组合起来，就是：

从灵感到内容发布

Capture · 灵感采集

机器人输入、视频 URL、公众号文章。

Source / Inbox

Extract · 知识提取

AI 解析原文，提取摘要、Note、Question、关键词。

Source / Notes / Questions

Organize · 知识组织

用户确认主题，AI 建议归类，建立父子主题关系。

Topics / Knowledge Links

Research · 深入研究

从 Question 出发，主动检索资料，积累 Evidence，形成研究结论。

Questions / Evidence

Create · 内容创作

从主题或研究成果发起创作，AI 生成大纲、初稿、脚本。

Drafts

Publish · 发布

文章发布、视频制作、视频发布。

Drafts / Publishing

Review · 复盘

记录阅读量、播放量、用户反馈，提炼下一轮研究问题。

Reviews / Questions / Topics

特别值得注意的是最后一步。

发布不是结束。

例如你发布了一期视频，评论区有人提出一个新的观点。

这个观点可以重新进入：

纯文本
发布复盘
  ↓
新 Question
  ↓
关联原 Topic
  ↓
下一轮研究

这样整个系统就形成了一个持续迭代的知识循环。

七、哪些表应该合并，哪些应该保留，哪些应该迁移？

这是比较具体的数据架构建议。

我不建议你因为现在有 17 张表，就为了减少数量而强行合并。

真正需要关注的是：

哪些表是真实业务实体？

哪些表只是系统运行数据？

哪些表只是用户展示投影？

哪些表是重复存储？

7.1 建议保留的核心业务表

表

	

建议

	

原因




Sources

	

保留

	

原始来源是知识系统的基础




Notes

	

保留

	

最核心的知识单元




Questions

	

保留

	

研究驱动的核心对象




Topics

	

保留

	

知识组织的核心对象




Evidence

	

保留

	

支持研究可信度




Drafts

	

保留

	

创作和内容生产核心




Reviews

	

保留

	

复盘与反馈




Knowledge Links

	

保留并重构

	

统一关系管理

其中 Knowledge Links 我认为非常重要。

你现在可以将它逐步标准化：

纯文本
Link ID
From Object Type
From Object ID
Relation Type
To Object Type
To Object ID
Created By
Confidence
Created At

例如：

纯文本
N001 → T001
Relation：Primary Topic

Q001 → T001
Relation：Research Question

E001 → Q001
Relation：Supports

D001 → N001
Relation：References

但有一个工程上的提醒：

飞书多维表格的关联记录字段更适合管理已知的表间关系，不适合把所有关系都设计成无法验证的纯文本 ID。

你可以保留 Knowledge Links 作为统一关系索引，但高频关联最好使用飞书原生双向关联字段，并通过程序同步维护。

不要出现关联表与原生关联字段互相不一致的情况。

7.2 建议合并或弱化的表

当前表

	

建议




Thoughts

	

评估并入 Inbox，作为输入类型和 AI 整理结果




Inbox

	

保留，作为原始输入入口和处理缓冲




收集箱

	

改成 Inbox 的视图，不再独立复制数据




主题工作台

	

改成 Topics 的视图




主题深入

	

尽量改成基于 Topic 的关联记录视图




创作发布

	

改成 Drafts 的视图




关键词词云

	

作为关键词统计展示，不作为核心业务数据

特别说一下 Thoughts。

你当前的灵感流转是：

纯文本
Inbox → Thoughts → Topics

我认为不需要单独保留 Thoughts 作为一个独立实体。

因为：

Inbox 记录原始灵感。

AI 整理后的内容可以作为 Inbox 的结构化字段。

如果用户确认需要长期沉淀，再创建 Note。

如果用户确认需要长期研究，再创建 Topic。

这样就能简化为：

纯文本
Inbox
  ├── Source
  ├── Note
  ├── Question
  └── Topic Proposal

但是有个前提：

如果 Thoughts 未来确实需要支持独立生命周期，例如用户持续编辑、拆分、演化一条灵感，那么它就应该保留为独立实体。

以你目前的需求，我倾向于合并。

7.3 建议保留的系统表

表

	

建议

	

用途




Agent Jobs

	

保留

	

任务调度和执行




Agent Devices

	

保留

	

设备注册和状态




Reviews

	

保留

	

复盘




关键词统计

	

保留

	

Dashboard 数据

另外新增：

Actions：统一行动队列。

Topic Proposals：主题候选和确认流程。

Topic Aliases：主题别名。

但 Topic Proposals 也可以先作为 Topics 的 Proposed 状态，不一定马上新建表。

7.4 是否应该拆成两个 Base？

我的建议是：

推荐 现阶段先保留一个 Base，暂时不要拆。

原因：

你现在的核心业务数据关联非常密集：

纯文本
Source
  ↕
Note
  ↕
Topic
  ↕
Question
  ↕
Evidence
  ↕
Draft

如果拆成多个 Base：

跨 Base 关联复杂度增加。

数据同步会引入延迟。

Local Agent 需要维护更多映射。

投影数据可能出现不一致。

用户也不一定能够获得更好的体验。

我建议先在一个 Base 内进行逻辑分区：

纯文本
Personal AI OS Base

01 核心知识数据
  Sources
  Notes
  Questions
  Topics
  Evidence
  Drafts
  Knowledge Links
  Topic Aliases
  Actions

02 用户工作台
  主要使用核心表的视图
  少量必要的投影表

03 系统运行数据
  Inbox
  Agent Jobs
  Agent Devices
  Reviews
  Keyword Statistics

什么时候拆？

当你遇到以下情况：

Agent Jobs 数量非常庞大，影响业务表操作。

系统日志和业务数据需要不同权限。

需要单独维护多个 Base 的生命周期。

系统数据更新频率明显高于业务数据。

这时候可以将：

Agent Jobs + Agent Devices + 运行日志

迁移到单独的 Personal AI OS Ops Base。

但是我仍然建议核心知识实体留在同一个 Base。

八、关键词系统应该怎么升级？

这部分我想特别提醒你：

不要把关键词当成 Topic 的替代品。

关键词与主题是两个完全不同的东西。

例如：

纯文本
AI
Agent
记忆
上下文
RAG
MCP

这些只是关键词。

但：

纯文本
AI Agent 记忆机制

才可能是一个有明确研究边界的主题。

8.1 建议关键词分成三个层级

层级

	

例子

	

用途




Raw Keyword

	

AI时代的自我学习

	

原始提取




Canonical Keyword

	

AI学习

	

归一化




Topic

	

AI时代的个人知识管理

	

长期研究

不要把三个层级全部放在一个关键词表里。

8.2 关键词归一化建议

当前 jieba TF-IDF + 字符串相似度可以保留。

但建议逐步升级为：

纯文本
原始关键词
   ↓
规则归一
   ↓
同义词匹配
   ↓
Embedding 语义相似度
   ↓
AI 判断是否为同一概念
   ↓
用户确认
   ↓
Canonical Keyword

这里尤其需要增加：

Keyword Merge History

因为关键词合并是有可能出错的。

例如：

Agent Memory

Memory Management

这两个概念相关，但并不完全相同。

如果仅仅因为语义相似就合并，很容易丢失知识粒度。

建议保留：

原始关键词。

标准关键词。

合并原因。

合并时间。

是否人工确认。

是否允许撤销。

8.3 关键词如何变成 Topic？

建议设计一个独立的确认流程：

纯文本
关键词排行榜
  ↓
用户发现感兴趣的关键词
  ↓
点击对应操作入口
  ↓
AI 检查已有 Topic
  ↓
推荐：
  1. 关联已有 Topic
  2. 创建新 Topic
  3. 创建某 Topic 的子主题
  4. 暂不处理

不建议关键词一旦达到频次阈值，就自动创建 Topic。

高频不代表值得研究。

有些关键词只是噪声，有些低频关键词反而是非常有价值的研究方向。

九、如何让飞书真正成为好用的工作台？

我想单独强调一个产品架构上的观点。

飞书不应该承担所有交互逻辑。

你现在的设备分工其实非常合理：

设备

	

职责




手机

	

灵感捕捉、快速查询、机器人交互




腾讯云

	

机器人、任务入口、消息通知




家庭 Windows

	

Local Agent、视频处理、研究、创作




飞书

	

数据管理、知识浏览、状态管理、工作台

这个架构不需要推倒重来。

我建议把它升级成三种交互方式。

9.1 飞书：管理与浏览

适合：

查看主题。

浏览知识笔记。

管理问题。

修改研究状态。

管理稿件。

查看统计信息。

9.2 机器人：自然语言操作

适合：

纯文本
帮我研究一下 Agent 的长期记忆机制。

把最近收集的三篇文章整理成一个研究方向。

我想写一篇关于 AI 时代个人知识管理的文章。

总结一下我最近一个月在缠论方面的学习进展。

机器人负责解析意图，生成任务或 Action。

9.3 Local Agent：实际执行

适合：

视频下载。

ASR。

文章抓取。

文献检索。

深度研究。

文章创作。

视频素材整理。

本地文件处理。

三者通过 Agent Jobs 和 Actions 协调。

这样飞书不需要具备复杂的交互能力。

它只需要提供清晰的状态、关联关系和操作入口。

十、我认为还应该增加一个非常重要的架构：任务调度与知识流转分离

你现在的 Agent Jobs 和知识对象之间可能存在一个隐性问题：

很多时候，一个任务完成就会直接修改知识对象。

例如：

纯文本
Research Job
  ↓
发现没有 Topic
  ↓
自动创建 Topic

我认为这种设计不够安全。

应该改为：

纯文本
Agent Job
  ↓
执行研究
  ↓
生成研究结果
  ↓
写入候选知识
  ↓
更新已有知识
  ↓
生成 Topic Proposal / Note / Evidence
  ↓
等待用户确认必要的决策

这里有两个独立的系统。

系统 A：任务执行系统

纯文本
Job ID
Job Type
Input
Status
Progress
Output
Error
Device
Created At
Completed At

负责回答：

任务有没有执行？执行到哪里？是否成功？

系统 B：知识管理系统

纯文本
Source
Note
Question
Topic
Evidence
Draft

负责回答：

最终产生了什么知识？这些知识有什么关系？

两者通过 Job Output 建立关系。

我还建议增加一个重要的工程机制：

Idempotency Key

例如一个视频 URL 被重复提交两次，不应该因为重复 Job 而生成两套 Source 和 Note。

可以用：

纯文本
Source Fingerprint
  = Platform + Canonical URL

对于文章，也可以使用规范化 URL 或内容哈希。

对于 Note，使用 Source ID + Extractor Version + Knowledge Point Index 等组合生成稳定的外部幂等键。

这样即使重复执行任务，也能避免重复生成业务对象。

十一、分阶段实施路线：先解决困惑，再建设能力

最后是我认为最重要的部分。

你现在千万不要继续增加功能。

你已经有 17 张表、126 条知识结构化数据、多个工作台、完整的 Agent 调度系统。

现在最需要的是一次架构收敛。

我建议分四个阶段。

Phase 1：先解决数据模型和主题混乱
最高优先级

预计工作重点：数据模型、投影逻辑、历史数据修复。

任务

	

优先级




明确六种核心对象的职责

	

P0




增加 Parent Topic

	

P0




增加 Topic Type

	

P0




增加 Topic Status

	

P0




禁止 Note 标题自动创建 Topic

	

P0




增加 Topic Proposal 流程

	

P0




修改主题深入投影去重

	

P0




增加 Primary / Secondary 关系

	

P1




增加 Topic Alias

	

P1




实现 Topic 合并机制

	

P1

尤其要先处理现有数据：

检查目前 10 个 Topic。

找出由 Note 标题自动创建的 Topic。

判断哪些是综合主题，哪些是子主题。

修复父子关系。

修复重复关联。

重新生成主题深入投影。

不要直接删除历史 Topic。

先迁移、建立关系、验证投影，再考虑清理。

Phase 1 的验收标准：

不会再自动创建 Note 标题对应的正式 Topic。

同一条 Note 不会在同一个综合主题中重复出现。

父主题可以展示子主题知识。

用户能清楚理解一个 Note 为什么关联多个 Topic。

所有主题都有明确状态。

Phase 2：重新设计飞书工作台
高优先级

重点是降低日常使用成本。

任务

	

优先级




新增我的工作台

	

P0




收集箱改为 Inbox 视图

	

P0




主题工作台改为 Topics 视图

	

P0




主题深入改为层级聚合视图

	

P0




创作发布改为 Drafts 视图

	

P0




新增 Actions

	

P0




增加待确认主题入口

	

P1




增加待研究问题入口

	

P1




优化关键词排行

	

P2




美化 Dashboard

	

P2

这一阶段最重要的验收标准：

每天打开飞书，只需要进入一个工作台，就知道自己有哪些待处理任务。

Phase 3：完善研究和创作状态机

重点是让知识真正产生价值。

任务

	

优先级




Question 生命周期

	

P0




Question 来源分类

	

P0




Evidence 与 Source 建立追溯关系

	

P0




Evidence 支持 / 反驳 Note

	

P1




Draft 与 Note / Evidence 关联

	

P1




创作状态机

	

P1




研究任务自动生成 Action

	

P1




发布复盘

	

P2

这一阶段的验收标准：

用户可以从一个 Topic 出发：

纯文本
查看知识
  ↓
发现问题
  ↓
开展研究
  ↓
积累证据
  ↓
形成结论
  ↓
生成文章或视频
  ↓
发布
  ↓
复盘
Phase 4：增强 AI 主动性

这一阶段才考虑更复杂的 Agent 能力。

能力

	

说明




语义聚类

	

自动识别相似知识




Topic 自动推荐

	

根据 Note、Question 推荐已有主题




Topic 合并建议

	

发现重复主题




知识缺口发现

	

发现研究主题缺少哪些证据




自动生成研究计划

	

从 Question 生成研究任务




主动创作建议

	

发现适合创作的主题




定期知识复盘

	

自动回顾近期知识和学习进度

我特别建议增加一个能力：

Knowledge Gap Detection（知识缺口发现）。

例如：

纯文本
主题：Agent 长期记忆

已有：
- 短期记忆机制
- 上下文压缩
- RAG 基础原理

缺少：
- 长期记忆存储机制
- 记忆检索策略
- 记忆更新和遗忘
- 实际工程案例

AI 建议：
继续研究长期记忆的存储和更新机制。

这比单纯生成关键词、摘要更有价值。

因为它能够帮助你发现自己还不知道什么。

十二、最终推荐的数据架构

我把前面的建议压缩成一份最终推荐架构，方便你后续交给 Codex。

Personal AI OS · Target Architecture

01 · Capture Layer

Inbox · Sources

接收灵感、文章、视频、外部资料

02 · Knowledge Layer

Notes · Questions · Evidence

知识提取、研究问题、证据沉淀

03 · Organization Layer

Topics · Topic Aliases · Knowledge Links

主题树、别名、知识关联、主题治理

04 · Creation Layer

Drafts · Reviews

研究成果、文章、视频、发布和复盘

05 · Orchestration Layer

Actions · Agent Jobs · Agent Devices

行动队列、任务调度、设备执行

User Interface

飞书

管理和浏览

机器人

自然语言交互

Local Agent

任务执行

我认为这套架构足够支撑你未来相当长一段时间的发展，不需要现在就引入复杂的知识图谱数据库、Neo4j 或自定义前端。

飞书多维表格依然可以作为主要业务数据层。

十三、最后，我想特别强调三个产品决策

这三个决策比增加十个 AI 功能更加重要。

决策一：不要让 AI 替用户决定什么值得成为一个长期主题

AI 的职责是：

发现关联。

提出建议。

推荐归类。

发现潜在重复。

识别知识缺口。

用户的职责是：

决定研究方向。

确认主题边界。

决定是否合并。

决定是否值得长期投入。

否则系统很容易变成一个不断自动创建文件夹的 AI。

决策二：不要把数据完整性和用户体验混为一谈

底层允许：

一条 Note 关联多个 Topic。

一个 Topic 包含多个子主题。

一条 Evidence 支持多个观点。

一个 Draft 引用多个研究主题。

但前端必须进行合理聚合。

用户不应该因为底层关系复杂，就被迫理解复杂的数据库关系。

这是产品架构师需要解决的问题，而不是让用户自己适应系统。

决策三：从现在开始，所有新功能都必须回答一个问题

它是否能帮助用户更快地完成从知识输入到知识输出的闭环？

例如：

功能

	

我的判断




Topic 父子关系

	

非常值得做




Topic 合并和别名

	

非常值得做




统一 Actions

	

非常值得做




Question 研究状态

	

非常值得做




Evidence 追溯

	

非常值得做




关键词语义聚类

	

有价值，但可以后置




自动生成更多 Topic

	

不建议




复杂知识图谱可视化

	

目前不值得




自定义 Web 前端

	

目前不值得




更多统计 Dashboard

	

目前不值得

十四、我建议你下一步直接做什么？

如果我是这个项目的产品架构负责人，我不会立即让 Codex 开发 Phase 2，更不会让它继续添加 AI 能力。

我会先安排一个独立的架构重构任务：

Personal AI OS · V2 架构重构

建议立即启动

第一轮只做五件事：

重新定义 Source、Note、Question、Topic、Evidence、Draft 的实体职责和关系。
重构 Topic 父子关系、别名、状态和合并机制。
修复当前 10 个 Topic 的历史数据和主题深入重复展示问题。
重新梳理 17 张表，确定权威数据表与用户视图的边界。
设计 Actions 统一行动队列和新的飞书工作台信息架构。

本轮暂时不做：

不引入新数据库。

不开发自定义前端。

不增加复杂 AI Agent。

不重写现有视频和文章解析流程。

不大规模调整 Local Agent 调度架构。

我还建议在正式修改数据库之前，先让 Codex 对现有数据进行一次只读审计，输出：

17 张表的完整字段、关联关系。

现有 10 个 Topic 的名称、来源、父子关系建议。

所有重复关联和潜在错误关联。

53 条 Note 的主题归属情况。

50 条 Question 的来源和主题分布。

当前工作台投影与真实数据之间的映射关系。

先审计，再设计迁移方案，最后执行数据迁移。

不要让 Codex 一边改数据模型，一边自行猜测历史数据应该如何归类。

我的最终判断：

你的 Personal AI OS 目前最需要的不是变得更像一个 AI Agent 平台，而是变得更像一个真正可靠的个人知识操作系统。

我认为它未来最有价值的地方，不是你能收集多少篇视频、文章，也不是 AI 能生成多少条 Note。

而是几年之后，你可以随时问它：

我过去研究过哪些关于 Agent 记忆的知识？

我当时为什么会对这个问题产生兴趣？

哪些观点有可靠证据，哪些只是当时看到的说法？

这个问题还有哪些没有解决？

我能否把过去半年积累的知识整理成一篇有价值的文章？

它能够准确地找到答案，并且能够追溯到原始来源。

这才是 Personal AI OS 真正应该追求的终点：不只是帮你记住信息，而是帮助你持续积累、组织、验证和复用自己的认知。