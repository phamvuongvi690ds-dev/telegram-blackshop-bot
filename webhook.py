import asyncio
import re
import json
import logging
from flask import Flask, request, jsonify
from aiogram import Bot
from config import BOT_TOKEN, ADMIN_ID, WEBHOOK_TOKEN
import database as db

logging.basicConfig(level=logging.INFO)
app = Flask(__name__)
bot = Bot(token=BOT_TOKEN)

def extract_order_code(text):
    text = str(text or '').upper()
    # Tìm mã đơn dạng DH123
    m = re.search(r'DH\s*#?\s*(\d+)', text)
    return f"DH{m.group(1)}" if m else None

def extract_nap_id(text):
    text = str(text or '').upper()
    # Cách 1: Tìm theo cú pháp có dấu gạch ngang
    m = re.search(r'CHUYEN\s*KHOAN\s*-\s*(\d+)', text)
    if m: return int(m.group(1))
    # Cách 2: Tìm theo cú pháp viết liền (do SePay/Bank hay làm)
    m = re.search(r'CHUYEN\s*KHOAN\s*(\d+)', text)
    if m: return int(m.group(1))
    # Cách 3: Tìm số ID Telegram đứng một mình (dành cho các bank ghi nội dung tự do)
    # Tìm chuỗi số có độ dài từ 9-10 chữ số (format ID Telegram)
    ids = re.findall(r'(\d{9,10})', text)
    if ids: return int(ids[0])
    return None

async def deliver_order(order_id, user_id, amount_vnd, txid):
    async with Bot(token=BOT_TOKEN) as temp_bot:
        # Cần kiểm tra lại trạng thái để tránh giao hàng 2 lần
        order = db.get_order_by_code(order_id)
        if not order or order[5] == 'paid': return
        
        db.update_order_paid(order_id, txid)
        items = db.reserve_and_deliver(order_id)
        msg = f"🎉 **THANH TOÁN THÀNH CÔNG ĐƠN #{order_id}!**\n\n"
        if not items:
            msg += "⚠️ Kho hiện tại đã hết. Admin sẽ giao thủ công."
        else:
            msg += "🎁 Sản phẩm của bạn:\n"
            for name, ptype, data in items: msg += f"✅ {name}: `{data}`\n"
        
        try:
            await temp_bot.send_message(user_id, msg, parse_mode="Markdown")
        except Exception as e:
            logging.error(f"Failed to notify user {user_id}: {e}")
            
        await temp_bot.send_message(ADMIN_ID, f"💰 [SePay] Tự động giao đơn DH{order_id}: {amount_vnd:,} VND")

async def topup_balance(user_id, amount, txid):
    async with Bot(token=BOT_TOKEN) as temp_bot:
        db.update_balance(user_id, amount)
        msg = f"✅ **NẠP TIỀN THÀNH CÔNG!**\n\n💰 Đã cộng `{amount:,} VND` vào tài khoản của bạn."
        await temp_bot.send_message(user_id, msg, parse_mode="Markdown")
        await temp_bot.send_message(ADMIN_ID, f"🏦 [SePay] Khách {user_id} nạp {amount:,} VND (TX: {txid})")

@app.post('/bank-webhook/<token>')
def bank_webhook(token):
    if token != WEBHOOK_TOKEN: 
        return jsonify({'ok': False, 'error': 'Invalid Token'}), 403
        
    payload = request.get_json(silent=True) or {}
    logging.info('SEPAY_PAYLOAD: %s', json.dumps(payload, ensure_ascii=False))
    
    # SePay fields
    content = payload.get('content', '')
    amount = int(float(payload.get('amount') or payload.get('transferAmount') or 0))
    txid = payload.get('transaction_id') or payload.get('referenceCode') or payload.get('id') or 'bank_tx'
    t_type = (payload.get('transfer_type') or payload.get('transferType') or 'in').lower()

    # Chỉ xử lý tiền vào
    if t_type != 'in':
        return jsonify({'ok': True, 'msg': 'Ignore out transaction'})

    # 1. Ưu tiên luồng giao đơn DH trước, vì nội dung DH cũng có thể chứa ID Telegram
    code = extract_order_code(content)
    if code:
        order = db.get_order_by_code(code)
        if order and order[5] == 'paid': return jsonify({'ok': True, 'msg': 'Already paid'})
        if order and order[5] != 'pending': return jsonify({'ok': False, 'error': f'Order status {order[5]}'})
        if order and int(amount) == int(order[3]):
            try:
                asyncio.run(deliver_order(order[0], order[1], amount, txid))
                return jsonify({'ok': True, 'type': 'order'})
            except Exception as e:
                logging.error(f"Delivery Error: {e}")
                return jsonify({'ok': False, 'error': str(e)})
        if order:
            return jsonify({'ok': False, 'error': 'Amount mismatch'})

    # 2. Luồng nạp tiền thường: username chuyen khoan user_id
    uid = extract_nap_id(content)
    if uid:
        try:
            asyncio.run(topup_balance(uid, amount, txid))
            return jsonify({'ok': True, 'type': 'topup'})
        except Exception as e:
            logging.error(f"Topup Error: {e}")
            return jsonify({'ok': False, 'error': str(e)})

    logging.warning(f"No match for content: {content}")
    return jsonify({'ok': False, 'error': 'No matching NAP or DH code'})

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8088)
