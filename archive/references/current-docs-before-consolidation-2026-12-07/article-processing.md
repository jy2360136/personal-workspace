# 微信公众号文章处理

- 状态：可用
- 验证日期：2026-12-03

## 调用链

```text
手机私聊机器人发送公众号 URL
  -> 腾讯云机器人识别 mp.weixin.qq.com
  -> Inbox（文章链接）+ Agent Job（文章分析）
  -> 家里 Local Agent 领取
  -> ArticleExtractor
  -> Trafilatura 正文抽取
  -> OpenCode Go 摘要、关键词、观点和问题
  -> 单一学习档案云文档
  -> Source + Notes + Questions
  -> Inbox 回写真实标题、摘要、关键词和完成状态
```

## 已验证文章

- 标题：《Prompt和Skill之后，我们可能都得学一点「AI管理学」》
- 原文：https://mp.weixin.qq.com/s/6TgflP0YZapTzj8t36kNLw
- 学习档案：https://my.feishu.cn/docx/FEqUdySnxoMiArxwuLTcpNxwnDb
- 生成：Source 1 条、Notes 8 条、Questions 4 条

## 关键词

- 使用 jieba TF-IDF 提取中文关键词。
- 规则层处理常见同义词，例如：
  - `AI时代的学习`
  - `AI时代的自我学习`
  - 统一归并为 `AI学习`
- 更复杂的语义合并后续可接 embedding。

## 限制

- 微信公众号可能触发环境验证。
- 当前使用浏览器 User-Agent + Referer + Trafilatura，覆盖当前验证文章，但不保证所有公众号。
- 文章不会自动创建 Topic，仍由用户确认。
