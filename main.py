import asyncio
import os
import logging
from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import CommandStart, Command, StateFilter
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from supabase import create_client, Client
import google.generativeai as genai

# ==========================================
# 1. SOZLAMALAR VA API KALITLAR
# ==========================================
BOT_TOKEN = "8650792168:AAG2ZZ75TecqwtmIssmAicEEA6sqk1KWvlA"
SUPABASE_URL = "https://uthizcmounaxverhxjfd.supabase.co"
SUPABASE_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6InV0aGl6Y21vdW5heHZlcmh4amZkIiwicm9sZSI6ImFub24iLCJpYXQiOjE3NzQzNDc1NjcsImV4cCI6MjA4OTkyMzU2N30.dwFYHr6wzLK_rWsSdHRoOJyccu4hQq50T5QJSMONNMg"
GEMINI_API_KEY = "AIzaSyBcZd-YX-tnXZpJ9OrDvDqu7kK2p62scOs"
ADMIN_ID = 8013328081 # O'zingizning Telegram ID raqamingizni yozing

LAWYER_GROUP_ID = -1003851523097
CLIENT_GROUP_ID = -1003700631184
FOLDER_LINK = "https://t.me/addlist/LAV6HuGmEOJlOGVi"
ADMIN_USERNAME = "@lawyer_nematov"

logging.basicConfig(level=logging.INFO)
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
router = Router()
dp.include_router(router)

# Supabase va Gemini ulanishi
supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)
genai.configure(api_key=GEMINI_API_KEY)
ai_model = genai.GenerativeModel(
    'gemini-1.5-pro',
    system_instruction="Siz O'zbekiston qonunchiligi asosida yuridik yordam beruvchi LegalUZ loyihasining AI konsultatsiya yordamchisisiz. Javoblaringiz aniq, professional va qisqa bo'lsin."
)

# ==========================================
# 2. FSM (HOLATLAR) - SAVOL-JAVOB UCHUN
# ==========================================
class AdForm(StatesGroup):
    role = State()        # yurist yoki murojaatchi
    domain = State()      # Oila, Shartnoma va h.k.
    description = State() # 75 so'zdan oshmagan tasnif
    price = State()       # Narx chegarasi

class DocUploadForm(StatesGroup):
    title = State()       # Hujjat nomi
    file = State()        # Hujjat fayli

class AIConsultForm(StatesGroup):
    question = State()    # AI ga savol berish

# ==========================================
# 3. ASOSIY MENYU VA KEYBOARDLAR
# ==========================================
def get_main_menu():
    return ReplyKeyboardMarkup(keyboard=[
        [KeyboardButton(text="📝 E'lon joylash"), KeyboardButton(text="🤖 AI Konsultatsiya")],
        [KeyboardButton(text="📄 Tayyor hujjat namunalari"), KeyboardButton(text="👨‍💻 Admin bilan bog'lanish")]
    ], resize_keyboard=True)

# ==========================================
# 4. START VA TIL TANLASH
# ==========================================
@router.message(CommandStart())
async def cmd_start(message: Message):
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🇺🇿 O'zbek tili", callback_data="lang_uz")],
        [InlineKeyboardButton(text="🇷🇺 Русский", callback_data="lang_ru")],
        [InlineKeyboardButton(text="🇬🇧 English", callback_data="lang_en")]
    ])
    await message.answer(
        f"Assalamu alaykum, bizning LegalUZ loyihamizga xush kelibsiz!\nIltimos, tilni tanlang:",
        reply_markup=keyboard
    )

@router.callback_query(F.data.startswith("lang_"))
async def set_language(callback: CallbackQuery):
    lang = callback.data.split("_")[1]
    # Bazaga saqlash
    supabase.table("users").upsert({
        "user_id": callback.from_user.id,
        "full_name": callback.from_user.full_name,
        "language": lang
    }).execute()
    
    check_btn = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Obunani tasdiqlash ✅", callback_data="check_sub")]
    ])
    
    await callback.message.edit_text(
        f"Davom ettirish uchun quyidagi jild (folder) ga obuna bo'ling:\n👉 {FOLDER_LINK}\n\n"
        f"Obuna bo'lganingizdan so'ng pastdagi tugmani bosing.",
        reply_markup=check_btn
    )

@router.callback_query(F.data == "check_sub")
async def check_subscription(callback: CallbackQuery):
    # Bu yerda haqiqiy loyihada Telegram API orqali tekshiruv bo'ladi. Hozircha to'g'ridan-to'g'ri o'tkazamiz.
    await callback.message.delete()
    await callback.message.answer(
        "Tasdiqlandi! Menyudan o'zingizga kerakli bo'limni tanlang:",
        reply_markup=get_main_menu()
    )

# ==========================================
# 5. E'LON JOYLASHTIRISH BO'LIMI
# ==========================================
@router.message(F.text == "📝 E'lon joylash")
async def ad_menu(message: Message):
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="👨‍⚖️ Mutaxassis sifatida", callback_data="role_yurist")],
        [InlineKeyboardButton(text="👤 Murojaatchi sifatida", callback_data="role_murojaatchi")]
    ])
    await message.answer("Qaysi maqsadda e'lon joylamoqchisiz?", reply_markup=keyboard)

@router.callback_query(F.data.startswith("role_"))
async def start_ad_form(callback: CallbackQuery, state: FSMContext):
    role = callback.data.split("_")[1]
    await state.update_data(role=role)
    await state.set_state(AdForm.domain)
    await callback.message.edit_text("E'lon sohasini yozing (Masalan: Oila, Shartnoma, Jinoyat):")

@router.message(AdForm.domain)
async def process_domain(message: Message, state: FSMContext):
    await state.update_data(domain=message.text)
    await state.set_state(AdForm.description)
    await message.answer("E'lon uchun qisqa tasnif yozing (75 ta so'zdan oshmasin):")

@router.message(AdForm.description)
async def process_description(message: Message, state: FSMContext):
    words = message.text.split()
    if len(words) > 75:
        return await message.answer(f"Tasnif juda uzun ({len(words)} so'z). Iltimos, 75 ta so'zdan qisqaroq yozing:")
    
    await state.update_data(description=message.text)
    await state.set_state(AdForm.price)
    await message.answer("Xizmat uchun narx chegarasini yoki tarifini yozing (Masalan: 100$-500$ yoki Bepul):")

@router.message(AdForm.price)
async def process_price(message: Message, state: FSMContext):
    data = await state.get_data()
    role = data['role']
    domain = data['domain']
    description = data['description']
    price = message.text
    
    # E'lon formatini tayyorlash
    ad_text = (
        f"<b>Sohasi:</b> {domain}\n"
        f"Tasnif: {description}\n"
        f"<b>Narx chegarasi:</b> {price}\n\n"
        f"👤 Murojaat uchun: <a href='tg://user?id={message.from_user.id}'>{message.from_user.full_name}</a>"
    )
    
    group_id = LAWYER_GROUP_ID if role == "yurist" else CLIENT_GROUP_ID
    
    try:
        await bot.send_message(chat_id=group_id, text=ad_text, parse_mode="HTML")
        await message.answer("✅ E'loningiz muvaffaqiyatli guruhga yuborildi!", reply_markup=get_main_menu())
    except Exception as e:
        await message.answer(f"Xatolik yuz berdi: Guruhga bot admin qilinmagan bo'lishi mumkin.")
    
    await state.clear()

# ==========================================
# 6. AI KONSULTATSIYA (GEMINI)
# ==========================================
@router.message(F.text == "🤖 AI Konsultatsiya")
async def ai_consult_start(message: Message, state: FSMContext):
    await state.set_state(AIConsultForm.question)
    await message.answer("Yuridik savolingizni yozing. (AI konsultatsiya tavsiyaviy xarakterga ega, menyuga qaytish uchun /cancel bosing):")

@router.message(AIConsultForm.question)
async def process_ai_question(message: Message, state: FSMContext):
    if message.text == '/cancel':
        await state.clear()
        return await message.answer("Bekor qilindi.", reply_markup=get_main_menu())
        
    wait_msg = await message.answer("⏳ AI javob tayyorlamoqda, kuting...")
    try:
        response = ai_model.generate_content(message.text)
        await wait_msg.edit_text(response.text)
    except Exception as e:
        await wait_msg.edit_text("Uzr, AI tizimida xatolik yuz berdi. Keyinroq urinib ko'ring.")
    await state.clear()

# ==========================================
# 7. TAYYOR HUJJATLAR VA ADMIN ALOQA
# ==========================================
@router.message(F.text == "📄 Tayyor hujjat namunalari")
async def show_documents(message: Message):
    try:
        docs = supabase.table("documents").select("*").limit(5).execute()
        if not docs.data:
            return await message.answer("Hozircha bazada hujjatlar yo'q.")
        
        for doc in docs.data:
            await message.answer_document(document=doc['file_id'], caption=doc['title'])
    except Exception as e:
        await message.answer("Hujjatlarni yuklashda xatolik yuz berdi.")

@router.message(F.text == "👨‍💻 Admin bilan bog'lanish")
async def contact_admin(message: Message):
    await message.answer(
        f"Loyiha bo'yicha taklif yoki fikrlaringizni adminga yozishingiz mumkin: {ADMIN_USERNAME}"
    )

# ==========================================
# 8. ADMIN PANEL (HUJJAT QO'SHISH)
# ==========================================
@router.message(Command("admin"))
async def admin_cmd(message: Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    await state.set_state(DocUploadForm.title)
    await message.answer("👨‍💻 Admin Panel. \nYangi hujjat nomini yozing (Bekor qilish uchun /cancel):")

@router.message(DocUploadForm.title)
async def process_doc_title(message: Message, state: FSMContext):
    if message.text == '/cancel':
        await state.clear()
        return await message.answer("Bekor qilindi.")
    await state.update_data(title=message.text)
    await state.set_state(DocUploadForm.file)
    await message.answer("Endi PDF yoki DOC faylni botga yuboring:")

@router.message(DocUploadForm.file, F.document)
async def process_doc_file(message: Message, state: FSMContext):
    data = await state.get_data()
    title = data['title']
    file_id = message.document.file_id
    
    # Bazaga saqlash
    supabase.table("documents").insert({
        "title": title,
        "file_id": file_id,
        "added_by": ADMIN_ID
    }).execute()
    
    await message.answer(f"✅ Hujjat muvaffaqiyatli saqlandi: {title}")
    await state.clear()

# ==========================================
# 9. BOTNI ISHGA TUSHIRISH
# ==========================================
async def main():
    print("LegalUZ boti ishga tushdi...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
import threading
import http.server
import socketserver

def run_health_check():
    # Koyeb kutayotgan portni ochib qo'yamiz
    PORT = int(os.getenv("PORT", 8080))
    handler = http.server.SimpleHTTPRequestHandler
    with socketserver.TCPServer(("", PORT), handler) as httpd:
        httpd.serve_forever()

# Botni ishga tushirishdan oldin bu funksiyani alohida thread'da yuriting
threading.Thread(target=run_health_check, daemon=True).start()
