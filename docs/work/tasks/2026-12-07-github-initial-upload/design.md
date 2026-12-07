# 上传方案

## 数据边界

只上传可重建或应长期保留的源码、迁移、测试、脚本、当前文档、历史任务证据和示例配置。

以下内容保留在本机：

- `.env` 和所有 `*.local.json`
- SQLite 数据库及备份
- `.venv/`、`node_modules/`
- 日志、临时文件、测试运行产物
- `dist/`、`*.tsbuildinfo` 和 Windows 构建产物

## 认证方案

优先使用专用 SSH Key 推送，不在仓库、远程 URL、命令行或日志中保存 GitHub 账户密码或 Personal Access Token。

## 提交策略

仓库当前为空，初始化 `main` 分支后创建首次提交，再推送到 `origin/main`。
