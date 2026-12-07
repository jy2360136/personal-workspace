# 数据库迁移

本项目使用 Alembic 管理 Personal AI OS 的数据库结构。迁移文件是唯一的结构变更来源，应用启动时的 `create_all` 只用于本地开发兜底。

## 本地验证

在项目根目录执行：

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
```

默认使用 `data/personal_ai_os.db` 的 SQLite 开发库。迁移配置读取 `PERSONAL_AI_OS_DATABASE_URL`，不会把凭据写入 `alembic.ini`。

## 腾讯云 MariaDB

上线前由维护者在服务器环境中设置：

```text
PERSONAL_AI_OS_DATABASE_URL=mysql+pymysql://personal_ai_os:<secret>@127.0.0.1:3306/personal_ai_os?charset=utf8mb4
```

然后执行：

```bash
python -m alembic upgrade head
```

不要在生产环境使用开发默认密码或默认 JWT secret。前端只上传构建产物 `dist/`，不要在 4 核 4G 服务器上执行 `npm install` 或 `npm run build`。

## 已有开发库的基线处理

如果数据库是早期通过应用启动时的 create_all 创建、已有业务表但没有 alembic_version，不要直接执行 upgrade。先备份数据库并确认表结构与初始迁移一致，然后执行：

~~~powershell
.\.venv\Scripts\python.exe -m alembic stamp 883321d45186
.\.venv\Scripts\python.exe -m alembic upgrade head
~~~

生产 MariaDB 的新库不要 stamp，直接从空库执行 upgrade head。

## 生成新迁移

```powershell
.\.venv\Scripts\python.exe -m alembic revision --autogenerate -m "describe change"
```

生成后必须人工审阅 `migrations/versions/`，确认 MariaDB 的外键、索引长度和字段默认值符合预期，再提交。
