"""
Модуль для обработки команд Telegram-бота.

Этот модуль содержит обработчики (хэндлеры) для всех команд бота:
- /start - приветствие пользователя
- /add - добавление новой задачи (многошаговый процесс)
- /list - вывод списка задач в чат
- /list_csv - отправка списка задач в формате CSV
"""

import csv
import io
from datetime import datetime
from aiogram import Router, F
from aiogram.types import Message, BufferedInputFile
from aiogram.filters import Command

from database import add_task, list_tasks, get_all_tasks_for_csv

# Создаём роутер для группировки обработчиков команд
router = Router()

# Словарь для хранения состояния пользователей при добавлении задачи
# Ключ - user_id, значение - словарь с данными задачи
user_states = {}


def is_waiting_topic(message: Message) -> bool:
    """Проверяет, ожидает ли пользователь ввода темы."""
    user_id = message.from_user.id
    return (user_id in user_states and 
            user_states[user_id].get('step') == 'waiting_topic')


def is_waiting_text(message: Message) -> bool:
    """Проверяет, ожидает ли пользователь ввода текста задачи."""
    user_id = message.from_user.id
    return (user_id in user_states and 
            user_states[user_id].get('step') == 'waiting_text')


@router.message(Command("start"))
async def cmd_start(message: Message):
    """
    Обработчик команды /start.
    
    Приветствует пользователя и объясняет, как использовать бота.
    
    Args:
        message: Объект сообщения от пользователя
    """
    welcome_text = (
        "👋 Привет! Я бот для командной работы и управления задачами.\n\n"
        "📋 Доступные команды:\n"
        "/add - добавить новую задачу (бот запросит тему и описание)\n"
        "/list - показать все задачи\n"
        "/list_csv - получить список задач в формате CSV\n\n"
        "Начните с команды /add, чтобы добавить свою первую задачу!"
    )
    await message.answer(welcome_text)


@router.message(Command("add"))
async def cmd_add(message: Message):
    """
    Обработчик команды /add.
    
    Начинает многошаговый процесс добавления задачи:
    1. Запрашивает тему задачи
    2. Затем запрашивает описание задачи
    
    Args:
        message: Объект сообщения от пользователя
    """
    user_id = message.from_user.id
    
    # Инициализируем состояние для пользователя
    user_states[user_id] = {
        'step': 'waiting_topic',
        'username': message.from_user.username if message.from_user.username else message.from_user.first_name or "Неизвестный"
    }
    
    await message.answer(
        "📝 Давайте добавим новую задачу!\n\n"
        "Шаг 1/2: Укажите тему задачи (категорию).\n"
        "Например: Работа, Личное, Покупки и т.д.\n\n"
        "Или отправьте 'пропустить', чтобы оставить тему по умолчанию."
    )


@router.message(F.text, is_waiting_topic)
async def process_topic(message: Message):
    """
    Обработчик для получения темы задачи.
    
    Args:
        message: Сообщение с темой от пользователя
    """
    user_id = message.from_user.id
    topic = message.text.strip()
    
    # Если пользователь хочет пропустить тему
    if topic.lower() in ['пропустить', 'skip', '']:
        topic = None
    
    # Сохраняем тему и переходим к следующему шагу
    user_states[user_id]['topic'] = topic
    user_states[user_id]['step'] = 'waiting_text'
    
    await message.answer(
        "✅ Тема сохранена!\n\n"
        "Шаг 2/2: Теперь опишите задачу.\n"
        "Например: Купить молоко, Подготовить презентацию и т.д."
    )


@router.message(F.text, is_waiting_text)
async def process_text(message: Message):
    """
    Обработчик для получения текста задачи.
    
    Args:
        message: Сообщение с текстом задачи от пользователя
    """
    user_id = message.from_user.id
    task_text = message.text.strip()
    
    # Проверяем, что текст задачи не пустой
    if not task_text:
        await message.answer("❌ Текст задачи не может быть пустым! Пожалуйста, опишите задачу.")
        return
    
    # Получаем сохранённые данные
    state = user_states[user_id]
    username = state['username']
    topic = state.get('topic')
    
    try:
        # Добавляем задачу в базу данных
        task_id = add_task(task_text, username, topic)
        
        # Формируем сообщение с информацией о добавленной задаче
        topic_display = topic if topic else 'без темы'
        
        await message.answer(
            f"✅ Задача успешно добавлена!\n\n"
            f"🆔 ID: {task_id}\n"
            f"📂 Тема: {topic_display}\n"
            f"📝 Описание: {task_text}\n"
            f"👤 Автор: {username}"
        )
        
        # Очищаем состояние пользователя
        del user_states[user_id]
        
    except Exception as e:
        await message.answer(f"❌ Ошибка при добавлении задачи: {str(e)}")
        # Очищаем состояние при ошибке
        if user_id in user_states:
            del user_states[user_id]


@router.message(Command("list"))
async def cmd_list(message: Message):
    """
    Обработчик команды /list.
    
    Выводит все задачи из базы данных в чат.
    
    Args:
        message: Объект сообщения от пользователя
    """
    try:
        # Получаем все задачи из базы данных
        tasks = list_tasks()
        
        # Проверяем, есть ли задачи
        if not tasks:
            await message.answer("📝 Список задач пуст. Добавьте первую задачу командой /add")
            return
        
        # Формируем текст для отправки
        # Ограничиваем длину сообщения (Telegram имеет лимит ~4096 символов)
        response_text = "📋 Список всех задач:\n\n"
        
        for task_id, task_text, username, topic, created_at in tasks:
            # Парсим дату из ISO формата и форматируем для вывода
            try:
                dt = datetime.fromisoformat(created_at)
                formatted_date = dt.strftime("%d-%m-%Y %H:%M")
            except:
                formatted_date = created_at
            
            task_line = (
                f"🆔 ID: {task_id}\n"
                f"📂 Тема: {topic}\n"
                f"📝 {task_text}\n"
                f"👤 Автор: {username}\n"
                f"📅 {formatted_date}\n"
                f"{'-' * 30}\n"
            )
            
            # Если сообщение станет слишком длинным, отправляем текущее и начинаем новое
            if len(response_text) + len(task_line) > 4000:
                await message.answer(response_text)
                response_text = task_line
            else:
                response_text += task_line
        
        # Отправляем оставшийся текст
        if response_text:
            await message.answer(response_text)
            
    except Exception as e:
        await message.answer(f"❌ Ошибка при получении списка задач: {str(e)}")


@router.message(Command("list_csv"))
async def cmd_list_csv(message: Message):
    """
    Обработчик команды /list_csv.
    
    Формирует CSV-файл со всеми задачами и отправляет его пользователю.
    
    CSV содержит столбцы:
    - id - идентификатор задачи
    - Категория - тема задачи
    - Описание - текст задачи
    - Имя - имя пользователя
    - Дата - дата создания в формате DD-MM-YYYY HH:mm
    
    Args:
        message: Объект сообщения от пользователя
    """
    try:
        # Получаем все задачи из базы данных
        tasks = get_all_tasks_for_csv()
        
        # Проверяем, есть ли задачи
        if not tasks:
            await message.answer("📝 Список задач пуст. Добавьте первую задачу командой /add")
            return
        
        # Создаём CSV в памяти (используем StringIO для работы со строками)
        csv_buffer = io.StringIO()
        
        # Создаём writer для записи CSV
        writer = csv.writer(csv_buffer, delimiter=',', quotechar='"', quoting=csv.QUOTE_MINIMAL)
        
        # Записываем заголовки столбцов (Категория сразу после id)
        writer.writerow(['id', 'Категория', 'Описание', 'Имя', 'Дата'])
        
        # Записываем каждую задачу
        for task_id, task_text, username, topic, created_at in tasks:
            # Преобразуем дату из ISO формата в DD-MM-YYYY HH:mm
            try:
                dt = datetime.fromisoformat(created_at)
                formatted_date = dt.strftime("%d-%m-%Y %H:%M")
            except:
                formatted_date = created_at
            
            # Записываем строку в CSV (Категория сразу после id)
            writer.writerow([task_id, topic, task_text, username, formatted_date])
        
        # Получаем содержимое CSV как строку
        csv_content = csv_buffer.getvalue()
        csv_buffer.close()
        
        # Преобразуем строку в байты (UTF-8 с BOM для корректного отображения в Excel)
        csv_bytes = '\ufeff' + csv_content
        csv_bytes = csv_bytes.encode('utf-8-sig')
        
        # Создаём InputFile для отправки через aiogram 3.x
        # BufferedInputFile принимает байты и имя файла
        csv_file = BufferedInputFile(
            file=csv_bytes,
            filename="tasks.csv"
        )
        
        # Отправляем файл пользователю
        await message.answer_document(
            document=csv_file,
            caption="📊 Список задач в формате CSV"
        )
        
    except Exception as e:
        await message.answer(f"❌ Ошибка при создании CSV-файла: {str(e)}")

