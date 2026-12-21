"""Хранилище данных SQLite 3 для конного клуба UMA Horse Club."""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_DIR = PROJECT_ROOT / "db"
DB_DIR.mkdir(parents=True, exist_ok=True)
DB_FILE = DB_DIR / "uma_club.sqlite3"

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS horses (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE,
    breed       TEXT NOT NULL,
    coat_color  TEXT NOT NULL,
    birth_year  INTEGER NOT NULL,
    rider_level TEXT NOT NULL CHECK(rider_level IN ('Новичок', 'Средний', 'Опытный')),
    temperament TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'Доступна' CHECK(status IN ('Доступна', 'Отдых')),
    photo_url   TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS trainers (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name      TEXT NOT NULL,
    specialization TEXT NOT NULL,
    experience_yrs INTEGER NOT NULL DEFAULT 3,
    phone          TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS services (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    title        TEXT NOT NULL UNIQUE,
    duration_min INTEGER NOT NULL,
    price        INTEGER NOT NULL,
    description  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS bookings (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    client_name  TEXT NOT NULL,
    client_phone TEXT NOT NULL,
    service_id   INTEGER NOT NULL REFERENCES services(id),
    horse_id     INTEGER REFERENCES horses(id),
    trainer_id   INTEGER REFERENCES trainers(id),
    visit_date   TEXT NOT NULL,
    visit_time   TEXT NOT NULL,
    comment      TEXT NOT NULL DEFAULT '',
    status       TEXT NOT NULL DEFAULT 'Новая' CHECK(status IN ('Новая', 'Подтверждена', 'Завершена', 'Отменена')),
    created_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS reviews (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    author_name TEXT NOT NULL,
    rating      INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
    body        TEXT NOT NULL,
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
"""

UMA_HORSES_SEED = [
    (
        "Голд Шип (Gold Ship)",
        "Чистокровная верховая",
        "Серая в яблоках",
        2009,
        "Опытный",
        "Харизматичный и своенравный серый жеребец с мощным галопом — любит внимание, но требует уверенной руки в седле.",
        "Доступна",
        "https://upload.wikimedia.org/wikipedia/commons/3/35/Gold_Ship_Tenno_Sho%28Spring%29_2015.jpg",
    ),
    (
        "Мэйсё Дото (Meisho Doto)",
        "Чистокровная верховая",
        "Гнедая",
        1996,
        "Новичок",
        "Добродушный, ласковый и спокойный жеребец с мягким ходом — отлично подходит для первого занятия и знакомства с конюшней.",
        "Доступна",
        "https://upload.wikimedia.org/wikipedia/commons/1/14/Meisho_Doto_20020113.jpg",
    ),
    (
        "Дайва Скарлет (Daiwa Scarlet)",
        "Чистокровная верховая",
        "Рыжая",
        2004,
        "Средний",
        "Энергичная, гордая и отзывчивая кобыла — уверенно держит темп и радует чёткой работой на манеже.",
        "Доступна",
        "https://upload.wikimedia.org/wikipedia/commons/f/ff/Daiwa-Scarlet_20081102tokyo11race.jpg",
    ),
    (
        "Китасан Блэк (Kitasan Black)",
        "Чистокровная верховая",
        "Тёмно-гнедая",
        2012,
        "Новичок",
        "Статный, уравновешенный и выносливый конь — надёжный партнёр как для новичков, так и для спокойных прогулок по лесу.",
        "Доступна",
        "https://upload.wikimedia.org/wikipedia/commons/8/86/Kitasan-Black_IMG_7729r_R_20151025.JPG",
    ),
    (
        "Сатоно Даймонд (Satono Diamond)",
        "Чистокровная верховая",
        "Гнедая",
        2013,
        "Средний",
        "Элегантный, послушный и чуткий к командам всадника — отлично проявляет себя на плацу и в выездке.",
        "Доступна",
        "https://thumb.wikimedia.org/wikipedia/commons/thumb/5/50/Satono_Diamond_IMG_9079-1_20161023.jpg/1280px-Satono_Diamond_IMG_9079-1_20161023.jpg",
    ),
    (
        "Орфевр (Orfevre)",
        "Чистокровная верховая",
        "Рыжая",
        2008,
        "Опытный",
        "Темпераментный чемпион с ярким характером для опытных всадников — сейчас на плановом отдыхе.",
        "Отдых",
        "https://upload.wikimedia.org/wikipedia/commons/3/3b/Orfevre20111225%282%29.jpg",
    ),
]


def _ru_lower(val: str | None) -> str:
    return "" if val is None else str(val).lower()


def normalize_phone(phone: str | None) -> str:
    digits = re.sub(r"\D+", "", phone or "")
    if len(digits) == 11 and digits[0] in ("7", "8"):
        return digits[1:]
    return digits


def open_db(db_file: Path | None = None) -> sqlite3.Connection:
    target = Path(db_file or DB_FILE)
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.create_function("ru_lower", 1, _ru_lower)
    conn.create_function("phone_norm", 1, normalize_phone)
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def setup_database(db_file: Path | None = None) -> None:
    conn = open_db(db_file)
    try:
        conn.executescript(SCHEMA_SQL)
        # Безопасная миграция для существующей БД без колонки photo_url
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(horses)").fetchall()}
        if "photo_url" not in cols:
            conn.execute("ALTER TABLE horses ADD COLUMN photo_url TEXT NOT NULL DEFAULT ''")

        if conn.execute("SELECT COUNT(*) FROM horses").fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO horses(name, breed, coat_color, birth_year, rider_level, temperament, status, photo_url) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                UMA_HORSES_SEED,
            )
        if conn.execute("SELECT COUNT(*) FROM trainers").fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO trainers(full_name, specialization, experience_yrs, phone) VALUES (?, ?, ?, ?)",
                [
                    ("Анна Соколова", "Обучение новичков и детская верховая езда", 8, "+7 (900) 210-11-22"),
                    ("Виктор Громов", "Конкур и спортивная подготовка", 12, "+7 (900) 210-33-44"),
                    ("Екатерина Лисина", "Конные прогулки и выездка", 6, "+7 (900) 210-55-66"),
                ],
            )
        if conn.execute("SELECT COUNT(*) FROM services").fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO services(title, duration_min, price, description) VALUES (?, ?, ?, ?)",
                [
                    ("Пробное занятие с тренером", 45, 1800, "Знакомство с лошадью, техника безопасности, базовые команды шагом на крытом манеже."),
                    ("Конная прогулка по лесу", 60, 2200, "Спокойный маршрут по сосновому лесу в сопровождении инструктора."),
                    ("Индивидуальная тренировка", 60, 2600, "Занятие на плацу или в манеже: посадка, рысь, галоп или основы конкура."),
                    ("Детский пони-клуб", 30, 1200, "Бережное катание и общение с лошадьми под присмотром тренера для детей от 4 до 10 лет."),
                    ("Фотосессия с лошадью", 60, 3000, "Аренда ухоженной лошади и помощь коновода на территории клуба."),
                ],
            )
        if conn.execute("SELECT COUNT(*) FROM bookings").fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO bookings(client_name, client_phone, service_id, horse_id, trainer_id, visit_date, visit_time, comment, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    ("Мария Иванова", "+7 (916) 111-22-33", 1, 2, 1, "2026-12-18", "12:00", "Первый раз в седле", "Подтверждена"),
                    ("Алексей Петров", "+7 (925) 444-55-66", 2, 5, 3, "2026-12-19", "15:00", "Прогулка вдвоём", "Новая"),
                    ("Ольга Сидорова", "+7 (903) 777-88-99", 4, 4, 1, "2026-12-12", "11:00", "Ребёнку 6 лет", "Завершена"),
                ],
            )
        # Отзывы добавляются гостями самостоятельно через книгу отзывов
        conn.commit()
    finally:
        conn.close()
