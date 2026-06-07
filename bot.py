import asyncio
import logging
import time
import io
import os
from urllib.parse import quote
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import FSInputFile

from config import BOT_TOKEN, ADMIN_ID, SHOP_NAME, MY_WALLET
import database as db
from blockchain import check_payment
from strings import LANGS

logging.basicConfig(level=logging.INFO)
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# --- UTILS ---
def T(uid, key):
    lang = db.get_lang(uid)
    return LANGS.get(lang, LANGS['vi']).get(key, LANGS['vi'].get(key, key))

# --- STATES ---
class AdminStates(StatesGroup):
    add_cat = State()
    add_cat_parent = State()
    add_product_cat = State()
    add_product_name = State()
    add_product_price_usdt = State()
    add_product_price_vnd = State()
    add_stock_id = State()
    add_stock_data = State()
    deposit_amount = State()

# --- KEYBOARDS ---
def start_kb(uid):
    kb = InlineKeyboardBuilder()
    # Bố cục gọn: 3-3-1
    kb.button(text=T(uid, 'products_btn'), callback_data="user_categories")
    kb.button(text=T(uid, 'cart_btn'), callback_data="user_cart")
    kb.button(text=T(uid, 'deposit_btn'), callback_data="user_deposit")
    
    kb.button(text=T(uid, 'account_btn'), callback_data="user_account")
    kb.button(text=T(uid, 'history_btn'), callback_data="user_orders_hist")
    kb.button(text=T(uid, 'support_btn'), url="https://t.me/tonytony2711")
    
    kb.button(text=T(uid, 'lang_btn'), callback_data="user_lang")
    kb.adjust(3, 3, 1)
    return kb.as_markup()

def admin_kb():
    kb = InlineKeyboardBuilder()
    kb.button(text="📁 THÊM DANH MỤC", callback_data="admin_add_cat_0")
    kb.button(text="🎁 THÊM SẢN PHẨM", callback_data="admin_add_prod_select_cat")
    kb.button(text="📦 NẠP KHO (KEY/ACC)", callback_data="admin_add_stock")
    kb.button(text="📊 DOANH THU & BÁO CÁO", callback_data="admin_stats")
    kb.button(text="📜 LỊCH SỬ ĐƠN", callback_data="admin_orders_list")
    kb.button(text="📢 THÔNG BÁO HÀNG MỚI", callback_data="admin_broadcast_stock")
    kb.button(text="🗑 XÓA MỤC", callback_data="admin_delete_start")
    kb.button(text="🏠 GIAO DIỆN KHÁCH", callback_data="user_home")
    kb.adjust(1)
    return kb.as_markup()

# --- USER HANDLERS ---
@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    user = db.get_user(message.from_user.id, message.from_user.username)
    txt = T(message.from_user.id, 'welcome').format(shop=SHOP_NAME, uid=user[0], bal=int(user[2]))
    await message.answer(txt, reply_markup=start_kb(message.from_user.id), parse_mode="Markdown")

@dp.callback_query(F.data == "user_home")
async def user_home(call: types.CallbackQuery):
    user = db.get_user(call.from_user.id)
    txt = T(call.from_user.id, 'welcome').format(shop=SHOP_NAME, uid=user[0], bal=int(user[2]))
    try:
        await call.message.edit_text(txt, reply_markup=start_kb(call.from_user.id), parse_mode="Markdown")
    except:
        await call.message.answer(txt, reply_markup=start_kb(call.from_user.id), parse_mode="Markdown")

@dp.callback_query(F.data == "user_categories")
async def user_categories(call: types.CallbackQuery):
    cats = db.list_categories(parent_id=0)
    kb = InlineKeyboardBuilder()
    for c in cats:
        kb.button(text=f"📁 {c[1].upper()}", callback_data=f"cat_{c[0]}")
    kb.button(text="⬅️ QUAY LẠI", callback_data="user_home")
    kb.adjust(1)
    try:
        await call.message.edit_text("🔥 **DANH MỤC SẢN PHẨM**\n\nVui lòng chọn loại hàng:", reply_markup=kb.as_markup(), parse_mode="Markdown")
    except:
        await call.message.answer("🔥 **DANH MỤC SẢN PHẨM**\n\nVui lòng chọn loại hàng:", reply_markup=kb.as_markup(), parse_mode="Markdown")

@dp.callback_query(F.data.startswith("cat_"))
async def show_category(call: types.CallbackQuery):
    cid = int(call.data.split("_")[1])
    cat = db.get_category(cid)
    
    # Kiểm tra xem có danh mục con không
    sub_cats = db.list_categories(parent_id=cid)
    kb = InlineKeyboardBuilder()
    
    if sub_cats:
        for sc in sub_cats:
            kb.button(text=f"📂 {sc[1]}", callback_data=f"cat_{sc[0]}")
        # THÊM: Hiện sản phẩm của danh mục cha này nếu có
        prods = db.list_products_by_cat(cid)
        for p in prods:
            stock = db.stock_count(p[0])
            status = "🟢" if stock > 0 else "🔴"
            kb.button(text=f"{status} {p[1]} - {int(p[3]):,}đ", callback_data=f"prod_{p[0]}")
        kb.button(text=T(call.from_user.id, 'back_btn'), callback_data="user_home")
        kb.adjust(1)
        await call.message.edit_text(f"📂 **DANH MỤC: {cat[1]}**\n\nVui lòng chọn thư mục con:", reply_markup=kb.as_markup(), parse_mode="Markdown")
    else:
        # Nếu không có danh mục con, hiển thị sản phẩm
        prods = db.list_products_by_cat(cid)
        for p in prods:
            stock = db.stock_count(p[0])
            status = "🟢" if stock > 0 else "🔴"
            kb.button(text=f"{status} {p[1]} - {int(p[3]):,}đ", callback_data=f"prod_{p[0]}")
        
        # Nút quay lại (nếu có cha thì về cha, ko thì về home)
        back_data = f"cat_{cat[2]}" if cat[2] != 0 else "user_home"
        kb.button(text=T(call.from_user.id, 'back_btn'), callback_data=back_data)
        kb.adjust(1)
        await call.message.edit_text(f"🎁 **SẢN PHẨM: {cat[1]}**\n\nChọn mặt hàng bạn cần:", reply_markup=kb.as_markup(), parse_mode="Markdown")

@dp.callback_query(F.data.startswith("prod_"))
async def show_product(call: types.CallbackQuery):
    pid = int(call.data.split("_")[1])
    p = db.get_product(pid); stock = db.stock_count(pid)
    kb = InlineKeyboardBuilder()
    if stock > 0:
        kb.button(text=T(call.from_user.id, 'buy_btn'), callback_data=f"buy_{pid}")
    kb.button(text=T(call.from_user.id, 'back_btn'), callback_data=f"cat_{p[6]}")
    kb.adjust(1)
    txt = f"🎁 **{p[1]}**\n\n💵 Giá: `{int(p[3]):,} VND`\n💎 USDT: `{p[2]} USDT`\n📦 Kho còn: `{stock}`\n\n📝 {p[5] or 'Sản phẩm giao tự động.'}"
    await call.message.edit_text(txt, reply_markup=kb.as_markup(), parse_mode="Markdown")

@dp.callback_query(F.data.startswith("buy_"))
async def buy_product(call: types.CallbackQuery):
    pid = int(call.data.split("_")[1])
    p = db.get_product(pid); stock = db.stock_count(pid)
    if stock < 1: return await call.answer(T(call.from_user.id, 'stock_out'), show_alert=True)
    
    kb = InlineKeyboardBuilder()
    kb.button(text=T(call.from_user.id, 'bal_btn'), callback_data=f"checkout_balance_{pid}")
    kb.button(text=T(call.from_user.id, 'vietqr_btn'), callback_data=f"checkout_vietqr_{pid}")
    kb.button(text=T(call.from_user.id, 'usdt_btn'), callback_data=f"checkout_usdt_{pid}")
    kb.button(text=T(call.from_user.id, 'back_btn'), callback_data=f"prod_{pid}")
    kb.adjust(1)
    
    title = T(call.from_user.id, 'checkout_title').format(name=p[1])
    await call.message.edit_text(title, reply_markup=kb.as_markup(), parse_mode="Markdown")

@dp.callback_query(F.data.startswith("checkout_balance_"))
async def checkout_balance(call: types.CallbackQuery):
    pid = int(call.data.split("_")[2])
    user = db.get_user(call.from_user.id); p = db.get_product(pid)
    if user[2] < p[3]: return await call.answer(T(call.from_user.id, 'low_bal'), show_alert=True)
    oid = db.create_order_balance(call.from_user.id, pid, 1, p[2], p[3])
    items = db.reserve_and_deliver(oid)
    txt = f"🎉 **MUA THÀNH CÔNG ĐƠN #{oid}!**\n\n🎁 Sản phẩm:\n"
    for name, ptype, data in items: txt += f"✅ {name}: `{data}`\n"
    await call.message.answer(txt, parse_mode="Markdown"); await call.answer(); await user_home(call)

@dp.callback_query(F.data.startswith("checkout_vietqr_"))
async def checkout_vietqr(call: types.CallbackQuery):
    pid = int(call.data.split("_")[2])
    oid, amount_vnd = db.create_order_product(call.from_user.id, pid, 'VIETQR')
    from config import BANK_ID, BANK_ACCOUNT, BANK_NAME
    
    username = call.from_user.username or str(call.from_user.id)
    note = f"{username} chuyen khoan DH{oid}"
    qr_note = note.replace(' ', '%20')
    qr_url = f"https://img.vietqr.io/image/{BANK_ID}-{BANK_ACCOUNT}-compact2.png?amount={amount_vnd}&addInfo={qr_note}&accountName={BANK_NAME}"
    
    cap = f"🏦 **THANH TOÁN VIETQR: DH{oid}**\n\n"
    cap += f"💵 Số tiền: `{amount_vnd:,} VND`\n"
    cap += f"📝 Nội dung: `{note}`\n\n"
    cap += "🤖 Hệ thống sẽ tự động xác nhận và giao hàng sau khi nhận thanh toán.\n"
    cap += "⏳ Đơn hàng sẽ tự hủy sau 5 phút nếu chưa thanh toán."
    await call.message.answer_photo(qr_url, caption=cap, parse_mode="Markdown")
    await call.answer()

@dp.callback_query(F.data.startswith("checkout_usdt_"))
async def checkout_usdt(call: types.CallbackQuery):
    pid = int(call.data.split("_")[2])
    oid, amount_usdt = db.create_order_product(call.from_user.id, pid, 'USDT')
    txt = f"🪙 **THANH TOÁN USDT: DH{oid}**\n\n"
    txt += f"💵 Số tiền: `{amount_usdt}` USDT\n🌐 Mạng: `Ethereum ERC20`\n📥 Ví nhận:\n`{MY_WALLET}`\n\n"
    txt += "⚠️ Chuyển đúng số lẻ để bot tự giao hàng."
    await call.message.answer(txt, parse_mode="Markdown"); await call.answer()

@dp.callback_query(F.data == "user_deposit")
async def user_deposit(call: types.CallbackQuery):
    kb = InlineKeyboardBuilder()
    kb.button(text="🏦 Nạp VietQR", callback_data="deposit_vietqr")
    kb.button(text="🪙 Nạp USDT ERC20", callback_data="deposit_usdt")
    kb.button(text=T(call.from_user.id, 'back_btn'), callback_data="user_home")
    kb.adjust(1)
    await call.message.edit_text(T(call.from_user.id, 'deposit_title'), reply_markup=kb.as_markup(), parse_mode="Markdown")
    await call.answer()

@dp.callback_query(F.data == "deposit_vietqr")
async def deposit_vietqr(call: types.CallbackQuery, state: FSMContext):
    await call.message.answer("🏦 **NẠP TIỀN BẰNG VIETQR**\n\n💰 Vui lòng nhập số tiền muốn nạp.\n\n⚠️ Tối thiểu: `20,000 VNĐ`\n\nVí dụ: `50000`", parse_mode="Markdown")
    await state.set_state(AdminStates.deposit_amount)
    await call.answer()

@dp.message(AdminStates.deposit_amount)
async def process_deposit_amount(message: types.Message, state: FSMContext):
    from config import BANK_ID, BANK_ACCOUNT, BANK_NAME
    try:
        amount_str = message.text.replace(',', '').replace('.', '').replace('VND', '').replace('đ', '').strip()
        amount = int(amount_str)
    except:
        return await message.answer("❌ Số tiền không hợp lệ. Ví dụ: `50000`", parse_mode="Markdown")
    
    if amount < 20000:
        return await message.answer("❌ Số tiền nạp tối thiểu là `20,000 VNĐ`.", parse_mode="Markdown")

    bank_name_display = "MBBANK" if BANK_ID == "970422" else "Ngân hàng"
    username = message.from_user.username or str(message.from_user.id)
    note = f"{username} chuyen khoan {message.from_user.id}"
    txt = f"🏦 **NẠP TIỀN BẰNG VIETQR**\n\n"
    txt += f"💰 Số tiền: `{amount:,} VNĐ`\n"
    txt += f"🏦 Ngân hàng: `{bank_name_display}`\n"
    txt += f"👤 Chủ TK: `{BANK_NAME}`\n"
    txt += f"🔢 Số TK: `{BANK_ACCOUNT}`\n"
    txt += f"📝 Nội dung: `{note}`\n\n"
    txt += "Hệ thống sẽ tự động cộng tiền sau khi nhận được thanh toán."
    
    # Encode đúng URL vì dấu '-' và khoảng trắng trong nội dung CK có thể làm VietQR trả HTML thay vì ảnh.
    qr_note = quote(note)
    qr_name = quote(BANK_NAME)
    qr_url = f"https://img.vietqr.io/image/{BANK_ID}-{BANK_ACCOUNT}-compact2.png?amount={amount}&addInfo={qr_note}&accountName={qr_name}"
    
    try:
        await message.answer_photo(qr_url, caption=txt, parse_mode="Markdown")
    except Exception as e:
        logging.error(f"Error sending QR: {e} | URL={qr_url}")
        await message.answer(f"❌ Không thể tạo mã QR tự động. Vui lòng nạp thủ công theo thông tin:\n\n{txt}\n\nLink QR: {qr_url}", parse_mode="Markdown")
    await state.clear()

@dp.callback_query(F.data == "deposit_usdt")
async def deposit_usdt(call: types.CallbackQuery):
    await call.message.answer(f"🪙 **NẠP USDT ERC20**\n\nVí nhận: `{MY_WALLET}`\nNội dung: `NAP {call.from_user.id}`", parse_mode="Markdown")
    await call.answer()

@dp.callback_query(F.data == "user_account")
async def user_account(call: types.CallbackQuery):
    user = db.get_user(call.from_user.id)
    txt = f"👤 **TÀI KHOẢN**\n\n🆔 ID: `{user[0]}`\n💰 Số dư: `{int(user[2]):,} VND`\n🛍 Đã chi tiêu: `{int(user[3]):,} VND`"
    kb = InlineKeyboardBuilder()
    kb.button(text=T(call.from_user.id, 'back_btn'), callback_data="user_home")
    await call.message.edit_text(txt, reply_markup=kb.as_markup(), parse_mode="Markdown")

@dp.callback_query(F.data == "user_lang")
async def user_lang(call: types.CallbackQuery):
    kb = InlineKeyboardBuilder()
    kb.button(text="🇻🇳 TIẾNG VIỆT", callback_data="setlang_vi")
    kb.button(text="🇺🇸 ENGLISH", callback_data="setlang_en")
    kb.button(text="⬅️ BACK", callback_data="user_home")
    kb.adjust(1)
    await call.message.edit_text("🌐 **CHỌN NGÔN NGỮ / SELECT LANGUAGE**", reply_markup=kb.as_markup(), parse_mode="Markdown")

@dp.callback_query(F.data.startswith("setlang_"))
async def set_user_lang(call: types.CallbackQuery):
    lang = call.data.split("_")[1]
    db.set_lang(call.from_user.id, lang)
    await call.answer("✅ Language changed!")
    await user_home(call)

# --- ADMIN HANDLERS ---
@dp.message(Command("admin"), F.from_user.id == ADMIN_ID)
@dp.message(F.text == "/", F.from_user.id == ADMIN_ID)
async def admin_start(message: types.Message):
    await message.answer("🛠 **BẢNG ĐIỀU KHIỂN QUẢN TRỊ**", reply_markup=admin_kb())

@dp.callback_query(F.data.startswith("admin_add_cat_"), F.from_user.id == ADMIN_ID)
async def admin_add_cat_start(call: types.CallbackQuery, state: FSMContext):
    parent_id = int(call.data.split("_")[3])
    await state.update_data(parent_id=parent_id)
    await call.message.answer(f"Nhập tên danh mục {'mới' if parent_id==0 else 'con'}:")
    await state.set_state(AdminStates.add_cat)
    await call.answer()

@dp.message(AdminStates.add_cat, F.from_user.id == ADMIN_ID)
async def admin_add_cat_finish(message: types.Message, state: FSMContext):
    data = await state.get_data()
    db.add_category(message.text, data['parent_id'])
    await message.answer(f"✅ Đã thêm danh mục: {message.text}")
    await state.clear()
    await admin_start(message)

@dp.callback_query(F.data == "admin_add_prod_select_cat", F.from_user.id == ADMIN_ID)
async def admin_add_prod_step1(call: types.CallbackQuery):
    # Chọn danh mục cha
    cats = db.list_categories(parent_id=0)
    kb = InlineKeyboardBuilder()
    for c in cats: kb.button(text=c[1], callback_data=f"admin_selcat_{c[0]}")
    kb.adjust(1)
    await call.message.edit_text("Chọn Danh Mục Cha cho sản phẩm:", reply_markup=kb.as_markup())

@dp.callback_query(F.data.startswith("admin_selcat_"), F.from_user.id == ADMIN_ID)
async def admin_add_prod_step2(call: types.CallbackQuery, state: FSMContext):
    cid = int(call.data.split("_")[2])
    subcats = db.list_categories(parent_id=cid)
    kb = InlineKeyboardBuilder()
    if subcats:
        for sc in subcats: kb.button(text=sc[1], callback_data=f"admin_selcat_{sc[0]}")
        kb.button(text="➕ Thêm danh mục con tại đây", callback_data=f"admin_add_cat_{cid}")
        kb.adjust(1)
        await call.message.edit_text("Chọn Danh Mục Con:", reply_markup=kb.as_markup())
    else:
        await state.update_data(cat_id=cid)
        await call.message.answer("Nhập Tên Sản Phẩm:")
        await state.set_state(AdminStates.add_product_name)

@dp.message(AdminStates.add_product_name, F.from_user.id == ADMIN_ID)
async def admin_add_prod_name(message: types.Message, state: FSMContext):
    await state.update_data(name=message.text)
    await message.answer("Nhập Giá USDT:")
    await state.set_state(AdminStates.add_product_price_usdt)

@dp.message(AdminStates.add_product_price_usdt, F.from_user.id == ADMIN_ID)
async def admin_add_prod_usdt(message: types.Message, state: FSMContext):
    await state.update_data(p_usdt=float(message.text))
    await message.answer("Nhập Giá VND:")
    await state.set_state(AdminStates.add_product_price_vnd)

@dp.message(AdminStates.add_product_price_vnd, F.from_user.id == ADMIN_ID)
async def admin_add_prod_vnd(message: types.Message, state: FSMContext):
    await state.update_data(p_vnd=int(message.text))
    d = await state.get_data()
    # Mặc định ptype='key' và desc=''
    pid = db.add_product(d['name'], d['p_usdt'], d['p_vnd'], 'key', '', d['cat_id'])
    await message.answer(f"✅ Đã thêm sản phẩm: {d['name']}")
    await state.clear()
    await admin_start(message)
    
    # THÊM: Hỏi xem có muốn thông báo khách không
    kb = InlineKeyboardBuilder()
    kb.button(text="📢 THÔNG BÁO KHÁCH", callback_data=f"admin_broadcast_now_{pid}")
    kb.button(text="❌ KHÔNG CẦN", callback_data="admin_home")
    kb.adjust(1)
    await message.answer(f"🔔 Bạn có muốn gửi thông báo hàng về cho toàn bộ khách hàng không?", reply_markup=kb.as_markup())

@dp.callback_query(F.data == "admin_add_stock", F.from_user.id == ADMIN_ID)
async def admin_stock_s1(call: types.CallbackQuery):
    prods = db.list_all_products()
    txt = "Chọn sản phẩm để nạp kho:\n"
    kb = InlineKeyboardBuilder()
    for p in prods:
        kb.button(text=f"ID {p[0]}: {p[1]}", callback_data=f"admin_napkho_{p[0]}")
    kb.adjust(1)
    await call.message.edit_text(txt, reply_markup=kb.as_markup())

@dp.callback_query(F.data.startswith("admin_napkho_"), F.from_user.id == ADMIN_ID)
async def admin_stock_s2(call: types.CallbackQuery, state: FSMContext):
    pid = int(call.data.split("_")[2])
    await state.update_data(pid=pid)
    await call.message.answer("Nhập nội dung Key/Acc (mỗi dòng 1 cái hoặc 1 nội dung):")
    await state.set_state(AdminStates.add_stock_data)

@dp.message(AdminStates.add_stock_data, F.from_user.id == ADMIN_ID)
async def admin_stock_s3(message: types.Message, state: FSMContext):
    d = await state.get_data()
    lines = message.text.split('\n')
    for line in lines:
        if line.strip(): db.add_stock(d['pid'], line.strip())
    await message.answer(f"✅ Đã nạp {len(lines)} mục vào kho ID {d['pid']}")
    await state.clear()
    await admin_start(message)

@dp.callback_query(F.data == "admin_stats", F.from_user.id == ADMIN_ID)
async def admin_stats_view(call: types.CallbackQuery):
    rev, orders, users = db.get_stats()
    txt = f"📊 **THỐNG KÊ**\n\n💰 Doanh thu: `{int(rev):,} VND`\n📦 Đơn hàng: `{orders}`\n👤 Khách: `{users}`"
    kb = InlineKeyboardBuilder()
    kb.button(text="📥 Tải báo cáo CSV", callback_data="admin_csv")
    kb.button(text="⬅️ Quay lại", callback_data="admin_home")
    await call.message.answer(txt, reply_markup=kb.as_markup(), parse_mode="Markdown")

@dp.callback_query(F.data == "admin_csv", F.from_user.id == ADMIN_ID)
async def admin_csv(call: types.CallbackQuery):
    csv_data = db.export_revenue_csv()
    f = types.BufferedInputFile(csv_data.encode('utf-8-sig'), filename="report.csv")
    await call.message.answer_document(f, caption="Báo cáo doanh thu")

@dp.message(Command("paid"), F.from_user.id == ADMIN_ID)
async def admin_paid_cmd(message: types.Message):
    try:
        code = message.text.split()[1]
        order = db.get_order_by_code(code)
        db.update_order_paid(order[0], 'manual')
        items = db.reserve_and_deliver(order[0])
        await bot.send_message(order[1], f"✅ Đơn #{order[0]} đã duyệt. Sản phẩm: {items}")
        await message.answer("✅ Đã duyệt")
    except: await message.answer("Lỗi. HD: /paid 123")

@dp.callback_query(F.data.startswith("admin_approve_"), F.from_user.id == ADMIN_ID)
async def admin_approve_btn(call: types.CallbackQuery):
    oid = int(call.data.split("_")[2])
    db.update_order_paid(oid, 'admin-btn')
    items = db.reserve_and_deliver(oid)
    order = db.get_order_by_code(oid)
    txt = f"🎉 **THANH TOÁN THÀNH CÔNG ĐƠN #{oid}!**\n\n🎁 Sản phẩm:\n"
    for name, ptype, data in items: txt += f"✅ {name}: `{data}`\n"
    await bot.send_message(order[1], txt, parse_mode="Markdown")
    await call.message.edit_text(f"✅ Đã duyệt đơn DH{oid}")

# --- TASKS ---
async def notify_admin_order(order_id, user_id, amount_text, method):
    kb = InlineKeyboardBuilder()
    kb.button(text="✅ Duyệt đơn", callback_data=f"admin_approve_{order_id}")
    await bot.send_message(ADMIN_ID, f"🛎 ĐƠN MỚI DH{order_id}\nKhách: {user_id}\nTiền: {amount_text}\nPTTT: {method}", reply_markup=kb.as_markup())

async def auto_check_task():
    while True:
        try:
            # Tự động hủy đơn quá 5 phút
            cancelled = db.cancel_stale_orders(5)
            for oid, uid in cancelled:
                try: await bot.send_message(uid, f"❌ Đơn hàng #DH{oid} đã bị hủy do quá thời gian thanh toán (5 phút).")
                except: pass

            for order in db.get_pending_orders():
                tx = check_payment(order[2])
                if tx:
                    db.update_order_paid(order[0], tx)
                    items = db.reserve_and_deliver(order[0])
                    txt = f"🎉 THANH TOÁN USDT THÀNH CÔNG ĐƠN #{order[0]}\n\n"
                    for n, t, d in items: txt += f"✅ {n}: `{d}`\n"
                    await bot.send_message(order[1], txt, parse_mode="Markdown")
                    await bot.send_message(ADMIN_ID, f"💰 Đã nhận {order[2]} USDT cho DH{order[0]}")
            for oid, user_id, amount, created_at in db.get_stale_vietqr_orders(120):
                await notify_admin_order(oid, user_id, f"{amount:,} VND", "VietQR (Chờ lâu)")
                db.mark_admin_notified(oid)
        except: pass
        await asyncio.sleep(30)

@dp.callback_query(F.data.startswith("admin_broadcast_now_"), F.from_user.id == ADMIN_ID)
async def admin_broadcast_now(call: types.CallbackQuery):
    pid = int(call.data.split("_")[3])
    p = db.get_product_simple(pid)
    uids = db.list_all_users()
    count = 0
    txt = f"🔔 **THÔNG BÁO HÀNG VỀ!**\n\n🎁 Sản phẩm: **{p[1]}**\n📦 Hiện đã có thêm hàng trong kho.\n\n🛒 Mời anh em vào đặt hàng ngay!"
    
    await call.message.answer(f"🚀 Bắt đầu gửi thông báo tới {len(uids)} khách hàng...")
    for uid in uids:
        try:
            await bot.send_message(uid, txt, parse_mode="Markdown")
            count += 1
            if count % 20 == 0: await asyncio.sleep(1) # Tránh bị Telegram spam block
        except: pass
    await call.message.answer(f"✅ Đã gửi thông báo thành công tới {count} khách hàng.")
    await call.answer()

@dp.callback_query(F.data == "admin_broadcast_stock", F.from_user.id == ADMIN_ID)
async def admin_broadcast_manual(call: types.CallbackQuery):
    prods = db.list_all_products()
    kb = InlineKeyboardBuilder()
    for p in prods:
        kb.button(text=f"📢 {p[1]}", callback_data=f"admin_broadcast_now_{p[0]}")
    kb.button(text="⬅️ QUAY LẠI", callback_data="admin_home")
    kb.adjust(1)
    await call.message.edit_text("Chọn sản phẩm muốn thông báo hàng về:", reply_markup=kb.as_markup())

@dp.callback_query(F.data == "admin_delete_start", F.from_user.id == ADMIN_ID)
async def admin_delete_start(call: types.CallbackQuery):
    kb = InlineKeyboardBuilder()
    kb.button(text="📂 XÓA DANH MỤC", callback_data="admin_del_cat_list")
    kb.button(text="🎁 XÓA SẢN PHẨM", callback_data="admin_del_prod_list")
    kb.button(text="⬅️ QUAY LẠI", callback_data="admin_home")
    kb.adjust(1)
    await call.message.edit_text("Chọn mục muốn xóa:", reply_markup=kb.as_markup())

@dp.callback_query(F.data == "admin_del_cat_list", F.from_user.id == ADMIN_ID)
async def admin_del_cat_list(call: types.CallbackQuery):
    cats = db.list_categories(parent_id=0) # Chỉ cho xóa danh mục cha trước để an toàn
    kb = InlineKeyboardBuilder()
    for c in cats:
        kb.button(text=f"❌ {c[1]}", callback_data=f"confirm_del_cat_{c[0]}")
    kb.button(text="⬅️ QUAY LẠI", callback_data="admin_delete_start")
    kb.adjust(1)
    await call.message.edit_text("Chọn danh mục để xóa (Lưu ý: sẽ ảnh hưởng sp bên trong):", reply_markup=kb.as_markup())

@dp.callback_query(F.data.startswith("confirm_del_cat_"), F.from_user.id == ADMIN_ID)
async def confirm_del_cat(call: types.CallbackQuery):
    cid = int(call.data.split("_")[3])
    db.delete_category(cid)
    await call.answer("✅ Đã xóa danh mục!", show_alert=True)
    await admin_delete_start(call)

@dp.callback_query(F.data == "admin_del_prod_list", F.from_user.id == ADMIN_ID)
async def admin_del_prod_list(call: types.CallbackQuery):
    prods = db.list_all_products()
    kb = InlineKeyboardBuilder()
    for p in prods:
        kb.button(text=f"❌ {p[1]} (ID:{p[0]})", callback_data=f"confirm_del_prod_{p[0]}")
    kb.button(text="⬅️ QUAY LẠI", callback_data="admin_delete_start")
    kb.adjust(1)
    await call.message.edit_text("Chọn sản phẩm để xóa:", reply_markup=kb.as_markup())

@dp.callback_query(F.data.startswith("confirm_del_prod_"), F.from_user.id == ADMIN_ID)
async def confirm_del_prod(call: types.CallbackQuery):
    pid = int(call.data.split("_")[3])
    db.delete_product(pid)
    await call.answer("✅ Đã xóa sản phẩm!", show_alert=True)
    await admin_delete_start(call)

@dp.callback_query(F.data == "admin_home", F.from_user.id == ADMIN_ID)
async def admin_home_nav(call: types.CallbackQuery):
    await call.message.edit_text("🛠 **BẢNG ĐIỀU KHIỂN QUẢN TRỊ**", reply_markup=admin_kb())

async def main():
    db.init_db()
    asyncio.create_task(auto_check_task())
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())

@dp.callback_query(F.data == "user_cart")
async def user_cart_view(call: types.CallbackQuery):
    user_id = call.from_user.id
    items = db.get_cart(user_id)
    if not items:
        return await call.answer("🛒 Giỏ hàng của bạn đang trống!", show_alert=True)
    
    txt = "🛒 **GIỎ HÀNG CỦA BẠN**\n\n"
    total_vnd = 0
    total_usdt = 0
    kb = InlineKeyboardBuilder()
    for pid, name, p_usdt, p_vnd, ptype, qty in items:
        txt += f"🔹 {name} x{qty}\n   └ {int(p_vnd)*qty:,} VND / {p_usdt*qty} USDT\n"
        total_vnd += int(p_vnd) * qty
        total_usdt += p_usdt * qty
    
    txt += f"\n💰 **Tổng cộng:** `{total_vnd:,} VND` / `{total_usdt} USDT`"
    
    kb.button(text="🚀 THANH TOÁN", callback_data="user_checkout")
    kb.button(text="🗑 XÓA GIỎ", callback_data="user_cart_clear")
    kb.button(text="⬅️ QUAY LẠI", callback_data="user_home")
    kb.adjust(1)
    await call.message.edit_text(txt, reply_markup=kb.as_markup(), parse_mode="Markdown")

@dp.callback_query(F.data == "user_cart_clear")
async def user_cart_clear_view(call: types.CallbackQuery):
    db.clear_cart(call.from_user.id)
    await call.answer("✅ Đã xóa giỏ hàng")
    await user_home(call)

@dp.callback_query(F.data == "user_checkout")
async def user_checkout_view(call: types.CallbackQuery):
    items = db.get_cart(call.from_user.id)
    if not items: return await call.answer("Giỏ hàng trống!")
    kb = InlineKeyboardBuilder()
    kb.button(text="💰 DÙNG SỐ DƯ", callback_data="checkout_cart_balance")
    kb.button(text="🏦 VIETQR", callback_data="checkout_cart_vietqr")
    kb.button(text="🪙 USDT ERC20", callback_data="checkout_cart_usdt")
    kb.button(text="⬅️ QUAY LẠI", callback_data="user_cart")
    kb.adjust(1)
    await call.message.edit_text("💳 **THANH TOÁN GIỎ HÀNG**\n\nChọn phương thức thanh toán:", reply_markup=kb.as_markup(), parse_mode="Markdown")
