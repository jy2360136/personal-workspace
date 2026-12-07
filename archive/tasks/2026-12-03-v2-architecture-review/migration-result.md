# Topic 父子层级迁移结果

- 执行时间：2026-12-03T17:37:23.091725+08:00
- 父主题：二次元游戏厂商竞争与长线运营 (`topic-5e4c56576c77`)
- 子主题数：6
- 删除多余 Note→父主题链接：6
- 新建 Topic child_of 链接：6
- 主题深入投影行数：32 → 26
- 父子重复对数：0
- 验证结果：通过

## 迁移映射

- 第三方流水口径 -> 二次元游戏厂商竞争与长线运营
- 存量竞争 -> 二次元游戏厂商竞争与长线运营
- 工业化内容生产 -> 二次元游戏厂商竞争与长线运营
- 多端互通与形态外溢 -> 二次元游戏厂商竞争与长线运营
- IP厚度与社区生态 -> 二次元游戏厂商竞争与长线运营
- 长生命周期产品 -> 二次元游戏厂商竞争与长线运营

## 证据

- 迁移前备份：`D:\personal-workspace\test-results\2026-12-03-v2-topic-migration\backup.json`n- 迁移结果：`D:\personal-workspace\test-results\2026-12-03-v2-topic-migration\migration-result.json`n- 写入后验证：`D:\personal-workspace\test-results\2026-12-03-v2-topic-migration\verification.json`n- 写入后审计：`D:\personal-workspace\test-results\2026-12-03-v2-audit-post-migration\audit-summary.md`

## 回滚命令

```powershell
python scripts/migrate_topic_hierarchy.py --rollback D:\personal-workspace\test-results\2026-12-03-v2-topic-migration\backup.json
```

回滚会恢复 Topics、Notes 和 Knowledge Links 的迁移前字段，并重建投影；新增字段保留但清空。
