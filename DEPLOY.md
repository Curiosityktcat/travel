# 部署（.12）

## 一次性

```bash
cd ~/travel
python3 -m venv .venv && .venv/bin/pip install -r server/requirements.txt gunicorn
npm install
npm run extract && npm run verify      # 从 source/ 的原 HTML 抽数据并自检
npm run build                          # 产出 dist/，Flask 托管的就是它
.venv/bin/python -m server.init_db
.venv/bin/python -m server.seed_from_json
.venv/bin/python -m server.create_users ~/travel-members.json   # 初始密码只打印一次
```

`~/travel/.env`（600，不进版本库）至少要有：

```
SECRET_KEY=...            # 缺了服务拒绝启动，不能用随机值（每次重启会踢掉所有人）
TRAVEL_MEDIA_ROOT=/home/huangxb/travel-media
CAPTCHA_URL=http://127.0.0.1:3060
LLM_GATEWAY_URL=http://127.0.0.1:8600
TRAVEL_ASR_MODEL=/home/huangxb/travel-asr/models
TRAVEL_ASR_PYTHON=/home/huangxb/travel-asr/.venv/bin/python
TRAVEL_PUBLIC_ORIGIN=https://travel.curiosityktcat.cn
TRAVEL_UGC_ORIGIN=https://ugc.curiosityktcat.cn
SMTP_HOST=smtpdm.aliyun.com
SMTP_PORT=465             # SSL，不是 STARTTLS
SMTP_USER=... SMTP_PASS=... SMTP_FROM=noreply@curiosityktcat.cn
```

## systemd

`/etc/systemd/system/travel.service`（副本见 `deploy/travel.service`）：
gunicorn 3 worker × 4 线程，绑 `0.0.0.0:1591`，`EnvironmentFile=` 指向上面那个 .env。

```bash
sudo systemctl daemon-reload && sudo systemctl enable --now travel
```

## cloudflared

两条 ingress 加进 `~/.cloudflared/config.yml`，**必须插在兜底
`- service: http_status:404` 之前**——ingress 按顺序匹配，放后面等于没加：

```yaml
  - hostname: travel.curiosityktcat.cn
    service: http://localhost:1591
  - hostname: ugc.curiosityktcat.cn
    service: http://localhost:1591
```

再加 DNS 并重启隧道（隧道名是 `pms`，服务名 `cloudflared-pms.service`，
这一条隧道承载着全部域名，重启会短暂影响 PMS 等站点）：

```bash
cloudflared tunnel route dns pms travel.curiosityktcat.cn
cloudflared tunnel route dns pms ugc.curiosityktcat.cn
sudo systemctl restart cloudflared-pms.service
```

**两个域名指向同一个进程，靠 Host 头分流**：`ugc.*` 上只有
`GET /ugc/<post_id>` 可用，其余一律 404，且该源不解析也不下发会话 cookie。
这是用户上传 HTML 的安全边界——跨源之后主站 cookie 送不过来，
上传的页面偷不到任何人的登录态。

## 日常改完代码

```bash
cd ~/travel && git pull
npm run build                    # 只改后端可跳过
sudo systemctl restart travel    # 只改前端也要重启？不用，dist 是按请求读盘
```

**注意**：改了后端 `.py` 必须 restart 才生效。判断有没有漏重启：

```bash
ps -o lstart= -p $(ss -ltnp | grep ':1591 ' | grep -oP 'pid=\K[0-9]+' | head -1)
stat -c %y server/app.py
```

进程比代码老就是没重启。
