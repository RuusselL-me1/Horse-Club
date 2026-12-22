from __future__ import annotations

import sqlite3
from typing import Any

QUERY_CATALOG: list[dict[str, str]] = [
    {
        "name": "Доступные лошади по уровням",
        "group": "Конюшня",
        "description": "Распределение доступных для занятий лошадей по уровню подготовки всадника.",
        "sql": (
            "SELECT rider_level AS Уровень, COUNT(*) AS Количество_лошадей, "
            "GROUP_CONCAT(name, ', ') AS Лошади "
            "FROM horses WHERE status = 'Доступна' "
            "GROUP BY rider_level ORDER BY COUNT(*) DESC"
        ),
    },
    {
        "name": "Активные и новые заявки",
        "group": "Заявки",
        "description": "Текущие записи гостей в статусах Новая и Подтверждена с программой, лошадью и тренером.",
        "sql": (
            "SELECT b.id AS Номер, b.visit_date AS Дата, b.visit_time AS Время, "
            "b.client_name AS Клиент, b.client_phone AS Телефон, s.title AS Программа, "
            "COALESCE(h.name, 'На усмотрение') AS Лошадь, COALESCE(t.full_name, 'Не назначен') AS Тренер, "
            "b.status AS Статус "
            "FROM bookings b "
            "JOIN services s ON s.id = b.service_id "
            "LEFT JOIN horses h ON h.id = b.horse_id "
            "LEFT JOIN trainers t ON t.id = b.trainer_id "
            "WHERE b.status IN ('Новая', 'Подтверждена') "
            "ORDER BY b.visit_date ASC, b.visit_time ASC"
        ),
    },
    {
        "name": "Загрузка тренеров",
        "group": "Аналитика",
        "description": "Количество всех, активных и завершённых занятий у каждого тренера клуба.",
        "sql": (
            "SELECT t.full_name AS Тренер, t.specialization AS Специализация, t.experience_yrs AS Стаж_лет, "
            "COUNT(b.id) AS Всего_заявок, "
            "SUM(CASE WHEN b.status IN ('Новая', 'Подтверждена') THEN 1 ELSE 0 END) AS Активных, "
            "SUM(CASE WHEN b.status = 'Завершена' THEN 1 ELSE 0 END) AS Завершено "
            "FROM trainers t LEFT JOIN bookings b ON b.trainer_id = t.id "
            "GROUP BY t.id ORDER BY COUNT(b.id) DESC, t.experience_yrs DESC"
        ),
    },
    {
        "name": "Выручка по программам занятий",
        "group": "Аналитика",
        "description": "Спрос и фактическая выручка по каждой программе клуба.",
        "sql": (
            "SELECT s.title AS Программа, s.price AS Цена_руб, COUNT(b.id) AS Заявок, "
            "SUM(CASE WHEN b.status = 'Завершена' THEN 1 ELSE 0 END) AS Завершено, "
            "COALESCE(SUM(CASE WHEN b.status = 'Завершена' THEN s.price ELSE 0 END), 0) AS Выручка_руб "
            "FROM services s LEFT JOIN bookings b ON b.service_id = s.id "
            "GROUP BY s.id ORDER BY Выручка_руб DESC, Заявок DESC"
        ),
    },
    {
        "name": "Популярность лошадей",
        "group": "Конюшня",
        "description": "Рейтинг востребованности лошадей по числу оформленных и завершённых выездов.",
        "sql": (
            "SELECT h.name AS Кличка, h.breed AS Порода, h.rider_level AS Уровень, h.status AS Статус, "
            "COUNT(b.id) AS Всего_броней, "
            "SUM(CASE WHEN b.status = 'Завершена' THEN 1 ELSE 0 END) AS Проведено "
            "FROM horses h LEFT JOIN bookings b ON b.horse_id = h.id "
            "GROUP BY h.id ORDER BY COUNT(b.id) DESC, h.name ASC"
        ),
    },
    {
        "name": "Заявки по статусам",
        "group": "Заявки",
        "description": "Сводка числа заявок и их суммарной стоимости в разрезе статусов.",
        "sql": (
            "SELECT b.status AS Статус, COUNT(b.id) AS Количество, "
            "SUM(s.price) AS Сумма_руб, ROUND(AVG(s.price), 0) AS Средний_чек "
            "FROM bookings b JOIN services s ON s.id = b.service_id "
            "GROUP BY b.status ORDER BY Количество DESC"
        ),
    },
    {
        "name": "Расписание занятий по датам",
        "group": "Заявки",
        "description": "Дневная нагрузка клуба: количество записей и суммарная длительность тренировок.",
        "sql": (
            "SELECT b.visit_date AS Дата, COUNT(b.id) AS Занятий, "
            "SUM(s.duration_min) AS Минут_всего, SUM(s.price) AS Сумма_руб "
            "FROM bookings b JOIN services s ON s.id = b.service_id "
            "WHERE b.status <> 'Отменена' "
            "GROUP BY b.visit_date ORDER BY b.visit_date DESC"
        ),
    },
    {
        "name": "Статистика отзывов клуба",
        "group": "Аналитика",
        "description": "Распределение оценок гостей по баллам.",
        "sql": (
            "SELECT rating AS Оценка, COUNT(*) AS Отзывов, "
            "MIN(substr(created_at, 1, 10)) AS Первый_отзыв, MAX(substr(created_at, 1, 10)) AS Последний_отзыв "
            "FROM reviews GROUP BY rating ORDER BY rating DESC"
        ),
    },
    {
        "name": "Лошади на отдыхе и ветконтроле",
        "group": "Конюшня",
        "description": "Лошади со статусом Отдых или запланированными ветеринарными процедурами.",
        "sql": (
            "SELECT h.name AS Кличка, h.status AS Статус_лошади, "
            "COALESCE(v.event_type, 'Плановый отдых') AS Мероприятие, "
            "COALESCE(v.event_date, '—') AS Дата, COALESCE(v.status, '—') AS Статус_ухода "
            "FROM horses h LEFT JOIN vet_logs v ON v.horse_id = h.id AND v.status = 'Запланировано' "
            "WHERE h.status = 'Отдых' OR v.id IS NOT NULL "
            "ORDER BY h.name ASC"
        ),
    },
    {
        "name": "Постоянные клиенты клуба",
        "group": "Клиенты",
        "description": "База постоянных всадников с уровнем подготовки и количеством посещений.",
        "sql": (
            "SELECT full_name AS Клиент, phone AS Телефон, email AS Email, "
            "rider_level AS Уровень, visits_count AS Посещений, notes AS Примечание "
            "FROM clients ORDER BY visits_count DESC, full_name ASC"
        ),
    },
    {
        "name": "Завершённые занятия с выручкой",
        "group": "Заявки",
        "description": "Реестр проведённых занятий с указанием программы, стоимости, лошади и тренера.",
        "sql": (
            "SELECT b.id AS Номер, b.visit_date AS Дата, b.client_name AS Клиент, "
            "s.title AS Программа, s.price AS Стоимость_руб, "
            "COALESCE(h.name, '—') AS Лошадь, COALESCE(t.full_name, '—') AS Тренер "
            "FROM bookings b "
            "JOIN services s ON s.id = b.service_id "
            "LEFT JOIN horses h ON h.id = b.horse_id "
            "LEFT JOIN trainers t ON t.id = b.trainer_id "
            "WHERE b.status = 'Завершена' "
            "ORDER BY b.visit_date DESC"
        ),
    },
    {
        "name": "Средняя стоимость программ",
        "group": "Аналитика",
        "description": "Сравнение программ по цене за минуту занятия.",
        "sql": (
            "SELECT title AS Программа, duration_min AS Длительность_мин, price AS Цена_руб, "
            "ROUND(CAST(price AS REAL) / duration_min, 1) AS Руб_за_минуту "
            "FROM services ORDER BY Руб_за_минуту DESC"
        ),
    },
    {
        "name": "Журнал ветеринарного ухода",
        "group": "Конюшня",
        "description": "История и план осмотров, расчистки копыт и вакцинации по каждой лошади.",
        "sql": (
            "SELECT v.event_date AS Дата, h.name AS Лошадь, v.event_type AS Процедура, "
            "v.specialist AS Специалист, v.status AS Статус, v.notes AS Комментарий "
            "FROM vet_logs v JOIN horses h ON h.id = v.horse_id "
            "ORDER BY v.event_date DESC, v.id DESC"
        ),
    },
    {
        "name": "Свободные лошади без активных броней",
        "group": "Конюшня",
        "description": "Доступные лошади, на которых сейчас не оформлено активных заявок.",
        "sql": (
            "SELECT h.id AS Код, h.name AS Кличка, h.breed AS Порода, h.rider_level AS Уровень "
            "FROM horses h "
            "WHERE h.status = 'Доступна' AND NOT EXISTS ("
            "SELECT 1 FROM bookings b WHERE b.horse_id = h.id AND b.status IN ('Новая', 'Подтверждена')"
            ") ORDER BY h.name ASC"
        ),
    },
]

QUERY_BY_NAME: dict[str, dict[str, str]] = {q["name"]: q for q in QUERY_CATALOG}
DEFAULT_QUERY_NAME = QUERY_CATALOG[0]["name"]

TABLE_SUMMARY_META: tuple[tuple[str, str], ...] = (
    ("horses", "Лошади конюшни"),
    ("trainers", "Тренерский состав"),
    ("services", "Программы и прайс"),
    ("clients", "Постоянные клиенты"),
    ("bookings", "Заявки на занятия"),
    ("reviews", "Книга отзывов"),
    ("vet_logs", "Ветеринарный журнал"),
)

def install_views(conn: sqlite3.Connection) -> int:
    for item in QUERY_CATALOG:
        name = item["name"].replace('"', '""')
        conn.execute(f'DROP VIEW IF EXISTS "{name}"')
        conn.execute(f'CREATE VIEW "{name}" AS {item["sql"]}')
    return len(QUERY_CATALOG)

def run_named_query(conn: sqlite3.Connection, name: str, limit: int = 100) -> dict[str, Any]:
    if name not in QUERY_BY_NAME:
        raise KeyError(name)
    safe_name = name.replace('"', '""')
    cur = conn.execute(f'SELECT * FROM "{safe_name}" LIMIT ?', (limit + 1,))
    columns = [d[0] for d in (cur.description or [])]
    fetched = cur.fetchall()
    truncated = len(fetched) > limit
    rows = [[("" if row[i] is None else str(row[i])) for i in range(len(columns))] for row in fetched[:limit]]
    return {
        "meta": QUERY_BY_NAME[name],
        "columns": columns,
        "rows": rows,
        "truncated": truncated,
    }
