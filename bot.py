from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton, InputMediaPhoto
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    CallbackQueryHandler,
    filters,
)
from dotenv import load_dotenv
import os
import random
import sqlite3
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from PIL import Image, ImageDraw, ImageFont
import logging
logging.basicConfig(
    format='%(asctime)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

logging.getLogger("urllib3").setLevel(logging.WARNING)
logging.getLogger("httpx").setLevel(logging.WARNING) 
import time
import uuid
from pathlib import Path
import re
import glob
import asyncio
import datetime
import os
from pathlib import Path
import shutil



def get_user_temp_dir(user_id: int) -> Path:
    return Path("temp") / f"user_{user_id}"

def _cleanup_temp(temp_dir: Path):
    try:
        if temp_dir.exists():
            import shutil, time
            for _ in range(3):  # до 3 попыток
                try:
                    shutil.rmtree(temp_dir)
                    logger.info(f"[CLEANUP] Временная папка удалена: {temp_dir}")
                    return
                except PermissionError:
                    time.sleep(0.1)
            logger.error(f"[CLEANUP] Не удалось удалить {temp_dir} после 3 попыток")
    except Exception as e:
        logger.error(f"[CLEANUP] Ошибка при удалении {temp_dir}: {e}")

async def debug_all(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message and update.message.text:
        logger.info(f"📨 ЛЮБОЕ текстовое сообщение: '{update.message.text}'")
    elif update.message and update.message.photo:
        logger.info(f"🖼️ ЛЮБОЕ фото получено")

ADMIN_USER_ID = 973198554

ADD_QUESTION = "add_question"
ADD_OPTION1 = "add_option1"
ADD_OPTION2 = "add_option2"
ADD_OPTION3 = "add_option3"
ADD_OPTION4 = "add_option4"
ADD_ANSWER = "add_answer"
ADD_MEME_PHOTO = "add_meme_photo"
ADMIN_MENU = "admin_menu"
CLEAN_MEMES = "clean_memes"
ADD_MEME = "add_meme"
VIEW_QUESTIONS = "view_questions"
VIEW_LOGS = "view_logs"
SHOW_MEMES = "view_memes_start"
PROPOSE_MEME = "propose_meme"

USER_CACHE = {}

PROPOSED_MEMES_DIR = "proposed_memes"
Path(PROPOSED_MEMES_DIR).mkdir(exist_ok=True)

LOGS_DIR = Path("user_logs")
LOGS_DIR.mkdir(exist_ok=True)

# настройка логирования
logging.basicConfig(format='%(asctime)s - %(levelname)s - %(message)s', level=logging.INFO)
logger = logging.getLogger(__name__)

load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN")

# бд
def init_db():
    conn = sqlite3.connect("bot.db")
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            name TEXT,
            score INTEGER DEFAULT 0
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS subscribers (
            user_id INTEGER PRIMARY KEY
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS memes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            path TEXT NOT NULL,
            tag TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS questions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            question TEXT NOT NULL,
            option1 TEXT,
            option2 TEXT,
            option3 TEXT,
            option4 TEXT,
            answer TEXT
        )
    """)
        
    cursor.execute("PRAGMA table_info(memes)")
    columns = [info[1] for info in cursor.fetchall()]
    if "rating" not in columns:
        cursor.execute("ALTER TABLE memes ADD COLUMN rating INTEGER DEFAULT 0")

    conn.commit()
    conn.close()

async def get_username_from_id(bot, user_id):
    """Получает username пользователя по ID с кешированием"""
    # Проверяем кеш
    if user_id in USER_CACHE:
        return USER_CACHE[user_id]
    
    try:
        user = await bot.get_chat(user_id)
        if not user:
            raise Exception("User object is None")
        
        if user.username:
            username = f"@{user.username}"
        elif user.first_name:
            username = user.first_name
        else:
            username = f"user_{user_id}"
        
        # Ограничиваем кеш 1000 записей для экономии памяти
        if len(USER_CACHE) > 1000:
            USER_CACHE.clear()
            
        USER_CACHE[user_id] = username
        return username
    except Exception as e:
        logger.warning(f"Не удалось получить информацию о пользователе {user_id}: {e}")
        username = f"user_{user_id}"
        USER_CACHE[user_id] = username
        return username

async def log_user_activity(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        user = update.effective_user
        if not user:
            return
        
        user_id = user.id
        username = f"@{user.username}" if user.username else user.first_name or f"user_{user_id}"
        
        timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        log_entry = f"[{timestamp}] [{username} (ID: {user_id})] "
        
        if update.message:
            if update.message.text:
                log_entry += f"💬 Текст: {update.message.text}"
            elif update.message.photo:
                log_entry += "🖼️ Отправил фото"
                if update.message.caption:
                    log_entry += f" | Подпись: {update.message.caption}"
            elif update.message.document:
                log_entry += f"📎 Отправил документ: {update.message.document.file_name}"
            elif update.message.voice:
                log_entry += "🎤 Отправил голосовое сообщение"
            elif update.message.video:
                log_entry += "🎥 Отправил видео"
            elif update.message.sticker:
                log_entry += "😀 Отправил стикер"
            elif update.message.contact:
                log_entry += f"📱 Отправил контакт: {update.message.contact.first_name}"
            elif update.message.location:
                log_entry += f"📍 Отправил геолокацию: {update.message.location.latitude}, {update.message.location.longitude}"
            else:
                log_entry += "❓ Неизвестное сообщение"
        
        elif update.callback_query:
            log_entry += f"🔘 Callback: {update.callback_query.data}"
        
        elif update.edited_message:
            log_entry += f"✏️ Измененное сообщение: {update.edited_message.text}"
        
        log_file = LOGS_DIR / f"{user_id}.txt"
        
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(
            None, 
            lambda: log_file.open("a", encoding="utf-8").write(log_entry + "\n")
        )
        
    except Exception as e:
        logger.error(f"Ошибка при записи лога: {e}")

async def show_logs_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показывает список всех лог-файлов для администратора"""
    user_id = update.effective_user.id
    message = update.message if update.message else update.callback_query.message
    if user_id != ADMIN_USER_ID:
        if update.callback_query:
            await update.callback_query.answer("❌ Доступ запрещен", show_alert=True)
        else:
            await message.reply_text("❌ Эта команда доступна только администратору.")
        return
    # Получаем все .txt файлы в папке логов
    log_files = list(LOGS_DIR.glob("*.txt"))
    if not log_files:
        await message.reply_text("📭 В папке логов нет файлов.")
        return
    # Сортируем по времени изменения (новые вверху)
    log_files.sort(key=lambda x: x.stat().st_mtime, reverse=True)
    # Формируем сообщение со списком файлов
    message_text = "📋 <b>СПИСОК ЛОГОВ</b>\nВыберите файл для просмотра:\n"
    # Создаем inline-кнопки для каждого файла
    buttons = []
    for log_file in log_files[:20]:  # Ограничиваем первыми 20 файлами для удобства
        filename = log_file.name
        user_id_str = filename.split('.')[0]  # Извлекаем ID из имени файла
        try:
            user_id = int(user_id_str)
            # Получаем username
            username = await get_username_from_id(context.bot, user_id)
        except ValueError:
            username = f"user_{user_id_str}"
        
        file_size = log_file.stat().st_size / 1024  # в КБ
        modified = time.strftime('%Y-%m-%d %H:%M', time.localtime(log_file.stat().st_mtime))
        # Отображаем имя файла и базовую информацию
        message_text += f"📁 <code>{filename}</code>\n"
        message_text += f"   └─ {username} | {file_size:.1f} КБ | {modified}\n"
        # Кнопка для выбора файла (используем только имя файла, без пути)
        buttons.append([
            InlineKeyboardButton(
                f"{username} ({file_size:.1f} КБ)",
                callback_data=f"send_logfile_{filename}"
            )
        ])
    if len(log_files) > 20:
        message_text += f"\n<i>... и ещё {len(log_files) - 20} файлов</i>"
    # Кнопка закрытия
    buttons.append([InlineKeyboardButton("❌ Закрыть", callback_data="close_logs")])
    reply_markup = InlineKeyboardMarkup(buttons)
    await message.reply_text(message_text, reply_markup=reply_markup, parse_mode="HTML")
    logger.info(f"[LOGS] Админ {user_id} запросил список логов. Найдено файлов: {len(log_files)}")

async def send_logfile(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отправляет исходный лог-файл администратору"""
    query = update.callback_query
    await query.answer()
    
    if update.effective_user.id != ADMIN_USER_ID:
        await query.answer("❌ Доступ запрещен", show_alert=True)
        return
    
    data = query.data
    if not data.startswith("send_logfile_"):
        return
    
    # Извлекаем имя файла из callback_data
    filename = data[len("send_logfile_"):]
    
    # Проверка безопасности: разрешаем только .txt файлы из папки логов
    if not filename.endswith(".txt") or ".." in filename or "/" in filename or "\\" in filename:
        await query.edit_message_text("❌ Некорректное имя файла.")
        logger.warning(f"[SECURITY] Попытка доступа к файлу с некорректным именем: {filename}")
        return
    
    log_path = LOGS_DIR / filename
    
    # Проверяем существование файла
    if not log_path.exists():
        await query.edit_message_text(f"❌ Файл {filename} не найден.")
        logger.warning(f"[LOGS] Файл не найден: {log_path}")
        return
    
    try:
        # Отправляем исходный файл
        with open(log_path, "rb") as file:
            await query.message.reply_document(
                document=file,
                filename=filename,
                caption=f"📄 <b>Исходный лог-файл</b>\n\nИмя: <code>{filename}</code>\nРазмер: {log_path.stat().st_size / 1024:.1f} КБ",
                parse_mode="HTML"
            )
        
        # Удаляем сообщение со списком
        await query.delete_message()
        logger.info(f"[LOGS] Админ {update.effective_user.id} получил файл: {filename}")
        
    except Exception as e:
        logger.error(f"[LOGS] Ошибка при отправке файла {filename}: {e}", exc_info=True)
        await query.edit_message_text(
            f"❌ Ошибка при отправке файла {filename}. Проверьте права доступа."
        )

async def close_logs(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Закрывает интерфейс просмотра логов"""
    query = update.callback_query
    await query.answer()
    await query.delete_message()
    logger.info(f"[LOGS] Админ {update.effective_user.id} закрыл список логов")

async def show_top_memes(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показывает топ-10 мемов по рейтингу"""
    top_memes = get_top_memes(10)
    if not top_memes:
        await update.message.reply_text("📭 Пока нет мемов с рейтингом.")
        return
    
    message = "🏆 ТОП-10 МЕМОВ:\n\n"
    for i, meme in enumerate(top_memes, 1):
        message += f"{i}. Автор: {meme[2]} - ⭐ {meme[3]}\n"
    
    await update.message.reply_text(message)
    logger.info(f"[TOP_MEMES] Пользователь {update.effective_user.id} запросил топ-10 мемов")

#ВСЁ ДЛЯ ВИКТОРИНЫ

async def add_question_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    message = update.message if update.message else update.callback_query.message
    
    if user_id != ADMIN_USER_ID:
        if update.callback_query:
            await update.callback_query.answer("❌ Доступ запрещен", show_alert=True)
        else:
            await message.reply_text("❌ У вас нет прав.")
        return

    context.user_data.pop("state", None)
    context.user_data.pop("question_data", None)
    
    await message.reply_text("📝 Введите текст вопроса:")
    context.user_data["state"] = ADD_QUESTION
    context.user_data["question_data"] = {}

def update_score(user_id, name, points):
    conn = sqlite3.connect("bot.db")
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
    result = cursor.fetchone()

    if result:
        cursor.execute("UPDATE users SET score = score + ? WHERE user_id = ?", (points, user_id))
    else:
        cursor.execute("INSERT INTO users (user_id, name, score) VALUES (?, ?, ?)", (user_id, name, points))

    conn.commit()
    conn.close()

def get_top_players(limit=5):
    conn = sqlite3.connect("bot.db")
    cursor = conn.cursor()

    cursor.execute("SELECT name, score FROM users ORDER BY score DESC LIMIT ?", (limit,))
    top = cursor.fetchall()

    conn.close()
    return top

def add_question(q_text, options, correct):
    conn = sqlite3.connect("bot.db")
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO questions (question, option1, option2, option3, option4, answer)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (q_text, *options, correct))

    conn.commit()
    conn.close()

def get_random_question():
    conn = sqlite3.connect("bot.db")
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM questions ORDER BY RANDOM() LIMIT 1")
    row = cursor.fetchone()
    conn.close()

    if row:
        return {
            "id": row[0],
            "question": row[1],
            "options": [row[2], row[3], row[4], row[5]], 
            "answer": row[6]  
        }
    else:
        return None

def get_all_questions():
    conn = sqlite3.connect("bot.db")
    cursor = conn.cursor()
    cursor.execute("SELECT id, question, option1, option2, option3, option4, answer FROM questions ORDER BY id")
    questions = cursor.fetchall()
    conn.close()
    return questions

def get_all_memes():
    """Возвращает список всех мемов: [(id, path, tag), ...], отсортированный по ID (новые внизу)"""
    conn = sqlite3.connect("bot.db")
    cursor = conn.cursor()
    cursor.execute("SELECT id, path, tag FROM memes ORDER BY id ASC")
    memes = cursor.fetchall()
    conn.close()
    return memes

def delete_question(question_id):
    conn = sqlite3.connect("bot.db")
    cursor = conn.cursor()
    cursor.execute("DELETE FROM questions WHERE id = ?", (question_id,))
    conn.commit()
    conn.close()

async def view_questions(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Команда для просмотра всех вопросов (только для админа)"""
    user_id = update.effective_user.id
    message = update.message if update.message else update.callback_query.message
    
    if user_id != ADMIN_USER_ID:
        if update.callback_query:
            await update.callback_query.answer("❌ Доступ запрещен", show_alert=True)
        else:
            await message.reply_text("❌ Эта команда доступна только администратору.")
        return

    questions = get_all_questions()
    
    if not questions:
        await message.reply_text("📭 В базе данных нет вопросов.")
        return

    # Формируем сообщение со всеми вопросами
    message_text = "📋 Все вопросы в базе данных:\n\n"
    for q in questions:
        q_id, question, opt1, opt2, opt3, opt4, answer = q
        options = [opt1, opt2, opt3, opt4]
        options_text = "\n".join([f"{i+1}. {opt}" for i, opt in enumerate(options) if opt])
        
        message_text += (
            f"ID: {q_id}\n"
            f"❓ {question}\n"
            f"{options_text}\n"
            f"✅ Ответ: {answer}\n"
            f"{'─' * 30}\n"
        )
    
    # Разбиваем длинное сообщение на части (лимит Telegram - 4096 символов)
    max_length = 4000
    if len(message_text) > max_length:
        parts = [message_text[i:i+max_length] for i in range(0, len(message_text), max_length)]
        for part in parts:
            await message.reply_text(part)
    else:
        await message.reply_text(message_text)
    
    # Добавляем подсказку для удаления
    await message.reply_text(
        "ℹ️ Чтобы удалить вопрос, используйте команду:\n"
        "`/delete_question <ID>`\n"
        "Пример: `/delete_question 5`",
        parse_mode="Markdown"
    )

async def delete_question_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_USER_ID:
        await update.message.reply_text("❌ Эта команда доступна только администратору.")
        return

    if not context.args:
        await update.message.reply_text("UsageId: `/delete_question <ID вопроса>`", parse_mode="Markdown")
        return

    try:
        question_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ ID вопроса должен быть числом!")
        return

    conn = sqlite3.connect("bot.db")
    cursor = conn.cursor()
    cursor.execute("SELECT question FROM questions WHERE id = ?", (question_id,))
    result = cursor.fetchone()
    conn.close()

    if not result:
        await update.message.reply_text(f"❌ Вопрос с ID {question_id} не найден!")
        return

    delete_question(question_id)
    
    await update.message.reply_text(
        f"✅ Вопрос ID {question_id} успешно удален!\n"
        f"Текст вопроса: {result[0]}"
    )
    
    logger.info(f"[ADMIN] Вопрос ID {question_id} удален администратором {update.effective_user.id}")

#рандомный мем получение
def get_random_meme():
    for _ in range(3):  # До 3 попыток найти рабочий файл
        conn = sqlite3.connect("bot.db")
        cursor = conn.cursor()
        cursor.execute("SELECT path, tag FROM memes ORDER BY RANDOM() LIMIT 1")
        result = cursor.fetchone()
        conn.close()
        
        if not result:
            return None
            
        path, author = result
        if os.path.exists(path):
            return {"path": path, "author": author}
        else:
            # Удаляем битую запись
            conn = sqlite3.connect("bot.db")
            cursor = conn.cursor()
            cursor.execute("DELETE FROM memes WHERE path = ?", (path,))
            conn.commit()
            conn.close()
            logger.warning(f"Файл {path} не найден. Запись удалена из БД.")
    
    logger.error("[DB] Не удалось найти рабочий мем после 3 попыток")
    return None

async def show_memes_count(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()  
    MEMES_DIR = "memes"
    IMAGE_EXTENSIONS = ('.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp')
    folder_count = 0
    mismatched_files = 0

    try:
        # 1. Считаем файлы в папке
        if os.path.exists(MEMES_DIR) and os.path.isdir(MEMES_DIR):
            all_files = os.listdir(MEMES_DIR)
            image_files = [
                f for f in all_files 
                if f.lower().endswith(IMAGE_EXTENSIONS) and os.path.isfile(os.path.join(MEMES_DIR, f))
            ]
            folder_count = len(image_files)
        else:
            await update.message.reply_text(
                "⚠️ Папка `memes` не существует!\n"
                "Создайте её в корне проекта или создайте первый мем через бота."
            )
            return

        # 2. Считаем записи в БД — используем готовую функцию
        db_count = get_memes_count()

        # 3. Проверяем несоответствия (битые ссылки в БД)
        conn = sqlite3.connect("bot.db")
        cursor = conn.cursor()
        cursor.execute("SELECT path FROM memes")
        db_paths = [row[0] for row in cursor.fetchall()]
        for db_path in db_paths:
            if not os.path.exists(db_path):
                mismatched_files += 1
        conn.close()

        # 4. Формируем ответ
        response = (
            f"🧮 Статистика мемов:\n\n"
            f"📁 Файлов в папке memes: {folder_count}\n"
            f"🗃️ Записей в базе данных: {db_count}\n"
        )
        if mismatched_files > 0:
            response += (
                f"\n⚠️ Несоответствий: {mismatched_files}\n"
                f"Некоторые файлы из базы отсутствуют на диске.\n"
                f"Используйте /clean_memes для очистки (только для админа)."
            )
        emojis = ["🎉", "🔥", "😎", "💎", "🚀"]
        if folder_count > 0:
            response += f"\n\n{random.choice(emojis)} Самый свежий мем можно получить через кнопку '🎲 Случайный Мем' в меню!"
        
        await update.message.reply_text(response)

    except Exception as e:
        logger.error(f"Ошибка в команде /memes: {e}")
        await update.message.reply_text(
            "💥 Произошла ошибка при подсчёте мемов. Попробуйте позже."
        )

async def clean_memes_db(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Команда для очистки БД от битых записей мемов (только для админа)"""
    # Определяем, откуда пришёл вызов: из команды или callback
    user_id = update.effective_user.id
    message = update.message if update.message else update.callback_query.message
    
    if user_id != ADMIN_USER_ID:
        if update.callback_query:
            await update.callback_query.answer("❌ Доступ запрещен", show_alert=True)
        else:
            await message.reply_text("❌ Эта команда доступна только администратору.")
        return
    
    # Показываем текущую статистику перед очисткой
    conn = sqlite3.connect("bot.db")
    cursor = conn.cursor()
    
    # Общее количество записей
    cursor.execute("SELECT COUNT(*) FROM memes")
    total_records = cursor.fetchone()[0]
    
    # Количество несуществующих файлов
    cursor.execute("SELECT id, path FROM memes")
    records = cursor.fetchall()
    missing_files = [(record_id, path) for record_id, path in records if not os.path.exists(path)]
    missing_count = len(missing_files)
    
    conn.close()
    
    # Если нет битых записей
    if missing_count == 0:
        await message.reply_text(
            "✅ База данных чиста!\n"
            f"Всего мемов: {total_records}\n"
            "Нет записей с отсутствующими файлами."
        )
        return
    
    # Формируем сообщение с деталями для подтверждения
    confirmation_text = (
        "⚠️ <b>НАЙДЕНЫ БИТЫЕ ЗАПИСИ В БАЗЕ ДАННЫХ</b>\n\n"
        f"📁 Всего записей: {total_records}\n"
        f"❌ Отсутствующих файлов: {missing_count}\n\n"
        "<b>Примеры отсутствующих файлов:</b>\n"
    )
    
    # Показываем до 5 примеров для наглядности
    examples = missing_files[:5]
    for record_id, path in examples:
        confirmation_text += f"• ID {record_id}: `{os.path.basename(path)}`\n"
    
    if missing_count > 5:
        confirmation_text += f"\n... и еще {missing_count - 5} файлов"
    
    confirmation_text += (
        "\n\n<b>Подтвердите очистку:</b>\n"
        "Отправьте `confirm` чтобы удалить эти записи\n"
        "Или `/cancel` чтобы отменить"
    )
    
    # Сохраняем данные для подтверждения
    context.user_data["clean_memes_pending"] = True
    context.user_data["missing_files"] = missing_files
    
    await message.reply_text(confirmation_text, parse_mode="HTML")
    logger.info(f"[CLEAN_MEMES] Админ {user_id} инициировал проверку. Найдено {missing_count} битых записей")

async def confirm_clean_memes(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_USER_ID:
        await update.message.reply_text("❌ Эта команда доступна только администратору.")
        return
    
    if not context.user_data.get("clean_memes_pending", False):
        await update.message.reply_text("ℹ️ Нет активной операции очистки для подтверждения. Сначала выполните /clean_memes")
        return
    
    if update.message.text.strip().lower() != "confirm":
        await update.message.reply_text("❌ Неверная команда подтверждения. Отправьте `confirm` для подтверждения очистки.", parse_mode="Markdown")
        return
    
    missing_files = context.user_data.get("missing_files", [])
    
    if not missing_files:
        await update.message.reply_text("❌ Нет записей для удаления.")
        context.user_data.clear()
        return
    
    try:
        conn = sqlite3.connect("bot.db")
        cursor = conn.cursor()
        
        deleted_count = 0
        deleted_ids = []
        
        for record_id, path in missing_files:
            cursor.execute("DELETE FROM memes WHERE id = ?", (record_id,))
            deleted_count += 1
            deleted_ids.append(record_id)
            logger.info(f"[CLEAN_MEMES] Удалена запись ID {record_id} с отсутствующим файлом: {path}")
        
        conn.commit()
        conn.close()
        
        report = (
            "✅ <b>ОЧИСТКА ЗАВЕРШЕНА</b>\n\n"
            f"🗑️ Удалено записей: {deleted_count}\n"
            f"📁 Осталось в базе: {get_memes_count()}\n\n"
            "<b>Удаленные ID:</b>\n"
        )
        
        id_groups = [deleted_ids[i:i+10] for i in range(0, len(deleted_ids), 10)]
        for group in id_groups:
            report += f"• {', '.join(map(str, group))}\n"
        
        report += (
            "\nℹ️ База данных теперь синхронизирована с файловой системой.\n"
            "Это улучшит производительность и предотвратит ошибки при отправке мемов."
        )
        
        await update.message.reply_text(report, parse_mode="HTML")
        logger.info(f"[CLEAN_MEMES] Успешно удалено {deleted_count} битых записей администратором {update.effective_user.id}")
        
    except Exception as e:
        logger.error(f"[CLEAN_MEMES] Ошибка при очистке: {e}", exc_info=True)
        await update.message.reply_text(
            "❌ Произошла ошибка при очистке базы данных. Проверьте логи."
        )
    
    finally:
        context.user_data.clear()

async def view_memes_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Начало просмотра всех мемов"""
    user_id = update.effective_user.id
    memes = get_all_memes()
    if not memes:
        if update.callback_query:
            await update.callback_query.edit_message_text("📭 В галерее пока нет мемов.")
        else:
            await update.message.reply_text("📭 В галерее пока нет мемов.")
        return
    
    # Инициализируем состояние просмотра
    context.user_data["viewing_memes"] = {
        "index": 0,
        "total": len(memes),
        "memes": memes  # [(id, path, tag), ...]
    }
    
    # Отвечаем на callback, если он есть
    if update.callback_query:
        await update.callback_query.answer()
    
    # Отправляем первый мем
    await send_meme_page(update, context, edit=False)
    
    # Если был вызов из callback (админ-меню), удаляем сообщение меню
    if update.callback_query:
        try:
            await update.callback_query.message.delete()
        except Exception as e:
            logger.warning(f"[SHOW_MEMES] Не удалось удалить сообщение меню: {e}")
    
    logger.info(f"[SHOW_MEMES] Пользователь {user_id} начал просмотр мемов (всего: {len(memes)})")

async def send_meme_page(update: Update, context: ContextTypes.DEFAULT_TYPE, edit=True):
    """Отправка страницы с мемом во время просмотра"""
    state = context.user_data.get("viewing_memes")
    if not state:
        return
    
    idx = state["index"]
    memes = state["memes"]
    total = state["total"]
    
    if total == 0:
        text = "📭 Мемы закончились."
        if update.callback_query:
            await update.callback_query.edit_message_text(text)
        else:
            await update.message.reply_text(text)
        context.user_data.pop("viewing_memes", None)
        return
    
    meme_id, path, author = memes[idx]
    
    # Проверяем, существует ли файл
    if not os.path.exists(path):
        # Удаляем из БД и пропускаем
        conn = sqlite3.connect("bot.db")
        cursor = conn.cursor()
        cursor.execute("DELETE FROM memes WHERE id = ?", (meme_id,))
        conn.commit()
        conn.close()
        logger.warning(f"[SHOW_MEMES] Битый мем ID {meme_id} удалён из БД при просмотре")
        # Обновляем состояние
        state["memes"] = get_all_memes()
        state["total"] = len(state["memes"])
        if state["index"] >= state["total"]:
            state["index"] = max(0, state["total"] - 1)
        await send_meme_page(update, context, edit)
        return
    
    # Кнопки навигации
    buttons = []
    if idx > 0:
        buttons.append(InlineKeyboardButton("⬅️ Назад", callback_data="view_meme_prev"))
    if idx < total - 1:
        buttons.append(InlineKeyboardButton("Вперёд ➡️", callback_data="view_meme_next"))
    
    row2 = []
    if update.effective_user.id == ADMIN_USER_ID:
        row2.append(InlineKeyboardButton("🗑 Удалить", callback_data=f"delete_meme_{meme_id}"))
    row2.append(InlineKeyboardButton("❌ Закрыть", callback_data="view_meme_close"))
    
    keyboard = [buttons, row2] if buttons else [row2]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    # ✅ Экранируем специальные символы для Markdown
    safe_author = author.replace('_', '\\_').replace('*', '\\*').replace('`', '\\`') if author else '—'
    caption = (
        f"🖼️ Мем {idx + 1} из {total}\n"
        f"🆔 ID: `{meme_id}`\n"
        f"🎭 Автор: {safe_author}"
    )
    
    try:
        with open(path, "rb") as photo:
            # Определяем способ отправки в зависимости от типа update
            if edit and update.callback_query and update.callback_query.message:
                # Редактируем существующее сообщение
                await update.callback_query.message.edit_media(
                    media=InputMediaPhoto(photo, caption=caption, parse_mode="MarkdownV2"),
                    reply_markup=reply_markup
                )
                await update.callback_query.answer()
            elif update.callback_query:
                # Отправляем новое сообщение из callback
                await update.callback_query.message.reply_photo(
                    photo=photo,
                    caption=caption,
                    reply_markup=reply_markup,
                    parse_mode="MarkdownV2"
                )
                # Удаляем меню после отправки первого мема
                if edit is False:
                    try:
                        await update.callback_query.message.delete()
                    except:
                        pass
            else:
                # Отправляем новое сообщение из обычного сообщения
                await update.message.reply_photo(
                    photo=photo,
                    caption=caption,
                    reply_markup=reply_markup,
                    parse_mode="MarkdownV2"
                )
    except Exception as e:
        logger.error(f"[SHOW_MEMES] Ошибка отправки мема ID {meme_id}: {e}")
        fallback_message = (
            f"❌ Не удалось загрузить мем ID {meme_id}. Возможно, файл удалён.\n"
            f"🆔 ID: `{meme_id}`\n"
            f"🎭 Автор: {safe_author}"
        )
        
        if edit and update.callback_query and update.callback_query.message:
            await update.callback_query.message.edit_text(
                fallback_message,
                reply_markup=reply_markup,
                parse_mode="MarkdownV2"
            )
        elif update.callback_query:
            await update.callback_query.message.reply_text(
                fallback_message,
                reply_markup=reply_markup,
                parse_mode="MarkdownV2"
            )
        else:
            await update.message.reply_text(
                fallback_message,
                reply_markup=reply_markup,
                parse_mode="MarkdownV2"
            )

    # Кнопки навигации
    buttons = []
    if idx > 0:
        buttons.append(InlineKeyboardButton("⬅️ Назад", callback_data="view_meme_prev"))
    if idx < total - 1:
        buttons.append(InlineKeyboardButton("Вперёд ➡️", callback_data="view_meme_next"))
    
    row2 = []
    if update.effective_user.id == ADMIN_USER_ID:
        row2.append(InlineKeyboardButton("🗑 Удалить", callback_data=f"delete_meme_{meme_id}"))
    row2.append(InlineKeyboardButton("❌ Закрыть", callback_data="view_meme_close"))
    keyboard = [buttons, row2] if buttons else [row2]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    # ✅ Экранируем специальные символы для Markdown
    safe_author = author.replace('_', '\\_').replace('*', '\\*').replace('`', '\\`') if author else '—'
    caption = (
        f"🖼️ Мем {idx + 1} из {total}\n"
        f"🆔 ID: `{meme_id}`\n"
        f"🎭 Автор: {safe_author}"
    )

    try:
        with open(path, "rb") as photo:
            if edit and update.callback_query:
                await update.callback_query.message.edit_media(
                    media=InputMediaPhoto(photo, caption=caption, parse_mode="MarkdownV2"),
                    reply_markup=reply_markup
                )
                await update.callback_query.answer()
            else:
                await update.message.reply_photo(
                    photo=photo,
                    caption=caption,
                    reply_markup=reply_markup,
                    parse_mode="MarkdownV2"
                )
    except Exception as e:
        logger.error(f"[SHOW_MEMES] Ошибка отправки мема ID {meme_id}: {e}")
        # ✅ Правильная обработка исключения для медиа-сообщений
        if edit and update.callback_query:
            await update.callback_query.message.edit_media(
                media=InputMediaPhoto(
                    media="https://via.placeholder.com/150/92c952?text=ERROR",
                    caption=f"❌ Не удалось загрузить мем ID {meme_id}. Возможно, файл удалён."
                ),
                reply_markup=InlineKeyboardMarkup([row2])
            )
        else:
            await update.message.reply_photo(
                photo="https://via.placeholder.com/150/92c952?text=ERROR",
                caption=f"❌ Не удалось загрузить мем ID {meme_id}. Возможно, файл удалён.",
                reply_markup=InlineKeyboardMarkup([row2])
            )

async def handle_view_meme_navigation(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data

    state = context.user_data.get("viewing_memes")
    if not state:
        await query.edit_message_text("❌ Сессия просмотра завершена.")
        return

    if data == "view_meme_prev":
        state["index"] = max(0, state["index"] - 1)
    elif data == "view_meme_next":
        state["index"] = min(state["total"] - 1, state["index"] + 1)
    elif data == "view_meme_close":
        context.user_data.pop("viewing_memes", None)
        await query.delete_message()
        return
    elif data.startswith("delete_meme_"):
        if update.effective_user.id != ADMIN_USER_ID:
            await query.answer("❌ Только админ может удалять!", show_alert=True)
            return
        try:
            meme_id = int(data.split("_")[-1])
        except:
            await query.answer("❌ Некорректный ID", show_alert=True)
            return

        # Находим мем в текущем списке
        memes = state["memes"]
        meme_to_delete = next((m for m in memes if m[0] == meme_id), None)
        if not meme_to_delete:
            await query.answer("❌ Мем не найден", show_alert=True)
            return

        _, path, _ = meme_to_delete

        # Удаляем файл и запись
        try:
            if os.path.exists(path):
                os.remove(path)
                logger.info(f"[DELETE_MEME] Файл удалён: {path}")
        except Exception as e:
            logger.error(f"[DELETE_MEME] Не удалось удалить файл {path}: {e}")

        conn = sqlite3.connect("bot.db")
        cursor = conn.cursor()
        cursor.execute("DELETE FROM memes WHERE id = ?", (meme_id,))
        conn.commit()
        conn.close()

        # Обновляем список
        state["memes"] = get_all_memes()
        state["total"] = len(state["memes"])
        if state["index"] >= state["total"]:
            state["index"] = max(0, state["total"] - 1)

        await query.answer(f"✅ Мем ID {meme_id} удалён!", show_alert=True)
        await send_meme_page(update, context, edit=True)
        return

    # Обновляем текущую страницу
    await send_meme_page(update, context, edit=True)

async def add_meme_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Команда для начала добавления мема (только для админа)"""
    user_id = update.effective_user.id
    message = update.message if update.message else update.callback_query.message
    
    if user_id != ADMIN_USER_ID:
        if update.callback_query:
            await update.callback_query.answer("❌ Доступ запрещен", show_alert=True)
        else:
            await message.reply_text("❌ Эта команда доступна только администратору.")
        return
    
    # Сбрасываем предыдущие состояния
    context.user_data.clear()
    
    await message.reply_text(
        "🖼️ <b>РЕЖИМ ДОБАВЛЕНИЯ МЕМА</b>\n\n"
        "Отправьте фото для добавления в галерею.\n"
        "Подпись к фото будет использована как автор (или ваше имя, если подписи нет).\n\n"
        "ℹ️ Вы можете добавить несколько мемов подряд.\n"
        "Отправьте /cancel чтобы выйти из режима.",
        parse_mode="HTML"
    )
    context.user_data["state"] = ADD_MEME_PHOTO
    logger.info(f"[ADD_MEME] Админ {user_id} активировал режим добавления мемов")

async def handle_add_meme_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if context.user_data.get("state") != ADD_MEME_PHOTO:
        logger.debug(f"[ADD_MEME] Игнорируем фото - пользователь не в режиме добавления мема. Состояние: {context.user_data.get('state')}")
        return
    
    if update.effective_user.id != ADMIN_USER_ID:
        logger.warning(f"[ADD_MEME] Не админ {update.effective_user.id} пытается добавить мем")
        await update.message.reply_text("❌ У вас нет прав для этого действия.")
        context.user_data.clear()
        return
    
    if not update.message.photo:
        logger.debug(f"[ADD_MEME] Получен не фото (тип: {update.message.effective_attachment})")
        await update.message.reply_text("⚠️ Пожалуйста, отправьте фото (не документ/стикер).")
        return
    
    logger.info(f"[ADD_MEME] Получено фото в режиме добавления мема. Состояние: {context.user_data}")
    
    try:
        photo = update.message.photo[-1] 
        file = await photo.get_file()
        
        MEMES_DIR = "memes"
        Path(MEMES_DIR).mkdir(exist_ok=True)
        
        caption = update.message.caption or ""
        user = update.effective_user
        author = caption.strip() if caption else (
            f"@{user.username}" if user.username else user.first_name or f"user_{user.id}"
        )
        
        timestamp = int(time.time())
        unique_id = uuid.uuid4().hex[:6]
        sanitized_author = re.sub(r'[\\/*?:"<>|\s]', '_', author.replace("@", ""))
        filename = f"admin_{sanitized_author}_{timestamp}_{unique_id}.jpg"
        filepath = os.path.join(MEMES_DIR, filename)
        
        await file.download_to_drive(filepath)
        logger.info(f"[ADD_MEME] Файл сохранен: {filepath}")
        
        conn = sqlite3.connect("bot.db")
        cursor = conn.cursor()
        cursor.execute("INSERT INTO memes (path, tag) VALUES (?, ?)", (filepath, author))
        conn.commit()
        conn.close()
        
        file_size = os.path.getsize(filepath) / 1024  
        await update.message.reply_photo(
            photo=filepath,
            caption=(
                f"✅ <b>Мем успешно добавлен!</b>\n\n"
                f"🎭 Автор: {author}\n"
                f"📁 Файл: <code>{filename}</code>\n"
                f"📏 Размер: {file_size:.1f} КБ\n\n"
                f"📊 Всего мемов: {get_memes_count()}\n\n"
                "ℹ️ Чтобы добавить следующий мем, отправьте фото.\n"
                "Напишите /cancel чтобы выйти из режима."
            ),
            parse_mode="HTML"
        )
        logger.info(f"[ADD_MEME] Админ {user.id} добавил мем: {filepath} | Автор: {author}")
        
        context.user_data["state"] = ADD_MEME_PHOTO
        context.user_data["add_meme_mode"] = True
        logger.info(f"[ADD_MEME] Состояние обновлено после добавления. Состояние: {context.user_data}")

        return
        
    except Exception as e:
        logger.error(f"[ADD_MEME] Ошибка при добавлении: {e}", exc_info=True)
        await update.message.reply_text(
            "❌ Произошла ошибка при сохранении мема. Попробуйте снова."
        )
        if 'filepath' in locals() and os.path.exists(filepath):
            os.remove(filepath)
            logger.info(f"[CLEANUP] Удален битый файл: {filepath}")
        context.user_data.clear()

async def cancel_operation(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # Чистим ВСЕ возможные состояния
    keys_to_clear = [
        "state", "question_data", "viewing_memes", "viewing_proposed_memes",
        "wait_for_photo", "wait_for_text", "temp_dir", "text_position",
        "clean_memes_pending", "missing_files", "add_meme_mode", "recent_memes"
    ]
    
    for key in keys_to_clear:
        context.user_data.pop(key, None)
    
    await update.message.reply_text("✅ Все операции отменены.")
    logger.info(f"[CANCEL] Пользователь {update.effective_user.id} отменил все операции")

def get_memes_count():
    """Вспомогательная функция для подсчета мемов"""
    conn = sqlite3.connect("bot.db")
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM memes")
    count = cursor.fetchone()[0]
    conn.close()
    return count

# Добавьте эти функции после get_memes_count
def get_two_random_memes():
    """Возвращает два уникальных случайных мема для баттла"""
    conn = sqlite3.connect("bot.db")
    cursor = conn.cursor()
    cursor.execute("SELECT id, path, tag FROM memes ORDER BY RANDOM() LIMIT 2")
    memes = cursor.fetchall()
    conn.close()
    
    if len(memes) < 2:
        return None
    return memes[0], memes[1]

def update_meme_rating(meme_id, points=1):
    """Обновляет рейтинг мема"""
    conn = sqlite3.connect("bot.db")
    cursor = conn.cursor()
    cursor.execute("UPDATE memes SET rating = rating + ? WHERE id = ?", (points, meme_id))
    conn.commit()
    conn.close()

def get_top_memes(limit=10):
    """Возвращает топ мемов по рейтингу"""
    conn = sqlite3.connect("bot.db")
    cursor = conn.cursor()
    cursor.execute("SELECT id, path, tag FROM memes ORDER BY rating DESC LIMIT ?", (limit,))
    top_memes = cursor.fetchall()
    conn.close()
    return top_memes

async def start_meme_battle(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Начинает баттл между двумя случайными мемами"""
    memes = get_two_random_memes()
    if not memes:
        await update.message.reply_text("🤷‍♂️ Недостаточно мемов для баттла. Нужно минимум 2 мема.")
        return
    
    meme1, meme2 = memes
    
    # Сохраняем ID мемов в состоянии пользователя
    context.user_data["meme_battle"] = {
        "meme1_id": meme1[0],
        "meme2_id": meme2[0]
    }
    
    # Создаем inline-кнопки для выбора
    keyboard = [
        [
            InlineKeyboardButton("1️⃣ Левый", callback_data=f"battle_choose_{meme1[0]}"),
            InlineKeyboardButton("2️⃣ Правый", callback_data=f"battle_choose_{meme2[0]}")
        ],
        [InlineKeyboardButton("🔄 Новый баттл", callback_data="new_battle")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    try:
        # Отправляем первый мем
        with open(meme1[1], "rb") as photo1:
            msg1 = await update.message.reply_photo(
                photo=photo1,
                caption=f"🎭 Автор: {meme1[2]}"
            )
        
        # Отправляем второй мем с кнопками
        with open(meme2[1], "rb") as photo2:
            await update.message.reply_photo(
                photo=photo2,
                caption=f"🎭 Автор: {meme2[2]}",
                reply_markup=reply_markup
            )
            
    except Exception as e:
        logger.error(f"Ошибка при отправке мемов для баттла: {e}")
        await update.message.reply_text("💥 Ошибка при загрузке мемов. Попробуйте снова.")

async def handle_battle_choice(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обрабатывает выбор пользователя в баттле мемов"""
    query = update.callback_query
    await query.answer()
    
    if not context.user_data.get("meme_battle"):
        await query.message.reply_text("❌ Сессия баттла истекла. Начните новый баттл.")
        return
    
    data = query.data
    if data.startswith("battle_choose_"):
        try:
            chosen_meme_id = int(data.split("_")[-1])
            battle_data = context.user_data["meme_battle"]
            
            # Обновляем рейтинг выбранного мема
            update_meme_rating(chosen_meme_id)
            
            # Получаем обновленную информацию о мемах
            conn = sqlite3.connect("bot.db")
            cursor = conn.cursor()
            cursor.execute("SELECT id, path, tag FROM memes WHERE id IN (?, ?)", 
                          (battle_data["meme1_id"], battle_data["meme2_id"]))
            memes = {meme[0]: meme for meme in cursor.fetchall()}
            cursor.execute("SELECT rating FROM memes WHERE id = ?", (chosen_meme_id,))
            new_rating = cursor.fetchone()[0]
            conn.close()
            
            # Определяем, какой мем был выбран
            chosen_meme = memes[chosen_meme_id]
            
            # Создаем новую клавиатуру для следующего баттла
            keyboard = [[InlineKeyboardButton("🔄 Новый баттл", callback_data="new_battle")]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            # Обновляем сообщение с результатом
            await query.edit_message_caption(
                caption=f"🏆 Вы выбрали этот мем!\n"
                       f"🎭 Автор: {chosen_meme[2]}\n"
                       f"⭐ Новый рейтинг: {new_rating}\n\n"
                       f"Спасибо за ваш выбор! Хотите продолжить?",
                reply_markup=reply_markup
            )
            
            # Удаляем сообщение с первым мемом (если оно существует)
            try:
                await context.bot.delete_message(
                    chat_id=query.message.chat_id,
                    message_id=query.message.message_id - 1
                )
            except Exception as e:
                logger.warning(f"Не удалось удалить сообщение с первым мемом: {e}")
            
            # Очищаем состояние баттла
            context.user_data.pop("meme_battle", None)
            
        except Exception as e:
            logger.error(f"Ошибка при обработке выбора в баттле: {e}")
            await query.edit_message_text("❌ Произошла ошибка при обработке вашего выбора.")
    
    elif data == "new_battle":
        context.user_data.pop("meme_battle", None)
        await start_meme_battle(update, context)

async def show_top_memes(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показывает топ-10 мемов по рейтингу"""
    top_memes = get_top_memes(10)
    if not top_memes:
        await update.message.reply_text("📭 Пока нет мемов с рейтингом.")
        return
    
    message = "🏆 ТОП-10 МЕМОВ:\n\n"
    for i, meme in enumerate(top_memes, 1):
        message += f"{i}. Автор: {meme[2]}\n"
    
    await update.message.reply_text(message)

def get_random_meme_excluding(exclude_ids: list = None):
    if exclude_ids is None:
        exclude_ids = []

    conn = sqlite3.connect("bot.db")
    cursor = conn.cursor()

    if exclude_ids:
        placeholders = ','.join('?' * len(exclude_ids))
        query = f"SELECT id, path, tag FROM memes WHERE id NOT IN ({placeholders}) ORDER BY RANDOM() LIMIT 1"
        cursor.execute(query, exclude_ids)
    else:
        cursor.execute("SELECT id, path, tag FROM memes ORDER BY RANDOM() LIMIT 1")

    result = cursor.fetchone()
    conn.close()

    if result:
        meme_id, path, author = result
        if os.path.exists(path):
            return {"id": meme_id, "path": path, "author": author}
        else:
            # Удаляем битый файл из БД (как и раньше)
            conn = sqlite3.connect("bot.db")
            cursor = conn.cursor()
            cursor.execute("DELETE FROM memes WHERE id = ?", (meme_id,))
            conn.commit()
            conn.close()
            logger.warning(f"Файл {path} не найден. Запись ID {meme_id} удалена.")
            # Рекурсивно попробуем ещё раз (но защитимся от зацикливания)
            return get_random_meme_excluding(exclude_ids)
    return None

# постоянная клавиатура внизу экрана
bottom_keyboard = ReplyKeyboardMarkup(
    [
        [KeyboardButton("🎲 Случайный Мем"), KeyboardButton("⚔️ Баттл Мемов")],
        [KeyboardButton("🖼️ Создать Мем"), KeyboardButton("📤 Предложить Мем")],
        [KeyboardButton("❓ Викторина"), KeyboardButton("👑 Топ Игроков")],
        [KeyboardButton("🏆 Топ Мемов"), KeyboardButton("⁉️ Все команды")]
    ],
    resize_keyboard=True,
    one_time_keyboard=False
)

#ПРЕДЛОЖКА
async def propose_meme_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    context.user_data["state"] = PROPOSE_MEME  # ← ЭТА СТРОКА ОБЯЗАТЕЛЬНА
    await update.message.reply_text(
        "📤 <b>ПРЕДЛОЖИТЬ МЕМ</b>\n"
        "Отправьте фотографии для предложения в галерею.\n"
        "Можно отправить несколько фото в одном сообщении!\n\n"
        "⚠️ Важно:\n"
        "- Фото должно быть в формате JPG/PNG\n"
        "- Текст добавлять не нужно (админ добавит автора)\n"
        "- Отправьте /cancel для отмены",
        parse_mode="HTML"
    )
    logger.info(f"[PROPOSE_MEME] Пользователь {update.effective_user.id} начал предложение мемов")

async def handle_proposed_photos(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if context.user_data.get("state") != PROPOSE_MEME:
        logger.debug(f"[PROPOSE_MEME] Игнорируем фото - пользователь не в режиме предложения мема. Состояние: {context.user_data.get('state')}")
        return

    user = update.effective_user
    user_id = user.id
    
    # Проверяем, есть ли фото или документ
    has_photos = bool(update.message.photo)
    has_documents = bool(
        update.message.document and 
        update.message.document.mime_type and
        update.message.document.mime_type.startswith('image/')
    )
    
    if not (has_photos or has_documents):
        await update.message.reply_text("⚠️ Пожалуйста, отправьте изображение (JPG/PNG/GIF).")
        return

    try:
        # Создаем папку пользователя
        user_proposed_dir = Path(PROPOSED_MEMES_DIR) / f"user_{user_id}"
        user_proposed_dir.mkdir(parents=True, exist_ok=True)
        saved_files = []
        timestamp = int(time.time())
        
        # Обработка одного фото (берем только самый большой размер)
        if update.message.photo:
            # Получаем фото в максимальном разрешении
            photo = update.message.photo[-1]
            file = await photo.get_file()
            filename = f"proposed_{user_id}_{timestamp}.jpg"
            filepath = user_proposed_dir / filename
            await file.download_to_drive(str(filepath))
            saved_files.append(str(filepath))
            
        # Обработка документа-изображения
        elif has_documents:
            doc = update.message.document
            file = await doc.get_file()
            ext = os.path.splitext(doc.file_name or "")[1].lower() or ".jpg"
            safe_ext = ".jpg" if ext not in [".jpg", ".jpeg", ".png", ".gif"] else ext
            filename = f"proposed_{user_id}_{timestamp}{safe_ext}"
            filepath = user_proposed_dir / filename
            await file.download_to_drive(str(filepath))
            saved_files.append(str(filepath))
            
        # Подтверждение
        await update.message.reply_text(
            f"✅ <b>УСПЕШНО!</b>\n"
            f"Сохранено {len(saved_files)} изображений.\n"
            f"Спасибо за предложение! Админ скоро проверит ваши мемы.\n"
            f"Чтобы предложить ещё, нажмите кнопку '📤 Предложить Мем' снова.",
            parse_mode="HTML"
        )
        context.user_data.clear()
        logger.info(f"[PROPOSE_MEME] Пользователь {user_id} предложил {len(saved_files)} мемов: {saved_files}")
    except Exception as e:
        logger.error(f"[PROPOSE_MEME] Ошибка при сохранении предложенных мемов: {e}", exc_info=True)
        await update.message.reply_text(
            "❌ Произошла ошибка при сохранении изображений. Попробуйте снова или отправьте меньше фото."
        )
        context.user_data.clear()

def get_all_proposed_memes():
    """Возвращает список всех предложенных мемов: [(user_id, file_path), ...]"""
    proposed_memes = []
    for user_dir in Path(PROPOSED_MEMES_DIR).iterdir():
        if not user_dir.is_dir():
            continue
            
        try:
            user_id = int(user_dir.name.split('_')[1])
        except (IndexError, ValueError):
            continue
            
        for file in user_dir.glob("*"):
            if file.is_file() and file.suffix.lower() in ['.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp']:
                proposed_memes.append((user_id, str(file)))
    
    # Сортируем по времени создания (новые первыми)
    proposed_memes.sort(key=lambda x: os.path.getctime(x[1]), reverse=True)
    return proposed_memes

def clean_proposed_memes():
    """Полная очистка папки предложенных мемов"""
    for user_dir in Path(PROPOSED_MEMES_DIR).iterdir():
        if user_dir.is_dir():
            for file in user_dir.glob("*"):
                if file.is_file():
                    try:
                        file.unlink()
                    except Exception as e:
                        logger.error(f"[CLEANUP] Не удалось удалить {file}: {e}")
            try:
                user_dir.rmdir()
            except Exception as e:
                logger.error(f"[CLEANUP] Не удалось удалить папку {user_dir}: {e}")
    logger.info("[CLEANUP] Папка предложенных мемов очищена")

async def view_proposed_memes(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Начало просмотра предложенных мемов (только для админа)"""
    query = update.callback_query
    await query.answer()
    
    if update.effective_user.id != ADMIN_USER_ID:
        await query.answer("❌ Доступ запрещен", show_alert=True)
        return
    
    proposed_memes = get_all_proposed_memes()
    
    if not proposed_memes:
        await query.edit_message_text(
            "📭 <b>НЕТ ПРЕДЛОЖЕННЫХ МЕМОВ</b>\n\n"
            "Пользователи пока ничего не предложили.",
            parse_mode="HTML"
        )
        return
    
    # Инициализация состояния просмотра
    context.user_data["viewing_proposed_memes"] = {
        "index": 0,
        "total": len(proposed_memes),
        "memes": proposed_memes
    }
    
    await send_proposed_meme_page(update, context, edit=False)
    logger.info(f"[ADMIN] Админ {update.effective_user.id} начал просмотр предложенных мемов ({len(proposed_memes)} шт)")

async def send_proposed_meme_page(update: Update, context: ContextTypes.DEFAULT_TYPE, edit=True):
    state = context.user_data.get("viewing_proposed_memes")
    if not state:
        return

    idx = state["index"]
    memes = state["memes"]
    total = state["total"]

    if total == 0:
        text = "✅ <b>ВСЕ ПРЕДЛОЖЕННЫЕ МЕМЫ ОБРАБОТАНЫ</b>"
        if edit and update.callback_query:
            await update.callback_query.message.edit_text(text, parse_mode="HTML")
        else:
            # Если это вызов через команду (редко), можно использовать bot.send_message
            await context.bot.send_message(
                chat_id=update.effective_chat.id,
                text=text,
                parse_mode="HTML"
            )
        context.user_data.pop("viewing_proposed_memes", None)
        return

    user_id, file_path = memes[idx]

    if not os.path.exists(file_path):
        logger.warning(f"[ADMIN] Файл не найден: {file_path}")
        state["index"] = min(idx + 1, total - 1)
        await send_proposed_meme_page(update, context, edit)
        return

    # --- Кнопки ---
    buttons = []
    if idx > 0:
        buttons.append(InlineKeyboardButton("⬅️ Назад", callback_data="prop_prev"))
    buttons.append([
        InlineKeyboardButton("✅ Принять", callback_data="prop_accept"),
        InlineKeyboardButton("❌ Отклонить", callback_data="prop_reject")
    ])
    if idx < total - 1:
        buttons.append([InlineKeyboardButton("Вперёд ➡️", callback_data="prop_next")])
    buttons.append([InlineKeyboardButton("❌ Закрыть", callback_data="prop_close")])
    reply_markup = InlineKeyboardMarkup(buttons)

    caption = (
        f"📤 <b>ПРЕДЛОЖЕННЫЙ МЕМ</b> {idx + 1}/{total}\n"
        f"👤 <b>Пользователь:</b> ID {user_id}\n"
        f"📁 <b>Файл:</b> {os.path.basename(file_path)}\n"
        f"📏 <b>Размер:</b> {os.path.getsize(file_path) // 1024} КБ"
    )

    try:
        with open(file_path, "rb") as photo:
            if edit and update.callback_query:
                # Редактируем медиа в существующем сообщении
                await update.callback_query.message.edit_media(
                    media=InputMediaPhoto(photo, caption=caption, parse_mode="HTML"),
                    reply_markup=reply_markup
                )
            else:
                # Отправляем новое сообщение
                await context.bot.send_photo(
                    chat_id=update.effective_chat.id,
                    photo=photo,
                    caption=caption,
                    reply_markup=reply_markup,
                    parse_mode="HTML"
                )
    except Exception as e:
        logger.error(f"[ADMIN] Ошибка отправки предложенного мема {file_path}: {e}")
        fallback_text = (
            f"❌ <b>ОШИБКА ЗАГРУЗКИ</b>\n"
            f"Не удалось показать мем {os.path.basename(file_path)}\n"
            f"ID: {user_id} | Файл: {file_path}"
        )
        if edit and update.callback_query:
            await update.callback_query.message.edit_text(
                fallback_text,
                reply_markup=reply_markup,
                parse_mode="HTML"
            )
        else:
            await context.bot.send_message(
                chat_id=update.effective_chat.id,
                text=fallback_text,
                reply_markup=reply_markup,
                parse_mode="HTML"
            )

async def handle_proposed_meme_actions(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка действий с предложенными мемами"""
    query = update.callback_query
    await query.answer()
    data = query.data
    state = context.user_data.get("viewing_proposed_memes")
    
    if not state:
        await query.answer("❌ Сессия просмотра завершена", show_alert=True)
        try:
            await query.message.delete()
        except Exception as e:
            logger.warning(f"[ADMIN] Не удалось удалить сообщение: {e}")
            if query.message.text:
                await query.message.edit_text("❌ Сессия просмотра завершена.")
        return
    
    idx = state["index"]
    if idx >= len(state["memes"]):
        await query.answer("❌ Нет больше мемов для просмотра", show_alert=True)
        context.user_data.pop("viewing_proposed_memes", None)
        try:
            await query.message.delete()
        except:
            await query.message.edit_text("❌ Сессия просмотра завершена.")
        return
    
    user_id, file_path = state["memes"][idx]
    
    if data == "prop_prev":
        state["index"] = max(0, idx - 1)
        await send_proposed_meme_page(update, context, edit=True)
        return
    elif data == "prop_next":
        state["index"] = min(state["total"] - 1, idx + 1)
        await send_proposed_meme_page(update, context, edit=True)
        return
    elif data == "prop_close":
        context.user_data.pop("viewing_proposed_memes", None)
        try:
            await query.message.delete()
        except Exception as e:
            logger.warning(f"[ADMIN] Не удалось удалить сообщение при закрытии: {e}")
        logger.info(f"[ADMIN] Админ {update.effective_user.id} закрыл просмотр предложенных мемов")
        return
    elif data in ["prop_accept", "prop_reject"]:
        action = "accept" if data == "prop_accept" else "reject"
        current_index = idx
        current_total = state["total"]
        
        try:
            if action == "accept":
                # Переносим файл в основную папку
                MEMES_DIR = "memes"
                Path(MEMES_DIR).mkdir(exist_ok=True)
                ext = os.path.splitext(file_path)[1]
                timestamp = int(time.time())
                unique_id = uuid.uuid4().hex[:6]
                
                try:
                    user = await context.bot.get_chat(user_id)
                    author_name = user.first_name or f"user_{user_id}"
                    author = f"@{user.username}" if user.username else author_name
                except:
                    author = f"user_{user_id}"
                
                sanitized_author = re.sub(r'[\\/*?:"<>|\s]', '_', author.replace("@", ""))
                filename = f"approved_{sanitized_author}_{timestamp}_{unique_id}{ext}"
                output_path = os.path.join(MEMES_DIR, filename)
                
                # Копируем файл
                shutil.copy2(file_path, output_path)
                
                # Сохраняем в БД
                conn = sqlite3.connect("bot.db")
                cursor = conn.cursor()
                cursor.execute("INSERT INTO memes (path, tag) VALUES (?, ?)", (output_path, author))
                conn.commit()
                conn.close()
                
                # Уведомление пользователя
                try:
                    await context.bot.send_message(
                        chat_id=user_id,
                        text=f"🎉 <b>ВАШ МЕМ ПРИНЯТ!</b>\n"
                             f"Ваше предложение добавлено в галерею бота!\n"
                             f"Посмотреть его можно через кнопку '🎲 Случайный Мем'",
                        parse_mode="HTML"
                    )
                except Exception as e:
                    logger.warning(f"[NOTIFY] Не удалось уведомить пользователя {user_id}: {e}")
                
                msg = "✅ Мем принят и добавлен в галерею!"
                logger.info(f"[ADMIN] Мем принят: {file_path} -> {output_path} | Пользователь: {user_id}")
            else:  # reject
                msg = "❌ Мем отклонен."
                logger.info(f"[ADMIN] Мем отклонен: {file_path} | Пользователь: {user_id}")
            
            # Удаляем исходный файл
            if os.path.exists(file_path):
                try:
                    os.remove(file_path)
                    logger.info(f"[ADMIN] Файл удален: {file_path}")
                except Exception as e:
                    logger.error(f"[ADMIN] Не удалось удалить файл {file_path}: {e}")
            
            # Обновляем список мемов
            proposed_memes = get_all_proposed_memes()
            state["memes"] = proposed_memes
            state["total"] = len(proposed_memes)
            
            # Если больше нет мемов
            if state["total"] == 0:
                context.user_data.pop("viewing_proposed_memes", None)
                clean_proposed_memes()
                try:
                    await query.edit_message_text(
                        "✅ <b>ВСЕ ПРЕДЛОЖЕННЫЕ МЕМЫ ОБРАБОТАНЫ</b>\n"
                        "Папка с предложенными мемами очищена автоматически.",
                        parse_mode="HTML"
                    )
                except Exception as e:
                    logger.warning(f"[ADMIN] Не удалось отредактировать сообщение: {e}")
                    # Попробуем отправить новое сообщение
                    try:
                        await context.bot.send_message(
                            chat_id=update.effective_chat.id,
                            text="✅ <b>ВСЕ ПРЕДЛОЖЕННЫЕ МЕМЫ ОБРАБОТАНЫ</b>\n"
                                 "Папка с предложенными мемами очищена автоматически.",
                            parse_mode="HTML"
                        )
                        await query.message.delete()
                    except Exception as e2:
                        logger.error(f"[ADMIN] Полный провал при отправке сообщения: {e2}")
                logger.info(f"[ADMIN] Все предложенные мемы обработаны админом {update.effective_user.id}")
                return
            
            # Корректируем индекс
            if current_index >= state["total"]:
                state["index"] = max(0, state["total"] - 1)
            
            # Отправляем подтверждение и обновляем страницу
            await query.answer(msg, show_alert=True)
            await send_proposed_meme_page(update, context, edit=True)
            
        except Exception as e:
            logger.error(f"[ADMIN] Ошибка при обработке мема: {e}", exc_info=True)
            await query.answer("❌ Ошибка при обработке мема", show_alert=True)
            # В случае ошибки все равно обновляем список
            proposed_memes = get_all_proposed_memes()
            state["memes"] = proposed_memes
            state["total"] = len(proposed_memes)
            
            if state["total"] == 0:
                context.user_data.pop("viewing_proposed_memes", None)
                try:
                    await query.edit_message_text("⚠️ Произошла ошибка, но все мемы обработаны.")
                except:
                    await context.bot.send_message(
                        chat_id=update.effective_chat.id,
                        text="⚠️ Произошла ошибка, но все мемы обработаны."
                    )
                    await query.message.delete()
                return
                
            if current_index >= state["total"]:
                state["index"] = max(0, state["total"] - 1)
            
            try:
                await send_proposed_meme_page(update, context, edit=True)
            except Exception as e2:
                logger.error(f"[ADMIN] Ошибка при обновлении страницы после ошибки: {e2}")
                try:
                    await query.message.delete()
                except:
                    pass
                await context.bot.send_message(
                    chat_id=update.effective_chat.id,
                    text="❌ Критическая ошибка при обработке. Попробуйте перезапустить просмотр."
                )

# КОМАНДЫ

#start
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    
    user_id = update.effective_user.id
    with sqlite3.connect("bot.db") as conn:
        cursor = conn.cursor()
        cursor.execute("INSERT OR IGNORE INTO subscribers (user_id) VALUES (?)", (user_id,))
        conn.commit()

    await update.message.reply_text(
        "Ты подписан на рассылку!\n\n"
        "Выбери действие из меню ниже:",
        reply_markup=bottom_keyboard
    )

#help
async def help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    user_id = update.effective_user.id
    
    # Общие команды для всех пользователей
    text = (
        "Вот что я умею:\n"
        "/start - поздороваться\n"
        "/help - показать это сообщение\n"
        "/menu - открыть меню\n"
        "/top - топ игроков\n"
        "/memes - количество мемов на текущий момент\n"
        "/propose - предложить мем в галерею\n"
        "\n⚔️ Мем-баттл:\n"
        "/battle - начать баттл между двумя мемами\n"
        "/topmemes - показать топ-10 мемов\n"
        "/bestmeme - показать самый популярный мем\n"
        "/cancel - отмена операции\n"
        "Скоро будет больше команд\n"
    )
    
    # Админские команды только для админа (ID: 973198554)
    if user_id == ADMIN_USER_ID:
        text += (
            "\n\n"
            "👑 Только для админа:\n"
            "/admenu - админ меню\n"
            "/clean_memes - очистить БД от битых записей\n"
            "/addq - добавить вопрос\n"
            "/view_questions - посмотреть все вопросы\n"
            "/delete_question <ID> - удалить вопрос\n"
            "/addmeme - добавление мемов\n"
            "/logs - получить список логов пользователей\n"
        )
    
    await update.message.reply_text(text)

#top
async def top(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    top_players = get_top_players()

    if not top_players:
        await update.message.reply_text("Пока никто не набрал очков((")
        return

    text = "топ игроков:\n\n"
    for i, (name, score) in enumerate(top_players, start=1):
        text += f"{i}. {name} - {score} очков\n"

    await update.message.reply_text(text)

async def send_quiz(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = get_random_question()
    if not q:
        await update.message.reply_text("🤷‍♂️ В базе нет вопросов.")
        return

    context.user_data["correct_answer"] = q["answer"]

    buttons = [
        InlineKeyboardButton(opt, callback_data=f"answer_{opt}")
        for opt in q["options"]
        if opt  
    ]
    
    if not buttons:
        await update.message.reply_text("⚠️ Вопрос не имеет вариантов ответа")
        return

    markup = InlineKeyboardMarkup.from_column(buttons)

    await update.message.reply_text(
        f"❓ {q['question']}",
        reply_markup=markup
    )
    logger.info(f"[QUIZ] Отправлен вопрос ID {q['id']} пользователю {update.effective_user.id}")

async def send_random_meme(update: Update, context: ContextTypes.DEFAULT_TYPE, is_inline=False):
    recent_memes = context.user_data.get("recent_memes", [])

    # Получаем новый мем, исключая последние 2
    meme = get_random_meme_excluding(recent_memes)

    if not meme:
        # Если не нашлось — сбросим ограничение и попробуем любым
        meme = get_random_meme_excluding([])

    if not meme:
        message = "🤷‍♂️ В базе пока нет мемов. Создайте свой первый мем через кнопку '🖼️ Создать Мем'!"
        target = update.callback_query if is_inline else update.message
        await (target.edit_message_text if is_inline else target.reply_text)(message)
        return

    try:
        caption = f"🎭 Автор: {meme['author']}"
        with open(meme['path'], 'rb') as photo_file:
            if is_inline:
                await update.callback_query.message.reply_photo(photo=photo_file, caption=caption)
                await update.callback_query.answer()
            else:
                await update.message.reply_photo(photo=photo_file, caption=caption)

        # Обновляем историю: добавляем ID мема, оставляем только последние 2
        recent_memes.append(meme["id"])
        context.user_data["recent_memes"] = recent_memes[-2:]  # хранить только последние 2

        logger.info(f"[RANDOM_MEME] Отправлен мем ID {meme['id']} от {meme['author']}")
    except Exception as e:
        logger.error(f"Ошибка при отправке мема {meme.get('path', 'UNKNOWN')}: {e}")

        # Удаляем проблемную запись из БД
        conn = sqlite3.connect("bot.db")
        cursor = conn.cursor()
        cursor.execute("DELETE FROM memes WHERE id = ?", (meme["id"],))
        conn.commit()
        conn.close()

        msg = "💥 Ошибка при отправке мема. Возможно, файл был удалён. Попробуйте ещё раз."
        target = update.callback_query if is_inline else update.message
        await (target.edit_message_text if is_inline else target.reply_text)(msg)

async def handle_admin_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    state = context.user_data.get("state")
    if state not in [ADD_QUESTION, ADD_OPTION1, ADD_OPTION2, ADD_OPTION3, ADD_OPTION4, ADD_ANSWER]:
        return  

    if update.effective_user.id != ADMIN_USER_ID:
        logger.warning(f"[ADMIN] Не админ {update.effective_user.id} пытается использовать FSM")
        await update.message.reply_text("❌ У вас нет прав.")
        context.user_data.clear()
        return

    q_data = context.user_data.get("question_data", {})
    text = update.message.text.strip()

    if state == ADD_QUESTION:
        q_data["question"] = text
        context.user_data["question_data"] = q_data
        await update.message.reply_text("➡ Введите вариант 1:")
        context.user_data["state"] = ADD_OPTION1

    elif state == ADD_OPTION1:
        q_data["option1"] = text
        context.user_data["question_data"] = q_data
        await update.message.reply_text("➡ Введите вариант 2:")
        context.user_data["state"] = ADD_OPTION2

    elif state == ADD_OPTION2:
        q_data["option2"] = text
        context.user_data["question_data"] = q_data
        await update.message.reply_text("➡ Введите вариант 3:")
        context.user_data["state"] = ADD_OPTION3

    elif state == ADD_OPTION3:
        q_data["option3"] = text
        context.user_data["question_data"] = q_data
        await update.message.reply_text("➡ Введите вариант 4:")
        context.user_data["state"] = ADD_OPTION4

    elif state == ADD_OPTION4:
        q_data["option4"] = text
        context.user_data["question_data"] = q_data
        await update.message.reply_text(
            "✅ Варианты получены. Теперь введите правильный ответ (точно как в одном из вариантов):\n"
            f"1. {q_data['option1']}\n"
            f"2. {q_data['option2']}\n"
            f"3. {q_data['option3']}\n"
            f"4. {q_data['option4']}"
        )
        context.user_data["state"] = ADD_ANSWER

    elif state == ADD_ANSWER:
        options = [q_data["option1"], q_data["option2"], q_data["option3"], q_data["option4"]]
        if text not in options:
            await update.message.reply_text(
                "⚠ Ответ должен точно совпадать с одним из вариантов.\n"
                "Попробуйте ещё раз (скопируйте текст из списка):"
            )
            return

        q_data["answer"] = text

        add_question(
            q_data["question"],
            [q_data["option1"], q_data["option2"], q_data["option3"], q_data["option4"]],
            q_data["answer"]
        )

        await update.message.reply_text(
            "🎉 Вопрос успешно добавлен!\n\n"
            f"❓ {q_data['question']}\n"
            f"1️⃣ {q_data['option1']}\n"
            f"2️⃣ {q_data['option2']}\n"
            f"3️⃣ {q_data['option3']}\n"
            f"4️⃣ {q_data['option4']}\n"
            f"✅ Ответ: {q_data['answer']}"
        )

        context.user_data.clear()

async def handle_bottom_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.pop("state", None)
    context.user_data.pop("question_data", None)
    text = update.message.text.strip()
    
    if "🎲 Случайный Мем" in text:
        await send_random_meme(update, context)
    elif "⚔️ Баттл Мемов" in text:
        await start_meme_battle(update, context)
    elif "🏆 Топ Мемов" in text:
        await show_top_memes(update, context)
    elif "🖼️ Создать Мем" in text:
        context.user_data.pop("wait_for_photo", None)
        context.user_data.pop("wait_for_text", None)
        await update.message.reply_text("Отправь мне картинку для мема")
        context.user_data["wait_for_photo"] = True
    elif "❓ Викторина" in text:
        await send_quiz(update, context)
    elif "👑 Топ Игроков" in text:
        await top(update, context)
    elif "⁉️ Все команды" in text:
        await help(update, context)
    elif "📤 Предложить Мем" in text:
        await propose_meme_start(update, context)
    else:
        return

async def send_daily_meme(app_instance):
    with sqlite3.connect("bot.db") as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT user_id FROM subscribers")
        users = cursor.fetchall()

    meme_folder = "memes"

    if not os.path.exists(meme_folder):
        logger.warning("Папка memes не существует")
        return

    meme_files = [f for f in os.listdir(meme_folder) if f.lower().endswith(('.png', '.jpg', '.jpeg', '.gif'))]

    if not meme_files:
        logger.warning("Нет мемов для отправки")
        return

    random_meme = random.choice(meme_files)

    for (user_id,) in users:
        try:
            with open(os.path.join(meme_folder, random_meme), "rb") as photo_file:
                await app_instance.bot.send_photo(chat_id=user_id, photo=photo_file)
        except Exception as e:
            logger.error(f"Ошибка при отправке мема пользователю {user_id}: {e}")

async def echo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_text = update.message.text.lower()

    if "привет" in user_text:
        await update.message.reply_text("Привет крутой писюнчик!")
    else:
        await update.message.reply_text(f"🤔 Я не понимаю команду '{user_text}'. Нажмите /help для помощи.")

#кнопки
keyboard = [
    [InlineKeyboardButton("🎲 Случайный Мем", callback_data="random_meme"),
     InlineKeyboardButton("🖼️ Создать Мем", callback_data="create_meme")],
    [InlineKeyboardButton("❓ Викторина", callback_data="quiz"),
     InlineKeyboardButton("👑 Топ Игроков", callback_data="top")]
]

menu = InlineKeyboardMarkup(keyboard)

async def admin_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Открывает админ-меню"""
    if update.effective_user.id != ADMIN_USER_ID:
        await update.message.reply_text("❌ Эта команда доступна только администратору.")
        return
    # Очищаем состояние
    context.user_data.clear()
    keyboard = [
       [InlineKeyboardButton("🗑 Очистка мемов", callback_data=CLEAN_MEMES),
        InlineKeyboardButton("🖼️ Добавить мем", callback_data=ADD_MEME)],
        [InlineKeyboardButton("❓ Добавить вопрос", callback_data=ADD_QUESTION),
         InlineKeyboardButton("👁️ Просмотр вопросов", callback_data=VIEW_QUESTIONS)],
        [InlineKeyboardButton("📸 Просмотреть мемы", callback_data=SHOW_MEMES),  # Новая кнопка
         InlineKeyboardButton("📤 Просмотреть предложки", callback_data="view_proposed_memes")],
        [InlineKeyboardButton("📜 Логи пользователей", callback_data=VIEW_LOGS)]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(
        "👨‍💻 <b>АДМИН МЕНЮ</b>\nВыбери действие:",
        reply_markup=reply_markup,
        parse_mode="HTML"
    )
    logger.info(f"[ADMIN_MENU] Админ {update.effective_user.id} открыл админ-меню")

async def handle_admin_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка кнопок админ-меню"""
    query = update.callback_query
    await query.answer()
    data = query.data
    if data == CLEAN_MEMES:
        await clean_memes_db(update, context)
    elif data == ADD_MEME:
        await add_meme_start(update, context)
    elif data == ADD_QUESTION:
        await add_question_start(update, context)
    elif data == VIEW_QUESTIONS:
        await view_questions(update, context)
    elif data == VIEW_LOGS:
        await show_logs_list(update, context)
    elif data == SHOW_MEMES:  # Новый обработчик
        await view_memes_start(update, context)
        # Важно: удаляем сообщение меню после перехода
        try:
            await query.message.delete()
        except Exception as e:
            logger.warning(f"[ADMIN_MENU] Не удалось удалить сообщение меню: {e}")
    else:
        await query.edit_message_text("❌ Неизвестная команда.")
        logger.warning(f"[ADMIN_MENU] Неизвестный callback: {data}")

async def menu_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Выбери что хочешь сделать:",
        reply_markup=menu
    )

async def handle_buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data

    if data == "random_meme":
        await send_random_meme(update, context, is_inline=True)
    elif data == "create_meme":
        await query.edit_message_text("Отправь мне картинку для мема")
        context.user_data["wait_for_photo"] = True
    elif data == "quiz":
        await send_quiz_from_inline(update, context) 
    elif data == "top":
        top_players = get_top_players()

        if not top_players:
            await query.edit_message_text("Пока никто не набрал очков((")
            return

        text = "топ игроков:\n\n"
        for i, (name, score) in enumerate(top_players, start=1):
            text += f"{i}. {name} - {score} очков\n"

        await query.edit_message_text(text)
    elif data.startswith("answer_"):
        await check_answer(update, context, data)

async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    current_state = context.user_data.get("state")
    if current_state in [PROPOSE_MEME, ADD_MEME_PHOTO]:
        logger.info(f"[HANDLE_PHOTO] Пропускаем обработку: пользователь в состоянии {current_state}")
        return

    if "state" in context.user_data and not context.user_data.get("wait_for_photo", False):
        context.user_data.clear()
        logger.info("[RESET] Сброшены состояния из-за неожиданного фото")

    if not context.user_data.get("wait_for_photo"):
        await update.message.reply_text("Сначала нажмите '🖼️ Создать Мем' в меню")
        return

    if not update.message.photo:
        await update.message.reply_text("Пожалуйста, отправь фото.")
        return

    user_id = update.effective_user.id
    temp_dir = get_user_temp_dir(user_id)
    temp_dir.mkdir(parents=True, exist_ok=True)
    temp_path = temp_dir / "meme.jpg"

    photo = update.message.photo[-1]
    file = await photo.get_file()
    await file.download_to_drive(temp_path)

    # Сохраняем временные данные
    context.user_data["wait_for_photo"] = False
    context.user_data["temp_dir"] = str(temp_dir)

    # Предлагаем выбор позиции
    keyboard = [
        [
            InlineKeyboardButton("🔝 Сверху", callback_data="pos_top"),
            InlineKeyboardButton("🔻 Снизу", callback_data="pos_bottom")
        ]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(
        "✅ Фото получено.\nВыбери, куда разместить текст:",
        reply_markup=reply_markup
    )
    logger.info(f"[MEME] Временная папка создана: {temp_dir}")

async def handle_text_position(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data

    if data not in ("pos_top", "pos_bottom"):
        return

    position = "top" if data == "pos_top" else "bottom"
    context.user_data["text_position"] = position
    context.user_data["wait_for_text"] = True

    await query.edit_message_text(
        f"🔤 Текст будет размещён: {'сверху' if position == 'top' else 'снизу'}.\n"
        "Напиши текст для мема:"
    )
    logger.info(f"[MEME] Пользователь {update.effective_user.id} выбрал позицию: {position}")

async def handle_meme_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.user_data.get("wait_for_text"):
        return

    user_id = update.effective_user.id
    temp_dir_str = context.user_data.get("temp_dir")
    if not temp_dir_str:
        await update.message.reply_text("❌ Сессия создания мема нарушена. Попробуйте заново.")
        context.user_data.clear()
        return

    temp_dir = Path(temp_dir_str)
    input_image_path = temp_dir / "meme.jpg"

    # Проверка наличия фото
    if not input_image_path.exists():
        await update.message.reply_text("❌ Фото не найдено. Попробуйте начать заново.")
        _cleanup_temp(temp_dir)
        context.user_data.clear()
        return

    MEMES_DIR = "memes"
    Path(MEMES_DIR).mkdir(exist_ok=True)

    user = update.message.from_user
    raw_username = user.first_name or f"user_{user.id}"
    sanitized_name = re.sub(r'[\\/*?:"<>|\s]', '_', raw_username)
    sanitized_name = re.sub(r'_+', '_', sanitized_name).strip('_')[:30]
    if not sanitized_name:
        sanitized_name = f"user_{user.id}"

    timestamp = int(time.time())
    unique_id = uuid.uuid4().hex[:6]
    unique_filename = f"meme_{sanitized_name}_{timestamp}_{unique_id}.jpg"
    output_path = os.path.join(MEMES_DIR, unique_filename)

    text = update.message.text or ""

    try:
        # 🔒 Открываем изображение в with-блоке (чтобы гарантированно закрыть файл!)
        with Image.open(input_image_path) as img:
            orig_mode = img.mode
            width, height = img.size
            logger.info(f"[MEME] Обработка изображения: user={user_id}, mode={orig_mode}, size=({width},{height})")

            if img.mode not in ("RGBA", "RGB"):
                img = img.convert("RGBA")

            text_layer = Image.new("RGBA", img.size, (255, 255, 255, 0))
            draw = ImageDraw.Draw(text_layer)

            # Шрифт
            font_path = "Impact.ttf"
            font_size = max(28, int(width * 0.10))
            try:
                font = ImageFont.truetype(font_path, size=font_size)
            except Exception as e:
                logger.warning(f"Не удалось загрузить шрифт: {e}, используем стандартный")
                font = ImageFont.load_default()

            # Разбивка текста на строки
            max_text_width = int(width * 0.9)
            words = text.split()
            lines = []
            if words:
                line = ""
                for w in words:
                    test = line + " " + w if line else w
                    bbox = draw.textbbox((0, 0), test, font=font)
                    test_w = bbox[2] - bbox[0]
                    if test_w <= max_text_width:
                        line = test
                    else:
                        if line:
                            lines.append(line)
                        line = w
                if line:
                    lines.append(line)
            else:
                lines = [""]

            # Вычисление размеров текста
            line_height = draw.textbbox((0, 0), "Ay", font=font)[3]  # высота строки
            total_text_height = line_height * len(lines)
            margin = int(min(width, height) * 0.03)

            # Позиция текста (top / bottom)
            position = context.user_data.get("text_position", "bottom")
            if position == "top":
                y = margin
            else:  # "bottom"
                y = height - total_text_height - margin

            # 🔥 ОБЯЗАТЕЛЬНО: определяем outline_range ДО цикла!
            outline_range = max(1, int(font_size * 0.06))

            # Отрисовка каждой строки
            for i, line in enumerate(lines):
                line_width = draw.textbbox((0, 0), line, font=font)[2]
                line_x = (width - line_width) // 2
                line_y = y + i * line_height

                # Тень (чёрный контур)
                for dx in range(-outline_range, outline_range + 1):
                    for dy in range(-outline_range, outline_range + 1):
                        if dx == 0 and dy == 0:
                            continue
                        draw.text((line_x + dx, line_y + dy), line, font=font, fill=(0, 0, 0, 255))

                # Белый текст
                draw.text((line_x, line_y), line, font=font, fill=(255, 255, 255, 255))

            # Наложение слоёв и сохранение
            combined = Image.alpha_composite(img.convert("RGBA"), text_layer)
            final = combined.convert("RGB")
            final.save(output_path, format="JPEG", quality=95, optimize=True)

        # ✅ Здесь img уже закрыт — файл input_image_path свободен

        # Сохранение в БД
        conn = sqlite3.connect("bot.db")
        cursor = conn.cursor()
        cursor.execute("INSERT INTO memes (path, tag) VALUES (?, ?)", (output_path, sanitized_name))
        conn.commit()
        conn.close()

        # Отправка результата
        with open(output_path, "rb") as photo_file:
            await update.message.reply_photo(
                photo=photo_file,
                caption=f"✅ Мем от @{user.username or sanitized_name} готов!"
            )

        logger.info(f"[MEME] Успешно создан мем: {output_path} | Пользователь: {user_id} | Позиция: {position}")

    except Exception as e:
        logger.exception(f"[MEME] Ошибка при создании мема (пользователь {user_id})")
        await update.message.reply_text("💥 Произошла ошибка при создании мема. Попробуйте снова.")
    finally:
        # Очистка состояний
        context.user_data.pop("wait_for_text", None)
        context.user_data.pop("wait_for_photo", None)
        context.user_data.pop("temp_dir", None)
        context.user_data.pop("text_position", None)

        # Удаляем временную папку (вне with-блока — файлы уже закрыты)
        _cleanup_temp(temp_dir)

async def send_quiz_from_inline(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Для InlineKeyboard"""
    q = get_random_question()
    if not q:
        await update.callback_query.edit_message_text("Нет вопросов в базе.")
        return

    context.user_data["correct_answer"] = q["answer"]

    buttons = [
        InlineKeyboardButton(opt, callback_data=f"answer_{opt}")
        for opt in q["options"]
    ]
    markup = InlineKeyboardMarkup.from_column(buttons)

    await update.callback_query.edit_message_text(
        q["question"],
        reply_markup=markup
    )

async def check_answer(update: Update, context: ContextTypes.DEFAULT_TYPE, data: str):
    query = update.callback_query
    selected = data.replace("answer_", "")
    correct = context.user_data.get("correct_answer")

    if not correct:
        await query.edit_message_text("❌ Сессия викторины истекла. Начните заново.")
        return

    if selected == correct:
        user_id = query.from_user.id
        name = query.from_user.first_name
        update_score(user_id, name, 10)
        await query.edit_message_text(f"✅ Правильно, бля! +10 очков")
    else:
        await query.edit_message_text(f"❌ Даун. Правильный ответ: {correct}")
    
    context.user_data.pop("correct_answer", None)

init_db()

async def on_startup(app):
    await app.bot.delete_webhook(drop_pending_updates=True)
    
    scheduler = AsyncIOScheduler()
    scheduler.add_job(send_daily_meme, CronTrigger(hour="*/2"), args=(app,))
    scheduler.start()
    logger.info("🔁 Scheduler запущен!")

app = ApplicationBuilder().token(BOT_TOKEN).build()

app.post_init = on_startup

app.add_handler(MessageHandler(filters.ALL, debug_all), group=-1)

app.add_handler(CommandHandler("start", start), group=0)
app.add_handler(CommandHandler("help", help), group=0)
app.add_handler(CommandHandler("menu", menu_handler), group=0)
app.add_handler(CommandHandler("admenu", admin_menu), group=0)
app.add_handler(CommandHandler("top", top), group=0)
app.add_handler(CommandHandler("addq", add_question_start), group=0)
app.add_handler(CommandHandler("memes", show_memes_count), group=0)
app.add_handler(CommandHandler("clean_memes", clean_memes_db), group=0)
app.add_handler(CommandHandler("view_questions", view_questions), group=0)
app.add_handler(CommandHandler("delete_question", delete_question_command), group=0)
app.add_handler(CommandHandler("addmeme", add_meme_start), group=0)
app.add_handler(CommandHandler("logs", show_logs_list), group=0)
app.add_handler(CommandHandler("cancel", cancel_operation), group=0)
app.add_handler(CommandHandler("view_memes", view_memes_start), group=0)
app.add_handler(CommandHandler("propose", propose_meme_start), group=0)
app.add_handler(CommandHandler("battle", start_meme_battle), group=0)
app.add_handler(CommandHandler("battle", start_meme_battle), group=0)
app.add_handler(CommandHandler("topmemes", show_top_memes), group=0)
app.add_handler(
    MessageHandler(
        filters.TEXT & filters.ChatType.PRIVATE & filters.Regex(r'^confirm$'),
        confirm_clean_memes
    ),
    group=2
)

app.add_handler(
    MessageHandler(
        (filters.PHOTO | filters.Document.IMAGE) & filters.ChatType.PRIVATE,
        handle_proposed_photos
    ),
    group=2
)

app.add_handler(CallbackQueryHandler(
    send_logfile,
    pattern="^send_logfile_"
), group=5)

app.add_handler(CallbackQueryHandler(
    close_logs,
    pattern="^close_logs$"
), group=5)

app.add_handler(CallbackQueryHandler(
    view_proposed_memes,
    pattern="^view_proposed_memes$"
), group=5)

app.add_handler(
    CallbackQueryHandler(
        handle_proposed_meme_actions,
        pattern=r"^prop_(prev|next|accept|reject|close)$"
    ),
    group=5
)

app.add_handler(CallbackQueryHandler(
    handle_battle_choice,
    pattern=r"^battle_choose_\d+$|^new_battle$"
), group=5)

app.add_handler(CallbackQueryHandler(handle_admin_menu, pattern=f"^{CLEAN_MEMES}|^{ADD_MEME}|^{ADD_QUESTION}|^{VIEW_QUESTIONS}|^{VIEW_LOGS}|^{SHOW_MEMES}$"), group=5)

app.add_handler(MessageHandler(
    filters.TEXT & (~filters.COMMAND),
    handle_meme_text
), group=3)

# Обновите фильтр, добавив новые кнопки
app.add_handler(MessageHandler(
    filters.Text([
        "🎲 Случайный Мем", 
        "⚔️ Баттл Мемов",
        "🖼️ Создать Мем", 
        "🏆 Топ Мемов",
        "❓ Викторина", 
        "👑 Топ Игроков",
        "⁉️ Все команды",
        "📤 Предложить Мем"
    ]), 
    handle_bottom_menu
), group=2)

app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_admin_input), group=1)
app.add_handler(MessageHandler(filters.ALL, log_user_activity), group=-4)
app.add_handler(CallbackQueryHandler(log_user_activity), group=-4)
app.add_handler(
    MessageHandler(
        filters.PHOTO & filters.ChatType.PRIVATE,
        handle_add_meme_photo
    ),
    group=1
)

app.add_handler(CallbackQueryHandler(
    handle_text_position,
    pattern="^pos_(top|bottom)$"
), group=4)

app.add_handler(CallbackQueryHandler(handle_buttons), group=5)

app.add_handler(
    CallbackQueryHandler(
        handle_view_meme_navigation,
        pattern=r"^view_meme_(prev|next|close)$|^delete_meme_\d+$"
    ),
    group=6  # важно: группа >5, чтобы сработало ДО handle_buttons (group=5)
)

app.add_handler(MessageHandler(filters.PHOTO, handle_photo), group=6)

if __name__ == "__main__":
    app.run_polling()