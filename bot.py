import asyncio
import os
import psycopg
from datetime import datetime, timedelta
from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import CommandStart
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
import uvicorn
from aiogram.types import ChatMemberUpdated

bot = Bot(token=os.environ.get("BOT_TOKEN"))
dp = Dispatcher()
ADMIN_ID = int(os.environ.get("ADMIN_ID"))
CHANNEL_ID = int(os.environ.get("CHANNEL_ID"))
DB_URL = os.environ.get("DATABASE_URL")

CITIES = {
    "msk": {"name": "Москва", "env": "CHANNEL_ID", "tags": "#Москва #Вакансия #РаботаМосква"},
    "spb": {"name": "Санкт-Петербург", "env": "CHANNEL_ID_SPB", "tags": "#СанктПетербург #Вакансия #РаботаСПб"},
    "krsk": {"name": "Красноярск", "env": "CHANNEL_ID_KRSK", "tags": "#Красноярск #Вакансия #РаботаКрасноярск"},
    "krd": {"name": "Краснодар", "env": "CHANNEL_ID_KRD", "tags": "#Краснодар #Вакансия #РаботаКраснодар"},
    "kzn": {"name": "Казань", "env": "CHANNEL_ID_KZN", "tags": "#Казань #Вакансия #РаботаКазань"},
    "ros": {"name": "Ростов-на-Дону", "env": "CHANNEL_ID_ROS", "tags": "#РостовНаДону #Вакансия #РаботаРостов"},
    "nsk": {"name": "Новосибирск", "env": "CHANNEL_ID_NSK", "tags": "#Новосибирск #Вакансия #РаботаНовосибирск"},
    "ekb": {"name": "Екатеринбург", "env": "CHANNEL_ID_EKB", "tags": "#Екатеринбург #Вакансия #РаботаЕкатеринбург"},
    "nn": {"name": "Нижний Новгород", "env": "CHANNEL_ID_NN", "tags": "#НижнийНовгород #Вакансия #РаботаНН"}
}

def get_cursor():
    global conn
    try:
        conn.cursor().execute("SELECT 1")
    except Exception:
        conn = psycopg.connect(DB_URL, autocommit=True)
    return conn.cursor()

conn = psycopg.connect(DB_URL, autocommit=True)
get_cursor().execute("CREATE TABLE IF NOT EXISTS bot_users (user_id BIGINT PRIMARY KEY, last_post TEXT)")

@dp.chat_member(F.new_chat_member.status == "member")
async def on_user_join(event: ChatMemberUpdated):
    if event.chat.id != CHANNEL_ID:
        return

    bot_info = await bot.get_me()
    btn = InlineKeyboardButton(text="📝 Подать объявление", url=f"https://t.me/{helper_job26_bot}")
    kb = InlineKeyboardMarkup(inline_keyboard=[[btn]])

    msg = await bot.send_message(
        chat_id=event.chat.id,
        text=f"Добро пожаловать, {event.new_chat_member.user.first_name}!\nПодать объявление можно в нашем боте.",
        reply_markup=kb
    )
    
    async def delete_later():
        await asyncio.sleep(300)
        try:
            await bot.delete_message(chat_id=event.chat.id, message_id=msg.message_id)
        except Exception:
            pass
    asyncio.create_task(delete_later())

class AdForm(StatesGroup):
    waiting_for_text = State()
    waiting_for_reject_reason = State()
    waiting_for_broadcast = State()

@dp.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    user_id = message.from_user.id
    buttons = []
    buttons.append([InlineKeyboardButton(text="🌍 Все города (трансляция)", callback_data="city_all")])
    city_buttons = []
    for code, info in CITIES.items():
        city_buttons.append(InlineKeyboardButton(text=f"🏙 {info['name']}", callback_data=f"city_{code}"))
    for i in range(0, len(city_buttons), 2):
        buttons.append(city_buttons[i:i+2])
    buttons.append([InlineKeyboardButton(text="✉️ Написать админу", url="https://t.me/v8595")])
    kb = InlineKeyboardMarkup(inline_keyboard=buttons)
    await message.answer("Привет! Выберите город, в котором хотите подать объявление (или отправьте сразу во все):", reply_markup=kb)

@dp.callback_query(F.data.startswith("approve_"))
async def process_approve(callback: CallbackQuery):
    try:
        await callback.answer()
    except Exception:
        pass
    
    parts = callback.data.split("_")
    author_id = int(parts[1])
    city_code = parts[2] if len(parts) > 2 else "msk"

    ad_text = callback.message.text
    if "\n\nНовое объявление:\n" in ad_text:
        ad_text = ad_text.split("\n\nНовое объявление:\n")[1]
    
    try:
        if city_code == "all":
            sent_cities = []
            for code, info in CITIES.items():
                target = int(os.environ.get(info["env"], "0"))
                if target != 0:
                    try:
                        await bot.send_message(target, f"{ad_text}\n\n{info['tags']}")
                        sent_cities.append(info['name'])
                    except Exception:
                        pass
            await callback.message.edit_text(f"{callback.message.text}\n\n✅ ОДОБРЕНО (отправлено в: {', '.join(sent_cities)})")
            await bot.send_message(author_id, f"Ваше объявление опубликовано в городах: {', '.join(sent_cities)}")
        else:
            info = CITIES.get(city_code, CITIES["msk"])
            target = int(os.environ.get(info["env"], "0"))
            if target == 0:
                await callback.message.answer(f"⚠️ ОШИБКА: В настройках Render отсутствует переменная {info['env']} для города {info['name']}.")
                return
            
            try:
                await bot.send_message(target, f"{ad_text}\n\n{info['tags']}")
            except Exception as e:
                await callback.message.answer(f"⚠️ Ошибка при публикации: {e}")
                return
            
            await callback.message.edit_text(f"{callback.message.text}\n\n✅ ОДОБРЕНО (в {info['name']})")
            await bot.send_message(author_id, f"Ваше объявление опубликовано в канале ({info['name']})!")
    except Exception as e:
        await callback.message.answer(f"⚠️ КРИТИЧЕСКАЯ ОШИБКА: {e}")(process_city)

@dp.callback_query(F.data.startswith("city_"))
async def process_city(callback: CallbackQuery, state: FSMContext):
    await callback.answer("Город выбран!")
    city_code = callback.data.split("_")[1]
    if city_code == "all":
        city_name = "Все города"
    else:
        city_name = CITIES[city_code]["name"]
    user_id = callback.from_user.id
    if user_id != ADMIN_ID:
        try:
            def check_limit():
                cursor = get_cursor()
                cursor.execute("SELECT last_post FROM bot_users WHERE user_id = %s", (user_id,))
                return cursor.fetchone()
            row = await asyncio.to_thread(check_limit)
            if row:
                last_post = datetime.fromisoformat(row[0])
                time_passed = datetime.now() - last_post
                if time_passed < timedelta(hours=24):
                    time_left = timedelta(hours=24) - time_passed
                    hours_left = int(time_left.total_seconds() // 3600)
                    minutes_left = int((time_left.total_seconds() % 3600) // 60)
                    await callback.message.answer(f"⏳ Вы уже подавали объявление. Следующее можно будет отправить через {hours_left} ч. {minutes_left} мин.")
                    return
        except Exception as e:
            print(f"DB Error: {e}")
            
    await state.update_data(city_code=city_code, city_name=city_name)
    await callback.message.answer(f"Вы выбрали: {city_name}.\nОтправьте текст вашего объявления:")
    await state.set_state(AdForm.waiting_for_text)

@dp.callback_query(F.data.startswith("reject_"))
async def process_reject_start(callback: CallbackQuery, state: FSMContext):
    try:
        await callback.answer("Принято!")
    except Exception:
        pass
    
    author_id = callback.data.split("_")[1]
    await state.update_data(author_id=author_id, admin_msg_id=callback.message.message_id)
    await state.set_state(AdForm.waiting_for_reject_reason)
    await callback.message.answer("Напишите причину отказа (этот текст увидит автор):")

@dp.message(AdForm.waiting_for_reject_reason)
async def process_reject_reason(message: Message, state: FSMContext):
    data = await state.get_data()
    author_id = int(data.get("author_id"))
    reason = message.text
    try:
        await bot.send_message(author_id, f"❌ Ваше объявление отклонено.\nПричина: {reason}")
        await message.answer("Причина отправлена автору. Объявление отклонено.")
        await bot.edit_message_text(chat_id=ADMIN_ID, message_id=data.get("admin_msg_id"), text="❌ Объявление отклонено (причина отправлена автору)")
    except Exception as e:
        await message.answer(f"Ошибка при отправке причины: {e}")
    
    await state.clear()

@dp.message(AdForm.waiting_for_text)
async def process_ad_text(message: Message, state: FSMContext):
    await message.answer("✅ Ваше объявление принято! Отправляю на модерацию...")
    try:
        ad_text = message.text
        user_id = message.from_user.id
        data = await state.get_data()
        city_code = data.get("city_code", "msk")
        city_name = data.get("city_name", "Москва")
        now_str = datetime.now().isoformat()
        def save_to_db():
            get_cursor().execute("INSERT INTO bot_users (user_id, last_post) VALUES (%s, %s) ON CONFLICT (user_id) DO UPDATE SET last_post = EXCLUDED.last_post", (user_id, now_str))
        await asyncio.to_thread(save_to_db)
        btn_ok = InlineKeyboardButton(text="✅ Одобрить", callback_data=f"approve_{user_id}_{city_code}")
        btn_no = InlineKeyboardButton(text="❌ Отклонить", callback_data=f"reject_{user_id}")
        kb = InlineKeyboardMarkup(inline_keyboard=[[btn_ok, btn_no]])
        admin_msg = f"📍 Публикация в: {city_name}\n\nНовое объявление:\n{ad_text}"
        await bot.send_message(ADMIN_ID, admin_msg, reply_markup=kb)
        await state.clear()
    except Exception as e:
        print(f"ОШИБКА: {e}")
        await message.answer("⚠️ Произошла ошибка. Попробуйте позже.")

@dp.callback_query(F.data.startswith("approve_"))
async def process_approve(callback: CallbackQuery):
    await callback.answer("Принято!")
    parts = callback.data.split("_")
    author_id = int(parts[1])
    city_code = parts[2] if len(parts) > 2 else "msk"

    ad_text = callback.message.text
    if "\n\nНовое объявление:\n" in ad_text:
        ad_text = ad_text.split("\n\nНовое объявление:\n")[1]
    
    if city_code == "all":
        for code, info in CITIES.items():
            target = int(os.environ.get(info["env"], "0"))
            if target != 0:
                try:
                    await bot.send_message(target, f"{ad_text}\n\n{info['tags']}")
                except Exception:
                    pass
        await callback.message.edit_text(f"{callback.message.text}\n\n✅ ОДОБРЕНО (во все города)")
    else:
        info = CITIES.get(city_code, CITIES["msk"])
        target = int(os.environ.get(info["env"], "0"))
        if target != 0:
            try:
                await bot.send_message(target, f"{ad_text}\n\n{info['tags']}")
            except Exception as e:
                await callback.message.answer(f"⚠️ Ошибка: {e}")
        await callback.message.edit_text(f"{callback.message.text}\n\n✅ ОДОБРЕНО")

@dp.callback_query(F.data == "reject")
async def process_reject(callback: CallbackQuery):
    await callback.message.edit_text(f"{callback.message.text}\n\n❌ ОТКЛОНЕНО")
    await callback.answer("Отклонено!")

@asynccontextmanager
async def lifespan(app: FastAPI):
    await bot.delete_webhook(drop_pending_updates=True)
    render_url = os.environ.get("RENDER_EXTERNAL_URL")
    if render_url:
        await bot.set_webhook(f"{render_url}/webhook", allowed_updates=["message", "callback_query"])
    yield
    await bot.session.close()

app = FastAPI(lifespan=lifespan)

@app.post("/webhook")
async def webhook(request: Request):
    update_data = await request.json()
    update = types.Update(**update_data)
    await dp.feed_update(bot, update)
    return {"ok": True}

@app.get("/")
async def health():
    return {"status": "ok"}

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))