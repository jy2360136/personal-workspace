# Personal AI OS 当前项目全盘汇总

- 生成日期：2026-12-04
- 用途：交付给 ChatGPT 或其他分析工具
- 不含密钥、Token、API Key 或登录凭证

## 1. 项目目标

Personal AI OS 以飞书为主要用户界面，家里 Windows 电脑运行 Local Agent，腾讯云运行常驻机器人。用户发送灵感、视频或文章后，系统先生成待审核知识卡片，而不是直接创建长期知识对象。

## 2. 当前核心原则

- AI 只生成待审核卡片。
- Note 和 Question 统一为用户可见的“知识卡片”。
- 采纳只确认卡片有效，不等于创建 Topic。
- 正式 Topic 必须由用户明确确认。
- AI 不得直接创建 Note、Question、Topic、Evidence。
- 拒绝卡片不进入待审核和已采纳视图。

## 3. 当前工作台

```text
01 收集箱
  └── 知识卡片
      ├── 待审核
      ├── 已采纳
      └── 有效卡片

02 主题深入
  ├── 主题工作台
  └── 主题深入

03 创作发布
  └── 创作发布

99 系统数据（勿动）
  ├── Inbox
  ├── Agent Jobs
  ├── Agent Devices
  ├── 空的旧 Notes/Questions/Topics/Evidence/Drafts/Reviews
  ├── 空的 Knowledge Links
  └── 旧收集箱投影与关键词 Dashboard
```

## 4. 知识卡片

字段包括：

- Card ID
- 来源标题 / 来源类型 / 来源链接
- Source ID / Inbox ID / Job ID
- 卡片类型：要点 / 问题
- 标题
- AI 答案
- 原文摘录
- 来源定位
- 问题来源
- 答案依据
- 优先级
- 审核状态：待审核 / 已采纳 / 已拒绝
- 成题状态：未成题 / 待确认主题 / 已关联主题 / 已忽略
- Topic ID
- 标签
- 采纳按钮
- 拒绝按钮

## 5. 当前数据状态

- Inbox：11 条原始输入。
- Agent Jobs：19 条系统任务审计。
- Agent Devices：4 条设备记录。
- 知识卡片：0 条，等待新输入。
- Sources：9 条来源记录已从备份恢复。
- Thoughts：2 条原始灵感记录已从备份恢复。
- Notes、Questions、Topics、Evidence、Drafts、Reviews、Knowledge Links：全部为 0。
- 主题工作台、主题深入、创作发布：全部为 0。

## 6. 历史数据重置

2026-12-04 已完成：

- 删除旧 Thoughts：2 条。
- 删除旧 Sources：9 条。
- 删除旧 Notes：63 条。
- 删除旧 Questions：57 条。
- 删除旧 Topics：10 条。
- 删除旧 Evidence：2 条。
- 删除旧 Drafts：1 条。
- 删除旧 Reviews：7 条。
- 删除旧 Knowledge Links：40 条。
- 清空旧收集箱、关键词词云、主题工作台、主题深入、创作发布投影。
- 保留原始 Inbox 并清除旧 AI 处理结果。
- 根据用户纠正，已从备份恢复 Sources 9 条和 Thoughts 2 条；未恢复 Notes/Questions。
- 完整备份保存在 `test-results/2026-12-04-pre-reset-backup/`。

## 7. 当前代码行为

- 视频分析结果写入知识卡片。
- 文章分析结果写入知识卡片。
- 文字灵感写入要点知识卡片。
- Notes 和 Questions 不再作为新流程写入表。
- 知识卡片按钮通过飞书原生 Button + Workflow 实现。
- 采纳和拒绝 Workflow 均已真实点击验证。
- 烟测卡片已删除。

## 8. 当前缺口

- 腾讯云飞书机器人尚未重新部署新版本。
- 11 条 Inbox 原始输入尚未重新生成知识卡片。
- Topic 候选确认流程尚未实现。
- 研究、Evidence、Draft 流程等待 Topic 流程恢复。
- 旧表结构保留但为空，后续可物理归档。
