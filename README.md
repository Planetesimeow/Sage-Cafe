# 鼠尾草咖啡厅 · Sage Café

和浮空岛咖啡厅的店员栞一起准备日本本科考学。窗边手帐可以记录 EJU、托福、雅思和 JLPT N1 成绩，搜索大学与专业、调配志望顺位，并把已选路线的正式日程放进日历。

## 在本机开店

需要 Python 3.10 或更新版本和日本时区数据。在项目根目录运行下面的命令。macOS 也可以双击「启动咖啡厅练习.command」。

```sh
python3 cafe_server.py --open
```

[打开本机首页](http://127.0.0.1:53628/#desk)。服务在本机回环地址监听。保持进程运行，定时任务就能在浏览器关闭后继续工作。访客沿用这台浏览器里的手帐。点页首「登录 / 注册」可创建独立的账户。在同一个服务上登录同一账户，可在另一台设备继续编辑志望、成绩和待办，并接着做黑板上的题。账户的手帐、练习记录、会话和排队任务保存在 `var/practice.sqlite3`。旧访客手帐可继续从原浏览器打开。

DeepSeek 服务从环境变量 `EJU_TOEFL_DEEPSEEK_KEY` 或本机专用密钥文件读取凭据。首次配置可运行 `python3 -m practice_engine.configure_key`。公告 PDF 可使用系统的 `pdftotext` 或 Python 的 `pypdf` 提取正文。

## 在服务器开店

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


### 在已有网站的服务器上内测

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

## 运营监控

先注册自己的账户，再在项目目录运行 `python3 cafe_admin.py --grant-monitor 用户名`。容器中使用 `docker compose exec cafe python cafe_admin.py --grant-monitor 用户名`。登录后从「我的账户 → 打开运营监控」进入，也可直接打开[本机运营后台](http://127.0.0.1:53628/admin/monitor)。将命令换为 `--revoke-monitor` 可立即收回权限，已登录的会话也会在下次请求时重新核验。

- **AI 用量**按现场出题、夜间补题、便笺与问候、学校公告和考试公告归集。每次真实模型请求单独计数，包含失败重试、盲审、材料核查和退稿重出。缓存命中、未命中及输出按请求时的人民币费率估算，取用已经备好的题不产生模型请求。缺少适用费率或完整用量的请求列入待计价。实际扣款以 DeepSeek 账单为准。[DeepSeek 官方价格](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/)
- **用户活动**以日本自然日统计新注册、登录、打开手帐、修改已建立的手帐、首次交卷和错题复习。活动按注册账户去重，跨设备或跨年度仍算一人。自动轮询、匿名访客和后台备题不计入。注册时签发的会话计入成功登录。
- **错误日志**记录网页服务异常、模型错误、后台任务重试，以及学校公告和考试日程抓取失败。可按来源、级别和时段筛选，查看 HTTP 状态、尝试次数和已安排的重试时间。日志仅保存预设原因和公开来源域名。

时段可选今天、近 7 天和近 30 天。勾选「每分钟刷新」可持续查看当前筛选，切到其他标签页或展开逐日明细时会暂停刷新。监控明细保留 90 天，采集起点显示在页尾。现有账号总量从账户库读取。人民币费率使用北京时间，2026 和 2027 年休假安排已录入。新年度假期表尚未补入时，可能涉及节假日的高峰请求显示为待计价。[2026 年节假日安排](https://www.gov.cn/gongbao/2025/issue_12406/material/gwygb202532.pdf) · [2027 年节假日安排](https://www.gov.cn/zhengce/content/202611/content_7085101.htm)

## 招生与考试复核

负责人登录后，可从「我的账户 → 招生与考试复核」进入[本机复核台](http://127.0.0.1:53628/admin/reviews)。在项目目录运行 `python3 cafe_admin.py --grant-review 用户名` 开通权限，使用 `--revoke-review` 收回。容器中可运行 `docker compose exec cafe python cafe_admin.py --grant-review 用户名`。复核权限单独授予，同时拥有运营监控权限的负责人也可以从监控页进入。

在「待复核」里选择大学招生或考试，打开一条提案即可对照上一版、本次原文和适用范围。大学公告保留采集时的文本存档，考试场次列出主办方来源以及对应考区的报名和考试时间。采纳或驳回前可以填写内部备注。「处理记录」保留决定和经手人。遇到新提案或另一位负责人先处理，页面会显示最新状态。

新核实的日程继续自动同步。已有截止日变化、报考资格收紧、停招和来源冲突进入复核。大学日历按专业和选拔路线匹配，报名簿随考试决定更新。考日变动时，已报名考生需要核对自己的报名记录。打开的手帐会在下次同步时取得变更。

本机也可用 `python3 cafe_admin.py --create-local-test 用户名` 创建专用测试账号，密码在终端交互输入。这个账号和它的会话只在本机回环服务生效。仓库不预置测试账号或密码。

## 小黑板与岛上的钟

| 日本时间 | 咖啡厅的安排 |
| --- | --- |
| 周一 03:00 | 核对志望校和日本考区的 EJU、JLPT N1、托福，以及中国大陆托福的公开消息。核验通过的新日程自动进入匹配专业的日历，已公布截止日变更、资格收紧、停招和来源冲突交负责人确认。 |
| 每天 04:00 | 为当期准备栞的便笺和七个时段的问候。 |
| 每天 04:00–07:00 | 每本个人手帐盘点一次，按缺口补至十道。先挑本人没见过、经过盲审和材料核查的适配题，再为缺少的位置命题。 |
| 打开小黑板 | 未交卷的题会继续保留。下一题优先从所选科目的库存中取，库存用完后才现场生成。点标题旁的金色齿轮可以选科目、看余量。 |

支持 EJU 日语读解、EJU 文综和托福阅读。正式交卷后计入练习表现，答错的题会进入错题集。手帐考试日历收录已报名的场次，待选场次和报名窗口可在报名簿里查看。

## 源码与数据

| 位置 | 内容 |
| --- | --- |
| `public/` | 网页、插画、字体授权、学校名录和当届资料索引 |
| `practice_engine/` | 自适应命题、双审、判分与练习记录 |
| `cafe_stock.py`、`cafe_routine.py` | 个人题目库存、便笺、东京时钟和持久化任务队列 |
| `admissions/`、`2028入学季/` | 发布清单、核对规则，以及清单按摘要验证的两份全国原始交接包 |
| `worker/`、`app/` | 托管前端和轻量问候服务 |

原始招生核对结果保留来源和适用范围。学校尚未公布的 2028 日期继续显示为待公布。更多运行细节见 [AI 接入说明](AI接入.md)。

## 校验与离线版

```sh
python3 -B -m unittest discover -s tests -p 'test_*.py'
node --test tests/*.test.mjs
python3 make_offline.py 鼠尾草咖啡厅.html
```

JavaScript 测试使用 Node.js 22.13 或更新版本。自动测试通过模拟服务验证出题与故障恢复。生成的离线网页可用于查看手帐和样题，现场出题与定时补库由本机 Python 服务执行。

单独构建原有 Sites 前端时，先从 `.openai/hosting.example.json` 复制出本机的 `.openai/hosting.json`，再按项目的 `npm run install:ci` 和 `npm run build` 构建。连接既有托管项目时使用该项目自己的绑定。


## 留待后续讨论

- 完整手帐的导出、恢复与迁移，包括原有访客的题库、错题和做题历史。
