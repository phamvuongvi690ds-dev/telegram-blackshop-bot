# USDT Shop Bot

Bot Telegram bán hàng tự động bằng USDT ERC20.

## Có gì
- Khách xem sản phẩm, thêm giỏ hàng, checkout.
- Thanh toán USDT ERC20 vào ví admin.
- Bot chỉ giao key/tài khoản khi blockchain xác nhận thanh toán.
- Admin có menu `/admin`.
- Admin thêm sản phẩm, xóa/sửa bằng code/command mở rộng, nạp kho bằng `/add_stock`.
- Database SQLite lưu sản phẩm, kho, giỏ hàng, đơn hàng.

## Chạy
```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python bot.py
```

## Cấu hình
Sửa `config.py`:
- BOT_TOKEN
- ADMIN_ID
- MY_WALLET

## Admin
- `/admin` mở quản trị
- `/add_stock <product_id> <key hoặc user/pass>` nạp kho

Ví dụ account:
```bash
/add_stock 2 user01@example.com|pass123
```

## Thanh toán
Bot tạo số tiền có số lẻ theo mã đơn. Khách phải chuyển đúng số tiền USDT ERC20.

## VietQR tự động
Sửa `config.py`:
- `BANK_ID`: mã BIN ngân hàng
- `BANK_ACCOUNT`: số tài khoản
- `BANK_NAME`: tên chủ tài khoản
- `WEBHOOK_TOKEN`: mã bí mật webhook

Chạy webhook:
```bash
. .venv/bin/activate
python webhook.py
```

URL webhook để dán vào SePay/Casso:
```text
http://YOUR_SERVER_IP:8088/bank-webhook/huong_secret_123
```

Khi khách chuyển khoản với nội dung `DH<order_id>`, webhook xác nhận và bot tự giao key/tài khoản.
