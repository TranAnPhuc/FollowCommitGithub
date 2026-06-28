# PLAN: Telegram Bot theo dõi thay đổi GitHub

> Sinh bởi `/plan-ceo-review` — Mode: SELECTIVE EXPANSION
> Stack: **Python** · Hosting: **GitHub Actions cron** · Auth: **Personal Access Token (PAT)**

## 1. Mục tiêu

Một bot Telegram đẩy thông báo mọi hoạt động Git liên quan đến bạn vào một chat:
- Commit mới (push)
- Branch / tag mới
- Repo mới được tạo
- (mở rộng) Pull Request, Issues, Release, Star, Fork

Phủ **cả repo cá nhân lẫn repo bạn cộng tác nhưng không sở hữu** — đây là điểm
mấu chốt khiến ta dùng **polling Events API có xác thực** thay vì webhook
(webhook gắn per-repo và cần quyền admin bạn không có trên repo người khác).

## 2. Kiến trúc tổng thể

```
GitHub Actions (cron */5 * * * *)
  └─ job: poll
       1. Đọc state (last_seen_id) từ Gist
       2. GET /users/{me}/received_events?per_page=100   (Authorization: token PAT)
          GET /users/{me}/events?per_page=100
          - dùng ETag / If-None-Match để tiết kiệm rate limit
       3. Lọc event có id > last_seen_id  (sắp xếp tăng dần để gửi đúng thứ tự)
       4. Áp filter người dùng (muted repos) đọc từ Gist config
       5. Map + format từng event -> message
       6. Telegram sendMessage(chat_id) cho từng event mới
       7. Xử lý lệnh: getUpdates -> cập nhật muted repos / trả lời /status
       8. Ghi last_seen_id mới + config vào Gist

GitHub Actions (cron 0 13 * * *  ~20h VN)
  └─ job: digest
       - Đọc buffer event trong ngày (Gist) -> 1 message tóm tắt -> Telegram
```

### Vì sao Gist làm state store
- GitHub Actions không có ổ đĩa bền giữa các lần chạy.
- `actions/cache` có thể bị evict → mất state → gửi trùng hoặc bỏ sót.
- Gist riêng (secret) cập nhật qua `PATCH /gists/{id}` → bền, sạch, không làm bẩn repo.

## 3. Phạm vi v1 (đã chốt qua cherry-pick)

| # | Hạng mục | Trạng thái |
|---|----------|-----------|
| Core | Poll received_events + events, diff theo last_seen_id, gửi Telegram | IN SCOPE |
| Core | Map PushEvent / CreateEvent (branch,tag,repo) / DeleteEvent | IN SCOPE |
| Core | Lưu/đọc state qua Gist | IN SCOPE |
| Core | Xử lý lỗi có tên + backoff rate-limit + dedup | IN SCOPE |
| E1 | Rich formatting + link clickable (repo, author, commit, branch) | IN SCOPE |
| E2 | Telegram commands: /start /status /repos /mute <repo> /unmute <repo> | IN SCOPE (trễ ~5ph) |
| E3 | Thêm loại event: PullRequest, Issues, Release, Star, Fork | IN SCOPE |
| E4 | Daily digest (workflow cron riêng) | IN SCOPE |

### NOT in scope (ghi vào TODOS để sau)
- Multi-user (mỗi người PAT riêng) — v1 chỉ phục vụ 1 người.
- Real-time webhook (<1s) — cần server public, để sau nếu cần.
- DB ngoài / dashboard web.

## 4. Loại event → message (mapping)

| GitHub event | Điều kiện | Nội dung message |
|--------------|-----------|------------------|
| PushEvent | luôn | repo, branch, N commit, list message rút gọn + link |
| CreateEvent | ref_type=branch/tag | "🌿 branch mới `x` trong repo" + link |
| CreateEvent | ref_type=repository | "📦 repo mới `owner/name`" + link |
| DeleteEvent | ref_type=branch | "🗑️ xóa branch `x`" |
| PullRequestEvent | action=opened/closed/merged | tiêu đề PR, người, trạng thái + link |
| IssuesEvent | action=opened/closed | tiêu đề issue + link |
| ReleaseEvent | action=published | tag, tên release + link |
| WatchEvent | action=started | "⭐ ai đó star repo" |
| ForkEvent | luôn | "🍴 ai đó fork repo" |

## 5. Bản đồ lỗi (error map) — không có lỗi im lặng

| Lỗi | Trigger | Bắt ở đâu | Người dùng thấy gì |
|-----|---------|-----------|--------------------|
| `401 Unauthorized` | PAT hết hạn/sai | poll job | Telegram: "⚠️ PAT GitHub không hợp lệ, hãy cập nhật secret" + job fail |
| `403 / 429 rate limit` | quá quota | poll job | Đọc header `X-RateLimit-Reset`, bỏ qua lần này, log; KHÔNG crash |
| `304 Not Modified` | ETag khớp | poll job | Không có event mới → thoát êm |
| Network timeout | GitHub/Telegram chậm | requests timeout=15s | Retry 3 lần (backoff 2/4/8s), rồi log + thoát |
| Gist đọc/ghi fail | Gist lỗi | state layer | Job fail rõ ràng (không ghi đè state hỏng) + thông báo Telegram |
| Telegram `400/429` | message lỗi/flood | send layer | Backoff theo `retry_after`; message lỗi format → log, không chặn cái khác |
| Empty events (`[]`) | tài khoản im | poll job | Thoát êm, cập nhật timestamp |

> Quy tắc: **không** dùng `except Exception:` trống. Mỗi except nêu rõ loại và hành vi.

## 6. Shadow paths (cho mỗi luồng dữ liệu)

Với mỗi event xử lý, trace 4 đường:
1. **Happy:** event hợp lệ, repo không bị mute → gửi.
2. **Nil/thiếu field:** payload thiếu `commits`/`ref` → dùng `.get()` + giá trị mặc định, không KeyError.
3. **Empty:** danh sách events rỗng → cập nhật state, thoát.
4. **Upstream error:** API trả lỗi → error map ở §5, KHÔNG ghi last_seen_id.

## 7. Cấu trúc code (Python)

```
followgithub/
├─ .github/workflows/
│   ├─ poll.yml          # cron */5, chạy python -m bot.poll
│   └─ digest.yml        # cron daily, chạy python -m bot.digest
├─ bot/
│   ├─ __init__.py
│   ├─ config.py         # đọc env: GH_PAT, TG_TOKEN, TG_CHAT_ID, GIST_ID, GIST_TOKEN
│   ├─ github_client.py  # poll events, ETag, rate-limit handling
│   ├─ state.py          # đọc/ghi Gist (last_seen_id, muted_repos, digest_buffer)
│   ├─ formatter.py      # event -> markdown message (E1 rich formatting)
│   ├─ events.py         # map từng loại event (E3)
│   ├─ telegram.py       # sendMessage, getUpdates (E2 commands)
│   ├─ commands.py       # xử lý /status /mute /unmute /repos
│   ├─ poll.py           # entrypoint job poll
│   └─ digest.py         # entrypoint job digest (E4)
├─ tests/
│   ├─ test_events.py        # map mọi loại event + payload thiếu field
│   ├─ test_formatter.py     # format + escape markdown
│   ├─ test_state.py         # diff theo last_seen_id, dedup
│   ├─ test_commands.py      # parse /mute, /unmute
│   └─ test_github_client.py # rate-limit, 304, 401 (mock requests)
├─ requirements.txt    # requests
└─ README.md
```

> Lưu ý: với cron-only, **không** dùng `python-telegram-bot` (nó giả định long-running).
> Gọi Telegram Bot API trực tiếp bằng `requests` cho `sendMessage` + `getUpdates`.

## 8. Secrets cần cấu hình (GitHub repo → Settings → Secrets)

| Secret | Mục đích |
|--------|----------|
| `GH_PAT` | PAT (scope: `repo`, `read:user`) đọc events repo riêng + cộng tác |
| `GIST_TOKEN` | PAT (scope: `gist`) để đọc/ghi state Gist |
| `GIST_ID` | id của Gist secret chứa state |
| `TG_TOKEN` | token bot Telegram (từ @BotFather) |
| `TG_CHAT_ID` | chat id nhận thông báo |

## 9. Quan sát được (observability)

- Mỗi run in log: số event quét, số gửi, rate-limit còn lại, last_seen_id cũ→mới.
- Job fail (exit code ≠ 0) khi PAT/Gist lỗi → GitHub Actions hiện đỏ + (tùy chọn)
  Actions gửi email.
- Đếm event đã gửi ghi vào digest_buffer để đối chiếu cuối ngày.

## 10. Các quyết định còn mở (cần bạn xác nhận khi build)

1. **Giới hạn cron 5 phút:** GitHub Actions cron tối thiểu 5ph và hay trễ 5-15ph
   lúc cao điểm. Nếu cần nhanh hơn → phải đổi sang process long-running (TODOS).
2. **Repo private của người khác:** `received_events` chỉ trả event **public**
   của họ; event private bạn chỉ thấy nếu chính bạn là actor. Đây là giới hạn
   GitHub, không vượt qua bằng polling được — cần webhook + chủ repo cài app.
3. **Thứ tự gửi:** Events API trả mới→cũ; phải đảo ngược trước khi gửi để đúng
   thứ tự thời gian.

## 11. Roadmap build (CC compress)

| Bước | Việc | Human / CC |
|------|------|-----------|
| 1 | Scaffold + config + github_client (poll, ETag, rate-limit) | ~3h / ~20ph |
| 2 | state.py (Gist) + diff/dedup theo last_seen_id | ~2h / ~15ph |
| 3 | events.py + formatter.py (E1, E3) + tests | ~4h / ~25ph |
| 4 | telegram.py + commands.py (E2) + tests | ~4h / ~25ph |
| 5 | poll.yml workflow + secrets + chạy thử end-to-end | ~2h / ~20ph |
| 6 | digest.py + digest.yml (E4) + tests | ~3h / ~20ph |
| 7 | README + hướng dẫn setup PAT/Gist/BotFather | ~1h / ~10ph |

## TODOS (deferred)
- [ ] Multi-user (mỗi người PAT riêng, lưu theo chat_id)
- [ ] Real-time webhook mode (cần server public)
- [ ] Filter nâng cao: theo loại event, theo branch
- [ ] Chuyển sang long-running nếu cần độ trễ <5ph
