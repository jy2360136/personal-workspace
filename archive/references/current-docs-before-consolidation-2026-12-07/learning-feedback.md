# 反馈驱动的学习生成

- 更新时间：2026-12-06
- 状态：最小反馈闭环已实现并在本地验证

## 目标

让 AI 生成的知识卡片逐步贴合个人学习目标，而不是反复产生商业推广、空泛概括和同一实体被拆碎的多条结论。

## 当前真实调用链

~~~text
用户废弃 AI 笔记 + 可选原因
        ↓
learning_feedback（追加式反馈）
        ↓
Local Agent 启动时读取最近反馈与最新学习画像
        ↓
Prompt 注入个人偏好与明确反例
        ↓
视频 / 文章 / 随想生成更聚合的学习卡片
~~~

## 与 grill-me 的关系

当前 Local Agent **没有直接执行 grill-me skill**。它使用的是项目内的 `phase0_agent/video/analysis.py` 和 `scripts/process_personal_ai_os_jobs.py` 中的固定分析 Prompt。

这些 Prompt 吸收了 grill-me 的通用原则：

- 挑战隐含假设。
- 追问证据强度和来源。
- 寻找反例与适用边界。
- 给出可验证的下一步。

但不把交互式多轮 grill 流程强行放进离线批处理。用户仍可在单张笔记的“继续深入”中进行不限轮数对话。

## 数据模型

### learning_feedback

追加式记录用户对 AI 笔记的接受和废弃动作：

- note_id / source_id
- action：accepted / rejected
- reason：用户填写的废弃原因
- 笔记标题、正文、类型和来源类型快照
- created_at

不修改原始消息、字幕或笔记内容。

### learning_profiles

版本化学习画像：

- version
- content
- feedback_count
- model_name
- created_at

最新版本会注入后续分析 Prompt。历史版本保留，便于审计和回滚。

## API

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/notes/{id}/reject` | 废弃笔记，可提交 `reason` |
| GET | `/api/learning/feedback` | 查询学习反馈 |
| GET | `/api/learning/profile/latest` | 读取最新学习画像 |
| POST | `/api/learning/profile/rebuild` | 根据带原因的废弃反馈重建画像 |
| POST | `/api/sources/{id}/process` | 支持 `replace_pending=true` 重新分析 |

## 分析规则

- `knowledge_points` 是视频学习卡片的唯一主来源。
- 同一实体或概念只生成一条卡片，合并定义、方法、证据强度、限制和行动建议。
- 短视频目标 3-5 张知识卡，长视频最多 6-8 张。
- 不再生成独立疑问卡；每张知识卡在 open_questions 中附带进一步追问。
- 商业推广、优惠券、小程序、带货、价格促销和购买链接被 Prompt 与确定性过滤器双重排除。
- 用户最近废弃原因和最新学习画像会作为附加约束进入 Prompt。

## 重新处理语义

- `replace_pending=true` 只在新分析成功回写后删除该来源的旧待审核笔记。
- 已采纳、已废弃、原始消息和字幕不会被替换。
- 新 Job 会优先复用来源已有字幕，避免重复下载和 ASR。

## 周度学习画像

运行：

~~~powershell
.\.venv\Scripts\python.exe scripts\rebuild_learning_profile.py
~~~

该脚本登录本地 API，读取带原因的废弃反馈，让 OpenCode Go 生成新的版本化学习画像，供下一轮分析使用。

## 本地真实结果

来源《最被低估的4种补剂，你错过几个》：

- 重新分析前：13 条碎片化待审核结论，包含“视频含商业推广”。
- 重新分析后：4 张聚合知识卡，独立疑问卡为 0，每张卡包含进一步追问。
- 四条结论分别聚合为：活性维生素 B 族、鱼油与 Omega-3、辅酶 Q10、镁与补剂形态。

来源《女儿上小学了，AI时代，下一代学什么？》：

- 重新分析前：21 条高度重复的待审核笔记。
- 重新分析后：4 张知识卡，独立疑问卡为 0。
- 四张卡分别聚合为：AI 作为定制家教、coding 是当前最大杠杆、AI 高手画像与基础原理、AI 杠杆放大效应。
- 每张卡均包含核心结论、方法、案例、证据强度、限制、行动建议和进一步追问。
- 商业推广元信息：0 条。
- 原字幕 3143 字保留。
- 旧 13 条待审核笔记被替换；已采纳、已废弃和原始来源未受影响。

## 当前限制

- 学习反馈目前尚未积累带原因的样本，因此还没有实际学习画像版本。
- 周度画像重建需要用户先通过内联废弃原因输入区提供反馈。
- 画像由模型生成，必须视为可版本化的弱偏好，不应无条件覆盖用户明确规则。
- 定时自动执行周度画像尚未配置。
