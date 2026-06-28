# Việc cần làm sau (bảo mật)

Ghi lại ngày 2026-06-28. Đây là các việc dọn dẹp bảo mật sau khi dựng bot. Bot
vẫn chạy bình thường nếu chưa làm, nhưng nên làm sớm để an toàn.

---

## 1. 🔒 Revoke token Telegram (QUAN TRỌNG NHẤT)

### `/revoke` là gì, để làm gì?
`/revoke` là lệnh của **@BotFather** (bot quản lý bot trên Telegram). Nó **hủy
token cũ và cấp token mới** cho bot của bạn.

### Vì sao phải làm?
Trong lúc chat, bạn đã **dán token bot Telegram ra ngoài**:
`8830009494:AAGz...MLQU`. Token này = chìa khóa toàn quyền của bot. Ai có nó
đều có thể:
- Đọc mọi tin nhắn người ta gửi cho bot.
- **Gửi tin giả mạo** dưới danh nghĩa bot của bạn.
- Chiếm quyền điều khiển bot.

Token đã lộ ra ngoài thì coi như không còn bí mật → phải đổi cái mới.

### Cách làm (3 phút)
1. Mở Telegram, nhắn cho **@BotFather**.
2. Gõ `/revoke` → chọn đúng bot của bạn.
3. BotFather trả về **token mới** (dạng `8830009494:AAA...`). Copy lại.
4. Token **cũ** lập tức hết hiệu lực — không ai dùng được nữa.

### Sau khi có token mới, cập nhật 2 nơi
- **GitHub Secret** (để bot trên cloud dùng token mới):
  vào https://github.com/TranAnPhuc/FollowCommitGithub/settings/secrets/actions
  → bấm `TG_TOKEN` → **Update** → dán token mới.
- **File `.env`** (nếu còn test ở máy): sửa dòng `TG_TOKEN=` thành token mới.

> Nếu KHÔNG revoke: bot vẫn chạy, nhưng có rủi ro người khác (đã thấy token)
> nghịch phá bot của bạn.

---

## 2. 🗑️ Xóa "setup token" classic

### Đó là token gì?
Là token classic bạn tạo riêng để tôi dựng hạ tầng (tạo repo, push code, set
secrets). Tên: `followgithub-setup`, hết hạn sau 7 ngày.

### Vì sao xóa?
Nó có quyền mạnh (`repo`, `workflow`, `gist`). Việc dựng đã xong nên **không cần
nữa**. Token quyền cao còn sống = rủi ro thừa.

### Cách làm
Vào https://github.com/settings/tokens → tìm `followgithub-setup` → **Delete**.
(Nếu lười, nó cũng tự hết hạn sau 7 ngày — nhưng xóa luôn cho gọn.)

---

## 3. 📅 Gia hạn `GH_PAT` trước 2026-09-26

### Là gì?
Token GitHub (fine-grained) bot dùng để **đọc hoạt động** các repo. Đây là token
sống lâu dài, bot cần nó để chạy.

### Vì sao?
Nó **hết hạn ngày 2026-09-26**. Đến ngày đó nếu không gia hạn, bot sẽ báo lỗi
"PAT không hợp lệ" và **ngừng theo dõi**.

### Cách làm (gần tới hạn mới cần)
1. Tạo PAT mới (fine-grained) tại https://github.com/settings/tokens
   với quyền đọc: `repo` + `read:user` (hoặc fine-grained: Contents=Read,
   Metadata=Read trên các repo cần theo dõi).
2. Cập nhật GitHub Secret `GH_PAT` (như mục 1) bằng token mới.

---

## Tóm tắt nhanh

| # | Việc | Mức độ | Khi nào |
|---|------|--------|---------|
| 1 | `/revoke` token Telegram + update secret `TG_TOKEN` | 🔴 Cao | Càng sớm càng tốt |
| 2 | Xóa setup token classic `followgithub-setup` | 🟡 Vừa | Trong 7 ngày |
| 3 | Gia hạn `GH_PAT` | 🟢 Thấp | Trước 2026-09-26 |

Nơi đổi secret (chung cho mục 1 & 3):
https://github.com/TranAnPhuc/FollowCommitGithub/settings/secrets/actions
