"""
Модуль для работы с базой данных SQLite3.

Этот модуль содержит функции для:
- Подключения к базе данных
- Создания таблицы ideas (если её нет)
- Добавления задач в базу данных
- Получения списка всех задач из базы данных
"""

import sqlite3
from datetime import datetime
from typing import List, Tuple, Optional


# Путь к файлу базы данных
DB_PATH = "brainstorm.db"


def get_connection() -> sqlite3.Connection:
    """
    Создаёт и возвращает подключение к базе данных SQLite.
    
    Returns:
        sqlite3.Connection: Объект подключения к базе данных
    """
    conn = sqlite3.connect(DB_PATH)
    # Устанавливаем режим, при котором результаты запросов возвращаются как словари
    conn.row_factory = sqlite3.Row
    return conn


def init_database():
    """
    Инициализирует базу данных: создаёт таблицу ideas, если её ещё нет.
    
    Эта функция вызывается при старте бота, чтобы убедиться,
    что таблица для хранения задач существует.
    """
    conn = get_connection()
    cursor = conn.cursor()
    
    # Создаём таблицу ideas с полями:
    # id - уникальный идентификатор (автоинкремент)
    # text - текст задачи
    # username - имя пользователя, который добавил задачу
    # topic - тема/категория задачи (по умолчанию 'без темы')
    # created_at - дата и время создания в формате ISO
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS ideas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            text TEXT NOT NULL,
            username TEXT NOT NULL,
            topic TEXT NOT NULL DEFAULT 'без темы',
            created_at TEXT NOT NULL
        )
    """)
    
    # Проверяем, существует ли столбец topic (для обновления существующих баз данных)
    # PRAGMA table_info возвращает кортежи: (cid, name, type, notnull, default_value, pk)
    cursor.execute("PRAGMA table_info(ideas)")
    columns = [column[1] for column in cursor.fetchall()]
    if 'topic' not in columns:
        # Добавляем столбец topic для существующих таблиц
        cursor.execute("ALTER TABLE ideas ADD COLUMN topic TEXT NOT NULL DEFAULT 'без темы'")
    
    conn.commit()
    conn.close()
    print("База данных инициализирована успешно")


def add_task(text: str, username: str, topic: str = None) -> int:
    """
    Добавляет новую задачу в базу данных.
    
    Args:
        text: Текст задачи
        username: Имя пользователя, который добавил задачу
        topic: Тема/категория задачи (если None, используется 'без темы')
    
    Returns:
        int: ID созданной задачи
    """
    conn = get_connection()
    cursor = conn.cursor()
    
    # Если topic не указан или пустой, используем значение по умолчанию
    if not topic or not topic.strip():
        topic = 'без темы'
    
    # Получаем текущую дату и время в формате ISO (например: 2024-01-15T10:30:00)
    created_at = datetime.now().isoformat()
    
    # Вставляем новую задачу в таблицу
    cursor.execute("""
        INSERT INTO ideas (text, username, topic, created_at)
        VALUES (?, ?, ?, ?)
    """, (text, username, topic, created_at))
    
    # Получаем ID только что созданной задачи
    task_id = cursor.lastrowid
    
    conn.commit()
    conn.close()
    
    return task_id


def list_tasks() -> List[Tuple[int, str, str, str, str]]:
    """
    Получает все задачи из базы данных.
    
    Returns:
        List[Tuple[int, str, str, str, str]]: Список кортежей (id, text, username, topic, created_at)
    """
    conn = get_connection()
    cursor = conn.cursor()
    
    # Выбираем все задачи, отсортированные по дате создания (новые сверху)
    cursor.execute("""
        SELECT id, text, username, topic, created_at
        FROM ideas
        ORDER BY created_at DESC
    """)
    
    # Получаем все результаты
    tasks = cursor.fetchall()
    
    conn.close()
    
    # Преобразуем Row объекты в обычные кортежи
    return [(task['id'], task['text'], task['username'], task['topic'], task['created_at']) 
            for task in tasks]


def get_all_tasks_for_csv() -> List[Tuple[int, str, str, str, str]]:
    """
    Получает все задачи для экспорта в CSV.
    Аналогична list_tasks(), но может быть расширена для дополнительной обработки.
    
    Returns:
        List[Tuple[int, str, str, str, str]]: Список кортежей (id, text, username, topic, created_at)
    """
    return list_tasks()

