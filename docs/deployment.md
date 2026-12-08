# 部署与备份

单台服务器运行一个应用实例和一个 HTTPS 入口。需要 Docker Engine、Compose，以及一条指向这台服务器的域名解析。开放 80 和 443 端口。在仓库根目录的本机 `.env` 写入实际域名，启用 AI 时再提供服务端密钥。Git 已忽略这个文件。

```dotenv
CAFE_DOMAIN=cafe.example.com
EJU_TOEFL_DEEPSEEK_KEY=
```

```sh
docker compose up -d --build
docker compose ps
```

打开自己的域名，选择「第一次来？注册一个账户」。用户名可以用中日文、字母和数字，密码至少 12 个字符。Caddy 负责 HTTPS，Waitress 提供网页服务，SQLite 和任务队列在 `cafe-data` 持久卷中。更新时再次运行上面的启动命令并继续使用同一个卷。上线前可用 `GET /healthz` 检查实例。日常备份应从数据库的 SQLite 在线备份接口或停机后的完整数据卷取得。

两台设备同时修改不同记录时，手帐会合并改动。两边改到同一个字段时，页面会让本人选择。忘记密码时，可由运营者核实本人后通过终端重置，新密码由交互式提示读取，旧会话随即失效。

```sh
docker compose exec cafe python cafe_admin.py --reset-password 用户名
```

已有外部 HTTPS 代理时也可以直接运行应用镜像。提供 `CAFE_PUBLIC_ORIGIN=https://自己的域名`，将 `/data` 挂载为持久卷，只通过代理转发给应用。只有部署在受控代理内网时才配置 `CAFE_TRUSTED_PROXY`；Compose 内的应用端口只在该栈内可达。本机可用下列方式验收要求登录的云端模式。

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements-cloud.txt
CAFE_PUBLIC_ORIGIN=http://127.0.0.1:8080 .venv/bin/python cafe_server.py --cloud --port 8080 --db var/cloud-preview.sqlite3 --no-jobs
```

`--no-jobs` 用于验收账户与持久化，正式启动命令会同时运行日本时间的便笺、公告核对和补题任务。

在已有 Docker 引擎的机器或 CI 上运行 `python3 scripts/check_cloud.py`，可以构建正式镜像、注册临时账号并保存待办。脚本先更换容器，用同一卷登录和读回记录，再用备份恢复到新卷，重新登录核对手帐。已有镜像可以通过 `--image` 指定。验收结束会清理本次创建的容器、卷和测试账号。


## 在已有网站的服务器上内测

在项目根目录构建要验证的提交，指定镜像并启动独立的咖啡厅。应用监听本机回环端口，后台联网任务在内测期间暂停。已有网关可以继续服务其他网站。

```sh
export CAFE_IMAGE="sage-cafe:$(git rev-parse --short=12 HEAD)"
docker build -t "$CAFE_IMAGE" .
docker compose -f deploy/compose.internal.yaml up -d --wait
curl -fsS http://127.0.0.1:53910/healthz
```

内测默认使用数据卷 `sage-cafe_cafe-data`。后续部署沿用这个卷。可以用 `CAFE_LOCAL_PORT` 调整回环端口，用 `CAFE_DATA_VOLUME` 明确指定要验收的恢复卷。

接入已有的 HTTPS 网关时，在服务端私有环境中填写 `CAFE_DOMAIN` 和 `CAFE_GATEWAY_NETWORK`。前者是考生使用的主机名，后者是已有反向代理所在的 Docker 网络名。需要真实来源 IP 时将 `CAFE_TRUSTED_PROXY` 设为该入口的内网 IP。启用 AI 前填入 `EJU_TOEFL_DEEPSEEK_KEY`。在网关里为该域名转发到 `sage-cafe-app:8080`。以下命令沿用内测卷，切换为 HTTPS 并开启定时任务。

```sh
docker compose -f deploy/compose.internal.yaml -f deploy/compose.gateway.yaml up -d --wait
```

在服务器运行下列命令可以保存发布前快照。日备份使用相同命令并加上 `--daily`，按 UTC 星期几轮换七份，新的快照通过检查后才替换旧文件。目标目录应只允许维护人员访问。异机备份可以从这里复制已经完成的快照。

```sh
cafe_container=$(docker compose -f deploy/compose.internal.yaml ps -q cafe)
python3 deploy/backup.py save "$cafe_container" /var/backups/sage-cafe
```

`save` 输出文件路径。要演练恢复，请把该路径作为最后一个参数传入。恢复命令创建一个新卷，在里面核验账户、手帐和练习数据库，然后输出卷名。考试订正、题目和错题记录都随数据库保存。考试来源的网页缓存可重新采集，服务端密钥由运营者单独保管。

```sh
python3 deploy/backup.py restore "$CAFE_IMAGE" /var/backups/sage-cafe/已保存的快照.sqlite3
```
