# Kirameku 私有发布

发布物以完整 Git SHA 命名。`frontend` 是可独立启动的 Next.js 构建，`backend` 含 FastAPI、迁移、Python 哈希锁以及从同一提交构建的 `admin/dist`。`release.json` 记录工具版本、平台及文件哈希，`dependencies.json` 记录生产依赖。发布物及其 manifest 须来自可信构建者。

## 构建

准备 Linux amd64 和 [工具链版本](toolchain.json)中的 Python、Node.js、pnpm，以及该 Python 随附的 pip。选择与目标主机相同架构和兼容 glibc 的构建环境。Node、pnpm 须位于 `PATH` 中。在生产外运行构建。

```bash
python3.11 deploy/release.py build --revision HEAD --output-dir /srv/kirameku-artifacts
python3.11 deploy/release.py verify /srv/kirameku-artifacts/<full-commit>
```

前后台以 pnpm 冻结安装，Python 执行哈希约束同步，前台字体随 pnpm 锁分发。构建使用 Git archive 中的代码，并使用合成数据做后端测试。分发可使用保留相对链接和目录结构的 tar 包，校验和通过独立渠道交付。

## 主机准备

以 `kirameku` 运行服务，将 Node 安装在 `/opt/kirameku/tools/node`。提前建立服务账号可写的 `/var/lib/kirameku/uploads` 和 `/var/lib/kirameku/cache`。发布目录由运维用户控制，服务账号只读。

复制三份 [systemd 模板](systemd/) 和 [专用 Nginx 配置](nginx/preview-nginx.conf)。按 [环境模板](api.env.example) 写入 `/etc/kirameku/api.env`，属主 root，模式 0600。先执行 `systemd-analyze verify` 和针对私有 Nginx 配置的 `nginx -t`，按维护窗口重载。反代和应用只监听回环，维护者经 SSH 隧道访问 18080。反代覆盖客户端转发头，API 只信任回环代理。SSH 私有入口上的客户端地址会汇合到回环，公开场景需要重新验证限流。

当前服务器上的旧 release 缺少此格式的 manifest。首次接入前先恢复并验证旧 units、Nginx 配置和指针的回退路径，在独立候选环境验收新布局。日常发布只接受已安装且通过 manifest 校验的版本。

## 数据库准备与版本切换

先运行 `python3.11 deploy/release.py install /srv/kirameku-artifacts/<full-commit>`。安装只准备运行环境。数据库维护进程另行加载已经批准的候选数据库环境变量，在该 release 的 `backend` 目录按场景执行。

```bash
../.venv/bin/python -m app.schema upgrade
../.venv/bin/python -m app.schema verify
# 仅在需要初始化项目的新库上执行
../.venv/bin/python -m app.schema bootstrap-projects
```

首次 upgrade 只接收无业务对象的库。历史库的基线识别、差异迁移和登记在备份恢复的候选库上完成。服务模式启动只检查迁移版本。初始迁移不可降级，数据回退使用已验证的备份。

在反代就绪且数据库版本、候选配置通过验收后，执行 `python3.11 deploy/release.py activate <full-commit>`。脚本切换 `current`，重启 Kirameku Web 和 API，经 18080 验证首页、健康接口、项目查询和后台入口。失败后恢复原指针并复查旧服务。用 `python3.11 deploy/release.py rollback` 回到上一版，也可传入已安装的 Git SHA。

## PostgreSQL 备份与恢复

由受限的 `pg_service.conf` 和 `.pgpass` 提供连接。用与源库主版本匹配的客户端。备份输出到限制访问的目录，留存或传输前按数据保全方案加密。

```bash
PGSERVICE=kirameku_source bash deploy/backup.sh kirameku /srv/private-backups
PGSERVICE=kirameku_candidate bash deploy/restore.sh /srv/private-backups/<backup> kirameku_restore_rehearsal
```

恢复先验证校验和，再创建全新的目标库并在单事务中恢复。若目标名已被占用，创建失败后直接退出。若恢复中断，保留候选库供查证，下一次演练使用新库名。应用回滚和数据库恢复分别执行。
