# FollowGitHub — Telegram bot theo dõi thay đổi GitHub

Bot Telegram đẩy thông báo khi có **commit, branch/tag mới, repo mới, PR, issue,
release, star, fork** trên các repo bạn sở hữu **và repo bạn cộng tác** (kể cả
không phải chủ).

Cách hoạt động: poll [GitHub Events API](https://docs.github.com/en/rest/activity/events)
có xác thực (`/users/{you}/received_events` + `/events`) — đây là cách duy nhất
bắt được hoạt động trên repo bạn không có quyền gắn webhook.

## Giới hạn cần biết
- **Trễ ~5 phút** (GitHub Actions cron tối thiểu 5ph, hay trễ thêm).
- **Lệnh Telegram cũng trễ ~5ph** (không có process chạy liên tục).
- **Không thấy event private của người khác** — `received_events` chỉ trả event
  public của họ. Đây là giới hạn của GitHub.

## Cấu trúc
```
bot/
  config.py        # đọc env / .env
  errors.py        # các lỗi có tên
  github_client.py # poll Events API, xử lý rate-limit/401
  state.py         # lưu state qua Gist (Actions) hoặc file (local)
  events.py        # map event -> message
  formatter.py     # tiện ích HTML
  telegram.py      # sendMessage / getUpdates
  commands.py      # /status /mute /unmute /repos
  poll.py          # job poll
  digest.py        # job tóm tắt hằng ngày
.github/workflows/poll.yml + digest.yml
tests/             # 29 test
```

## Chạy thử local
```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt pytest
cp .env.example .env      # rồi điền TG_TOKEN, TG_CHAT_ID, GH_PAT
.venv/Scripts/python -m pytest -q     # chạy test
.venv/Scripts/python -m bot.poll      # chạy 1 lần (STATE_BACKEND=local)
```
Lần chạy đầu chỉ đặt mốc `last_seen_id`, không gửi lịch sử. Từ lần sau mới đẩy
event mới.

## Triển khai lên GitHub Actions (không cần server)

State (`state.local.json`) được lưu qua **`actions/cache`** — không cần Gist,
không phụ thuộc token nào để lưu state.

1. **Tạo bot** qua [@BotFather](https://t.me/BotFather) → lấy `TG_TOKEN`.
   Lấy `TG_CHAT_ID` qua [@userinfobot](https://t.me/userinfobot).
2. **Tạo 1 PAT** `GH_PAT` ở https://github.com/settings/tokens — scope
   `repo` + `read:user` (đọc events).
3. **Push repo này lên GitHub.**
4. Repo → **Settings → Secrets and variables → Actions** → thêm 4 secret:
   `TG_TOKEN`, `TG_CHAT_ID`, `GH_PAT`, `GH_USERNAME`.
5. Vào tab **Actions** → bật workflow → chạy tay `poll-github` để khởi tạo mốc.

## Lệnh Telegram

**Thông báo:** `/status` · `/settings` · `/test`

**Lọc theo repo:** `/mute owner/repo` · `/unmute owner/repo` · `/repos` ·
`/watch owner/repo` · `/unwatch owner/repo` · `/watchonly on|off`

**Lọc theo loại:** `/mute_type <loại>` · `/unmute_type <loại>` · `/types`
(loại: push, branch, tag, repo, delete, pr, issue, release, star, fork)

**Giờ yên lặng:** `/quiet 22 7` (yên lặng 22h→7h giờ VN, dồn vào digest) ·
`/quiet off`

**Tài khoản (multi-user):** `/setup <github_pat>` · `/unregister`

## Multi-user

Mặc định chỉ **owner** (`TG_CHAT_ID`) hoạt động. Muốn cho người khác dùng:
thêm secret `ALLOWED_CHAT_IDS` (danh sách chat_id, phân tách bằng dấu phẩy).
Mỗi người `/setup <github_pat của họ>` để nhận thông báo GitHub của chính họ —
ai cũng chỉ thấy hoạt động của mình.

> ⚠️ Bot lưu PAT của user trong state (actions/cache). Khuyến nghị: để repo
> **private**, mỗi người dùng PAT **chỉ-đọc** (fine-grained, read-only), và xóa
> tin nhắn chứa PAT sau khi /setup. Đặt `ALLOW_PUBLIC_SIGNUP=true` (không khuyến
> nghị) nếu muốn ai cũng tự đăng ký được.

## Bảo mật
- `.env` đã được gitignore — **không bao giờ commit token**.
- Trên Actions, mọi bí mật nằm trong repo Secrets.
- Nếu lỡ lộ token bot → @BotFather `/revoke` tạo token mới.
