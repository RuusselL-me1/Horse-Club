from __future__ import annotations

import re
import sqlite3
from pathlib import Path

from . import queries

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

CREATE TABLE IF NOT EXISTS clients (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name    TEXT NOT NULL,
    phone        TEXT NOT NULL UNIQUE,
    email        TEXT NOT NULL DEFAULT '',
    rider_level  TEXT NOT NULL DEFAULT 'Новичок' CHECK(rider_level IN ('Новичок', 'Средний', 'Опытный')),
    visits_count INTEGER NOT NULL DEFAULT 1,
    notes        TEXT NOT NULL DEFAULT '',
    created_at   TEXT NOT NULL DEFAULT (datetime('now'))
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

CREATE TABLE IF NOT EXISTS vet_logs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    horse_id    INTEGER NOT NULL REFERENCES horses(id) ON DELETE CASCADE,
    event_type  TEXT NOT NULL,
    event_date  TEXT NOT NULL,
    specialist  TEXT NOT NULL,
    notes       TEXT NOT NULL DEFAULT '',
    status      TEXT NOT NULL DEFAULT 'Выполнено' CHECK(status IN ('Запланировано', 'Выполнено'))
);

CREATE INDEX IF NOT EXISTS idx_bookings_status_date ON bookings(status, visit_date);
CREATE INDEX IF NOT EXISTS idx_bookings_horse ON bookings(horse_id);
CREATE INDEX IF NOT EXISTS idx_bookings_trainer ON bookings(trainer_id);
CREATE INDEX IF NOT EXISTS idx_vet_logs_horse ON vet_logs(horse_id, event_date);
"""

UMA_HORSES_SEED = [
    ("Голд Шип (Gold Ship)", "Чистокровная верховая", "Серая в яблоках", 2009, "Опытный", "Харизматичный и своенравный серый жеребец с мощным галопом — любит внимание, но требует уверенной руки в седле.", "Доступна", "https://upload.wikimedia.org/wikipedia/commons/3/35/Gold_Ship_Tenno_Sho%28Spring%29_2015.jpg"),
    ("Мэйсё Дото (Meisho Doto)", "Чистокровная верховая", "Гнедая", 1996, "Новичок", "Добродушный, ласковый и спокойный жеребец с мягким ходом — отлично подходит для первого занятия и знакомства с конюшней.", "Доступна", "https://upload.wikimedia.org/wikipedia/commons/1/14/Meisho_Doto_20020113.jpg"),
    ("Дайва Скарлет (Daiwa Scarlet)", "Чистокровная верховая", "Рыжая", 2004, "Средний", "Энергичная, гордая и отзывчивая кобыла — уверенно держит темп и радует чёткой работой на манеже.", "Доступна", "https://upload.wikimedia.org/wikipedia/commons/f/ff/Daiwa-Scarlet_20081102tokyo11race.jpg"),
    ("Китасан Блэк (Kitasan Black)", "Чистокровная верховая", "Тёмно-гнедая", 2012, "Новичок", "Статный, уравновешенный и выносливый конь — надёжный партнёр как для новичков, так и для спокойных прогулок по лесу.", "Доступна", "https://upload.wikimedia.org/wikipedia/commons/8/86/Kitasan-Black_IMG_7729r_R_20151025.JPG"),
    ("Сатоно Даймонд (Satono Diamond)", "Чистокровная верховая", "Гнедая", 2013, "Средний", "Элегантный, послушный и чуткий к командам всадника — отлично проявляет себя на плацу и в выездке.", "Доступна", "https://thumb.wikimedia.org/wikipedia/commons/thumb/5/50/Satono_Diamond_IMG_9079-1_20161023.jpg/1280px-Satono_Diamond_IMG_9079-1_20161023.jpg"),
    ("Орфевр (Orfevre)", "Чистокровная верховая", "Рыжая", 2008, "Опытный", "Темпераментный чемпион с ярким характером для опытных всадников — сейчас на плановом отдыхе.", "Отдых", "https://upload.wikimedia.org/wikipedia/commons/3/3b/Orfevre20111225%282%29.jpg"),
    ("Сайленс Судзука (Silence Suzuka)", "Чистокровная верховая", "Рыжая", 2014, "Опытный", "Быстрый и лёгкий на подъём конь с ровным ходом — выбирают для активного галопа на открытом плацу.", "Доступна", "/assets/horse_placeholder.svg"),
    ("Токай Тейо (Tokai Teio)", "Ганноверская", "Гнедая", 2015, "Средний", "Пластичный и прыгучий конь с живым темпераментом, любимец учеников конкурной группы.", "Доступна", "/assets/horse_placeholder.svg"),
    ("Огури Кэп (Oguri Cap)", "Орловский рысак", "Серая в яблоках", 2016, "Новичок", "Добродушный и невозмутимый рысак с просторной мягкой рысью, обожает морковь после работы.", "Доступна", "/assets/horse_placeholder.svg"),
    ("Райс Шауэр (Rice Shower)", "Тракененская", "Вороная", 2017, "Средний", "Чуткий и внимательный вороной конь, раскрывается в спокойной работе над выездкой и балансом.", "Доступна", "/assets/horse_placeholder.svg"),
    ("Хару Урара (Haru Urara)", "Уэльский пони", "Рыжая", 2018, "Новичок", "Небольшая, ласковая и терпеливая лошадка — идеальна для детского пони-клуба и фотосессий.", "Доступна", "/assets/horse_placeholder.svg"),
    ("Симболи Рудольф (Symboli Rudolf)", "Ганноверская", "Тёмно-гнедая", 2011, "Опытный", "Благородный выездковый конь со строгой дисциплиной, проходит плановое восстановление после стартов.", "Отдых", "/assets/horse_placeholder.svg"),
]

TRAINERS_SEED = [
    ("Анна Соколова", "Обучение новичков и детская верховая езда", 8, "+7 (900) 210-11-22"),
    ("Виктор Громов", "Конкур и спортивная подготовка", 12, "+7 (900) 210-33-44"),
    ("Екатерина Лисина", "Конные прогулки и выездка", 6, "+7 (900) 210-55-66"),
    ("Дмитрий Воронов", "Работа с молодыми лошадьми и полевая езда", 10, "+7 (900) 210-77-88"),
    ("Марина Беляева", "Детский пони-клуб и оздоровительная верховая езда", 7, "+7 (900) 210-99-00"),
    ("Олег Захаров", "Классическая выездка и подготовка к стартам", 14, "+7 (900) 210-44-12"),
]

SERVICES_SEED = [
    ("Пробное занятие с тренером", 45, 1800, "Знакомство с лошадью, техника безопасности, базовые команды шагом на крытом манеже."),
    ("Конная прогулка по лесу", 60, 2200, "Спокойный маршрут по сосновому лесу в сопровождении инструктора."),
    ("Индивидуальная тренировка", 60, 2600, "Занятие на плацу или в манеже: посадка, рысь, галоп или основы конкура."),
    ("Детский пони-клуб", 30, 1200, "Бережное катание и общение с лошадьми под присмотром тренера для детей от 4 до 10 лет."),
    ("Фотосессия с лошадью", 60, 3000, "Аренда ухоженной лошади и помощь коновода на территории клуба."),
    ("Абонемент на 4 занятия", 240, 8800, "Четыре индивидуальных занятия с фиксированным тренером в течение месяца."),
    ("Конкурная тренировка", 60, 3200, "Преодоление маршрутов и связок препятствий для уверенных всадников."),
    ("Романтическая прогулка для двоих", 90, 4800, "Живописный маршрут по лесной тропе на двух лошадях с сопровождением инструктора."),
]

CLIENTS_SEED = [
    ("Мария Иванова", "+7 (916) 111-22-33", "m.ivanova@mail.local", "Новичок", 4, "Предпочитает утренние часы и спокойных лошадей"),
    ("Алексей Петров", "+7 (925) 444-55-66", "a.petrov@mail.local", "Средний", 6, "Регулярные лесные прогулки по выходным"),
    ("Ольга Сидорова", "+7 (903) 777-88-99", "o.sidorova@mail.local", "Новичок", 5, "Приводит дочь 6 лет в детский пони-клуб"),
    ("Егор Николаев", "+7 (915) 301-12-45", "e.nikolaev@mail.local", "Опытный", 12, "Готовится к клубным стартам по конкуру"),
    ("Светлана Кузнецова", "+7 (926) 512-67-89", "s.kuznetsova@mail.local", "Средний", 8, "Абонемент на индивидуальные тренировки по выездке"),
    ("Кирилл Морозов", "+7 (912) 608-34-10", "k.morozov@mail.local", "Опытный", 9, "Тренируется с Виктором Громовым"),
    ("Дарья Фёдорова", "+7 (917) 845-20-19", "d.fedorova@mail.local", "Новичок", 3, "Бронировала фотосессию и пробное занятие"),
    ("Игорь Васильев", "+7 (905) 990-41-28", "i.vasiliev@mail.local", "Средний", 7, "Любит длительные маршруты по сосновому лесу"),
]

REVIEWS_SEED = [
    ("Мария Иванова", 5, "Первый раз в седле — и сразу полный восторг! Анна подробно объяснила технику, а Мэйсё Дото оказался невероятно спокойным."),
    ("Ольга Сидорова", 5, "Дочке 6 лет, занимались на Хару Урара в детском клубе. Ребёнок влюбился в конюшню, уже просится снова."),
    ("Егор Николаев", 5, "Отличный крытый манеж и грамотный конкурный грунт. Виктор Громов разобрал ошибки в подходе к препятствию за одно занятие."),
    ("Светлана Кузнецова", 5, "Занимаюсь по абонементу с Сатоно Даймонд и Екатериной Лисиной. Чуткая лошадь, чистая амуниция, уютная атмосфера."),
    ("Алексей Петров", 5, "Ездили на лесную прогулку по сосновой тропе. Лошади ухоженные, инструктор Дмитрий знает все красивые точки маршрута."),
    ("Дарья Фёдорова", 5, "Брали фотосессию с Китасан Блэк — коновод помогал держать кадр, лошадь спокойно позировала. Фотографии вышли живыми!"),
    ("Кирилл Морозов", 4, "Сильная тренировка на Голд Шипе, конь с характером и мощным галопом. Хотелось бы чуть больше вечерних слотов по будням."),
    ("Игорь Васильев", 5, "Организовали романтическую прогулку на двоих — всё чётко по времени, без суеты, шлемы выдали по размеру."),
    ("Наталья Попова", 5, "Попробовала пробное занятие на Огури Кэпе. Мягкая рысь, спокойная обстановка, никакого страха не осталось."),
    ("Артём Белов", 4, "Удобно, что на сайте сразу видно прогноз погоды на дату визита и статус заявки по телефону."),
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
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(horses)").fetchall()}
        if "photo_url" not in cols:
            conn.execute("ALTER TABLE horses ADD COLUMN photo_url TEXT NOT NULL DEFAULT ''")

        for item in UMA_HORSES_SEED:
            conn.execute(
                "INSERT OR IGNORE INTO horses(name, breed, coat_color, birth_year, rider_level, temperament, status, photo_url) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                item,
            )

        existing_trainers = {r[0] for r in conn.execute("SELECT full_name FROM trainers").fetchall()}
        for item in TRAINERS_SEED:
            if item[0] not in existing_trainers:
                conn.execute(
                    "INSERT INTO trainers(full_name, specialization, experience_yrs, phone) VALUES (?, ?, ?, ?)",
                    item,
                )

        for item in SERVICES_SEED:
            conn.execute(
                "INSERT OR IGNORE INTO services(title, duration_min, price, description) VALUES (?, ?, ?, ?)",
                item,
            )

        for item in CLIENTS_SEED:
            conn.execute(
                "INSERT OR IGNORE INTO clients(full_name, phone, email, rider_level, visits_count, notes) VALUES (?, ?, ?, ?, ?, ?)",
                item,
            )

        if conn.execute("SELECT COUNT(*) FROM bookings").fetchone()[0] < 10:
            srv = {r["title"]: r["id"] for r in conn.execute("SELECT id, title FROM services").fetchall()}
            hrs = {r["name"]: r["id"] for r in conn.execute("SELECT id, name FROM horses").fetchall()}
            trn = {r["full_name"]: r["id"] for r in conn.execute("SELECT id, full_name FROM trainers").fetchall()}
            seed_bookings = [
                ("Мария Иванова", "+7 (916) 111-22-33", srv["Пробное занятие с тренером"], hrs["Мэйсё Дото (Meisho Doto)"], trn["Анна Соколова"], "2026-12-24", "11:00", "Первый раз в седле", "Подтверждена"),
                ("Алексей Петров", "+7 (925) 444-55-66", srv["Конная прогулка по лесу"], hrs["Сатоно Даймонд (Satono Diamond)"], trn["Екатерина Лисина"], "2026-12-25", "15:00", "Прогулка вдвоём", "Новая"),
                ("Ольга Сидорова", "+7 (903) 777-88-99", srv["Детский пони-клуб"], hrs["Хару Урара (Haru Urara)"], trn["Марина Беляева"], "2026-12-12", "11:00", "Ребёнку 6 лет", "Завершена"),
                ("Егор Николаев", "+7 (915) 301-12-45", srv["Конкурная тренировка"], hrs["Голд Шип (Gold Ship)"], trn["Виктор Громов"], "2026-12-24", "16:00", "Связки 100 см", "Подтверждена"),
                ("Светлана Кузнецова", "+7 (926) 512-67-89", srv["Абонемент на 4 занятия"], hrs["Сатоно Даймонд (Satono Diamond)"], trn["Олег Захаров"], "2026-12-15", "12:00", "Работа на сбор и переходы", "Завершена"),
                ("Кирилл Морозов", "+7 (912) 608-34-10", srv["Индивидуальная тренировка"], hrs["Токай Тейо (Tokai Teio)"], trn["Виктор Громов"], "2026-12-16", "17:00", "Учебная рысь и галоп", "Завершена"),
                ("Дарья Фёдорова", "+7 (917) 845-20-19", srv["Фотосессия с лошадью"], hrs["Китасан Блэк (Kitasan Black)"], trn["Екатерина Лисина"], "2026-12-14", "13:00", "Зимняя съёмка на аллее", "Завершена"),
                ("Игорь Васильев", "+7 (905) 990-41-28", srv["Романтическая прогулка для двоих"], hrs["Дайва Скарлет (Daiwa Scarlet)"], trn["Дмитрий Воронов"], "2026-12-18", "14:00", "Годовщина, маршрут через сосны", "Завершена"),
                ("Наталья Попова", "+7 (910) 204-55-18", srv["Пробное занятие с тренером"], hrs["Огури Кэп (Oguri Cap)"], trn["Анна Соколова"], "2026-12-17", "10:00", "Без опыта верховой езды", "Завершена"),
                ("Артём Белов", "+7 (916) 780-19-42", srv["Конная прогулка по лесу"], hrs["Китасан Блэк (Kitasan Black)"], trn["Дмитрий Воронов"], "2026-12-26", "12:00", "Умею ездить шагом и рысью", "Новая"),
                ("Виктория Орлова", "+7 (921) 334-90-12", srv["Индивидуальная тренировка"], hrs["Райс Шауэр (Rice Shower)"], trn["Олег Захаров"], "2026-12-26", "14:00", "Коррекция посадки", "Подтверждена"),
                ("Павел Зайцев", "+7 (903) 615-70-21", srv["Конкурная тренировка"], hrs["Сайленс Судзука (Silence Suzuka)"], trn["Виктор Громов"], "2026-12-27", "16:30", "Гимнастические ряды", "Новая"),
                ("Елена Крылова", "+7 (925) 890-33-14", srv["Детский пони-клуб"], hrs["Хару Урара (Haru Urara)"], trn["Марина Беляева"], "2026-12-27", "11:00", "Ребёнку 5 лет, первое занятие", "Подтверждена"),
                ("Роман Соколов", "+7 (915) 422-18-09", srv["Фотосессия с лошадью"], hrs["Огури Кэп (Oguri Cap)"], trn["Екатерина Лисина"], "2026-12-28", "13:00", "Семейная съёмка", "Новая"),
                ("Анна Мельникова", "+7 (916) 504-61-73", srv["Пробное занятие с тренером"], hrs["Мэйсё Дото (Meisho Doto)"], trn["Анна Соколова"], "2026-12-11", "18:00", "Перенос по болезни", "Отменена"),
                ("Денис Ковалёв", "+7 (909) 712-40-55", srv["Конная прогулка по лесу"], hrs["Дайва Скарлет (Daiwa Scarlet)"], trn["Дмитрий Воронов"], "2026-12-13", "15:30", "Изменились планы", "Отменена"),
                ("Светлана Кузнецова", "+7 (926) 512-67-89", srv["Индивидуальная тренировка"], hrs["Райс Шауэр (Rice Shower)"], trn["Олег Захаров"], "2026-12-19", "12:00", "Работа на вольтах", "Завершена"),
                ("Егор Николаев", "+7 (915) 301-12-45", srv["Абонемент на 4 занятия"], hrs["Токай Тейо (Tokai Teio)"], trn["Виктор Громов"], "2026-12-20", "17:00", "Вторая тренировка по абонементу", "Завершена"),
            ]
            for row in seed_bookings:
                exists = conn.execute(
                    "SELECT 1 FROM bookings WHERE client_phone = ? AND visit_date = ? AND visit_time = ?",
                    (row[1], row[5], row[6]),
                ).fetchone()
                if not exists:
                    conn.execute(
                        "INSERT INTO bookings(client_name, client_phone, service_id, horse_id, trainer_id, visit_date, visit_time, comment, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        row,
                    )

        if conn.execute("SELECT COUNT(*) FROM reviews").fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO reviews(author_name, rating, body) VALUES (?, ?, ?)",
                REVIEWS_SEED,
            )

        if conn.execute("SELECT COUNT(*) FROM vet_logs").fetchone()[0] == 0:
            hrs = {r["name"]: r["id"] for r in conn.execute("SELECT id, name FROM horses").fetchall()}
            vet_seed = [
                (hrs["Голд Шип (Gold Ship)"], "Расчистка и ковка", "2026-12-10", "Кузнец А. Тихонов", "Передние подковы заменены, состояние копыт отличное", "Выполнено"),
                (hrs["Мэйсё Дото (Meisho Doto)"], "Плановый осмотр", "2026-12-08", "Ветврач И. Романова", "Пульс и дыхание в норме, добавлены витамины", "Выполнено"),
                (hrs["Орфевр (Orfevre)"], "Восстановительный массаж", "2026-12-23", "Ветврач И. Романова", "Плановый отдых и курс физиотерапии после сезона", "Запланировано"),
                (hrs["Симболи Рудольф (Symboli Rudolf)"], "Осмотр сухожилий", "2026-12-24", "Ветврач И. Романова", "Контрольный осмотр перед возвращением в работу", "Запланировано"),
                (hrs["Дайва Скарлет (Daiwa Scarlet)"], "Вакцинация", "2026-12-05", "Ветврач П. Серов", "Ежегодная прививка от гриппа лошадей", "Выполнено"),
                (hrs["Китасан Блэк (Kitasan Black)"], "Стоматологический осмотр", "2026-12-11", "Ветврач П. Серов", "Профилактическая подпилка, замечаний нет", "Выполнено"),
                (hrs["Сатоно Даймонд (Satono Diamond)"], "Расчистка копыт", "2026-12-14", "Кузнец А. Тихонов", "Плановая расчистка, копытный рог крепкий", "Выполнено"),
                (hrs["Токай Тейо (Tokai Teio)"], "Плановый осмотр", "2026-12-27", "Ветврач И. Романова", "Допуск к зимним конкурным тренировкам", "Запланировано"),
                (hrs["Хару Урара (Haru Urara)"], "Вакцинация", "2026-12-06", "Ветврач П. Серов", "Перенесла отлично, допущена к работе с детьми", "Выполнено"),
                (hrs["Огури Кэп (Oguri Cap)"], "Расчистка копыт", "2026-12-29", "Кузнец А. Тихонов", "Плановая запись по графику каждые 6 недель", "Запланировано"),
            ]
            conn.executemany(
                "INSERT INTO vet_logs(horse_id, event_type, event_date, specialist, notes, status) VALUES (?, ?, ?, ?, ?, ?)",
                vet_seed,
            )

        queries.install_views(conn)
        conn.commit()
    finally:
        conn.close()
