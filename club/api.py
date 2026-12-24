from __future__ import annotations

import functools
import re
import sqlite3
from typing import Any

from flask import Blueprint, Response, jsonify, make_response, request

from . import auth, currency_api, pages, queries, storage, weather_api

api_bp = Blueprint("api", __name__, url_prefix="/api")

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TIME_RE = re.compile(r"^\d{2}:\d{2}$")
VALID_LEVELS = ("Новичок", "Средний", "Опытный")
VALID_HORSE_STATUSES = ("Доступна", "Отдых")
VALID_BOOKING_STATUSES = ("Новая", "Подтверждена", "Завершена", "Отменена")

def _ok(payload: dict[str, Any], status: int = 200) -> Response:
    return make_response(jsonify({"ok": True, **payload}), status)

def _err(message: str, status: int = 400, details: dict[str, Any] | None = None) -> Response:
    body: dict[str, Any] = {"ok": False, "error": message, "code": status}
    if details:
        body["details"] = details
    return make_response(jsonify(body), status)

def _json_body() -> dict[str, Any]:
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}

def _require_staff(fn):
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        if not auth.is_staff_request(request):
            return _err(
                "Требуется авторизация администратора (POST /api/auth/login, заголовок Authorization: Bearer <token> или X-Admin-Password).",
                401,
            )
        return fn(*args, **kwargs)

    return wrapper

@api_bp.after_request
def _add_api_headers(response: Response) -> Response:
    response.headers.setdefault("Access-Control-Allow-Origin", "*")
    response.headers.setdefault(
        "Access-Control-Allow-Headers",
        "Content-Type, Authorization, X-Admin-Password",
    )
    response.headers.setdefault(
        "Access-Control-Allow-Methods",
        "GET, POST, PATCH, PUT, DELETE, OPTIONS",
    )
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    return response

                                                                             
                                    
                                                                             

@api_bp.route("", methods=["GET"])
@api_bp.route("/", methods=["GET"])
@api_bp.route("/health", methods=["GET"])
def api_health() -> Response:
    conn = storage.open_db()
    try:
        conn.execute("SELECT 1").fetchone()
        db_ok = True
    finally:
        conn.close()

    return _ok({
        "service": "UMA Horse Club REST API",
        "version": "1.0.0",
        "framework": "Flask",
        "database": "sqlite3" if db_ok else "error",
        "docs": "/api/docs",
        "openapi": "/api/openapi.json",
        "endpoints": {
            "health": "GET /api/health",
            "stats": "GET /api/stats",
            "auth": "POST /api/auth/login | POST /api/auth/logout | GET /api/auth/me",
            "horses": "GET/POST /api/horses | GET/PATCH/DELETE /api/horses/<id>",
            "services": "GET/POST /api/services | GET/PATCH/DELETE /api/services/<id>",
            "trainers": "GET /api/trainers | GET /api/trainers/<id>",
            "bookings": "GET/POST /api/bookings | GET/PATCH/DELETE /api/bookings/<id>",
            "reviews": "GET/POST /api/reviews | DELETE /api/reviews/<id>",
            "currency": "GET /api/currency/convert?service_id=1&currency=USD",
            "weather": "GET /api/weather?date=2026-12-24",
            "queries": "GET /api/queries (staff)",
        },
    })

@api_bp.route("/docs", methods=["GET"])
def api_docs() -> Response:
    resp = make_response(pages.build_api_docs(), 200)
    resp.headers["Content-Type"] = "text/html; charset=utf-8"
    return resp

@api_bp.route("/openapi.json", methods=["GET"])
def api_openapi() -> Response:
    spec = {
        "openapi": "3.0.3",
        "info": {
            "title": "UMA Horse Club REST API",
            "version": "1.0.0",
            "description": "Полноценный REST API конного клуба UMA Horse Club на базе Flask и SQLite 3.",
        },
        "servers": [{"url": "/"}],
        "components": {
            "securitySchemes": {
                "BearerAuth": {"type": "http", "scheme": "bearer"},
                "AdminPasswordHeader": {
                    "type": "apiKey",
                    "in": "header",
                    "name": "X-Admin-Password",
                },
            }
        },
        "paths": {
            "/api/health": {"get": {"summary": "Состояние API и SQLite", "responses": {"200": {"description": "OK"}}}},
            "/api/stats": {"get": {"summary": "Сводная статистика клуба", "responses": {"200": {"description": "OK"}}}},
            "/api/auth/login": {"post": {"summary": "Вход администратора и выдача Bearer-токена", "responses": {"200": {"description": "OK"}, "401": {"description": "Неверный пароль"}}}},
            "/api/auth/logout": {"post": {"summary": "Завершение сессии", "responses": {"200": {"description": "OK"}}}},
            "/api/auth/me": {"get": {"summary": "Статус авторизации", "responses": {"200": {"description": "OK"}}}},
            "/api/horses": {
                "get": {"summary": "Список лошадей (level, status, available, q)", "responses": {"200": {"description": "OK"}}},
                "post": {"summary": "Добавить лошадь (админ)", "security": [{"BearerAuth": []}, {"AdminPasswordHeader": []}], "responses": {"201": {"description": "Создано"}}},
            },
            "/api/horses/{horse_id}": {
                "get": {"summary": "Карточка лошади", "responses": {"200": {"description": "OK"}, "404": {"description": "Не найдено"}}},
                "patch": {"summary": "Обновить лошадь (админ)", "security": [{"BearerAuth": []}, {"AdminPasswordHeader": []}], "responses": {"200": {"description": "Обновлено"}}},
                "delete": {"summary": "Удалить лошадь (админ)", "security": [{"BearerAuth": []}, {"AdminPasswordHeader": []}], "responses": {"200": {"description": "Удалено"}, "409": {"description": "Есть заявки"}}},
            },
            "/api/services": {
                "get": {"summary": "Список программ (max_price, q)", "responses": {"200": {"description": "OK"}}},
                "post": {"summary": "Добавить программу (админ)", "security": [{"BearerAuth": []}, {"AdminPasswordHeader": []}], "responses": {"201": {"description": "Создано"}}},
            },
            "/api/services/{service_id}": {
                "get": {"summary": "Карточка программы", "responses": {"200": {"description": "OK"}, "404": {"description": "Не найдено"}}},
                "patch": {"summary": "Обновить программу (админ)", "security": [{"BearerAuth": []}, {"AdminPasswordHeader": []}], "responses": {"200": {"description": "Обновлено"}}},
                "delete": {"summary": "Удалить программу (админ)", "security": [{"BearerAuth": []}, {"AdminPasswordHeader": []}], "responses": {"200": {"description": "Удалено"}, "409": {"description": "Есть заявки"}}},
            },
            "/api/trainers": {"get": {"summary": "Список тренеров", "responses": {"200": {"description": "OK"}}}},
            "/api/trainers/{trainer_id}": {"get": {"summary": "Карточка тренера", "responses": {"200": {"description": "OK"}, "404": {"description": "Не найдено"}}}},
            "/api/bookings": {
                "get": {"summary": "Список заявок (админ — все; гость — по ?phone=...)", "responses": {"200": {"description": "OK"}}},
                "post": {"summary": "Создать заявку с проверкой конфликтов", "responses": {"201": {"description": "Создано"}, "409": {"description": "Конфликт времени"}}},
            },
            "/api/bookings/{booking_id}": {
                "get": {"summary": "Заявка по ID (админ)", "security": [{"BearerAuth": []}, {"AdminPasswordHeader": []}], "responses": {"200": {"description": "OK"}}},
                "patch": {"summary": "Обновить заявку (админ)", "security": [{"BearerAuth": []}, {"AdminPasswordHeader": []}], "responses": {"200": {"description": "Обновлено"}}},
                "delete": {"summary": "Удалить заявку (админ)", "security": [{"BearerAuth": []}, {"AdminPasswordHeader": []}], "responses": {"200": {"description": "Удалено"}}},
            },
            "/api/reviews": {
                "get": {"summary": "Список отзывов (?min_rating=1..5)", "responses": {"200": {"description": "OK"}}},
                "post": {"summary": "Опубликовать отзыв", "responses": {"201": {"description": "Создано"}}},
            },
            "/api/reviews/{review_id}": {
                "delete": {"summary": "Удалить отзыв (админ)", "security": [{"BearerAuth": []}, {"AdminPasswordHeader": []}], "responses": {"200": {"description": "Удалено"}}},
            },
            "/api/currency/convert": {
                "get": {"summary": "Пересчёт цены услуги в USD/EUR по курсу ЦБ РФ", "responses": {"200": {"description": "OK"}, "502": {"description": "Ошибка внешнего API"}}},
            },
        },
    }
    return make_response(jsonify(spec), 200)

@api_bp.route("/stats", methods=["GET"])
def api_stats() -> Response:
    conn = storage.open_db()
    try:
        status_rows = conn.execute(
            "SELECT status, COUNT(*) AS cnt FROM bookings GROUP BY status"
        ).fetchall()
        by_status = {st: 0 for st in VALID_BOOKING_STATUSES}
        for row in status_rows:
            by_status[row["status"]] = row["cnt"]

        avg_row = conn.execute("SELECT AVG(rating) AS avg_rating FROM reviews").fetchone()
        avg_rating = round(float(avg_row["avg_rating"]), 2) if avg_row["avg_rating"] is not None else None

        return _ok({
            "horses": conn.execute("SELECT COUNT(*) FROM horses").fetchone()[0],
            "available_horses": conn.execute("SELECT COUNT(*) FROM horses WHERE status = 'Доступна'").fetchone()[0],
            "trainers": conn.execute("SELECT COUNT(*) FROM trainers").fetchone()[0],
            "services": conn.execute("SELECT COUNT(*) FROM services").fetchone()[0],
            "bookings": conn.execute("SELECT COUNT(*) FROM bookings").fetchone()[0],
            "bookings_by_status": by_status,
            "reviews": conn.execute("SELECT COUNT(*) FROM reviews").fetchone()[0],
            "average_rating": avg_rating,
        })
    finally:
        conn.close()

                                                                             
                            
                                                                             

@api_bp.route("/auth/login", methods=["POST"])
def api_auth_login() -> Response:
    data = _json_body()
    password = str(data.get("password") or "")
    if not auth.verify_password(password):
        return _err("Неверный пароль администратора.", 401)

    token = auth.get_admin_token()
    resp = _ok({
        "authenticated": True,
        "token": token,
        "token_type": "Bearer",
        "header": f"Authorization: Bearer {token}",
    })
    resp.set_cookie(
        auth.COOKIE_NAME,
        token,
        path="/",
        httponly=True,
        samesite="Lax",
    )
    return resp

@api_bp.route("/auth/logout", methods=["POST"])
def api_auth_logout() -> Response:
    resp = _ok({"authenticated": False})
    resp.set_cookie(auth.COOKIE_NAME, "", path="/", max_age=0)
    return resp

@api_bp.route("/auth/me", methods=["GET"])
def api_auth_me() -> Response:
    return _ok({"authenticated": auth.is_staff_request(request)})

                                                                             
               
                                                                             

@api_bp.route("/horses", methods=["GET"])
def api_horses_list() -> Response:
    level = (request.args.get("level") or "").strip()
    status = (request.args.get("status") or "").strip()
    q = (request.args.get("q") or "").strip()
    only_avail = (request.args.get("available") or "").strip().lower() in ("1", "true", "yes")

    sql = "SELECT * FROM horses WHERE 1=1"
    params: list[Any] = []
    if level:
        if level not in VALID_LEVELS:
            return _err(f"Некорректный уровень подготовки. Допустимые: {', '.join(VALID_LEVELS)}.", 400)
        sql += " AND rider_level = ?"
        params.append(level)
    if status:
        if status not in VALID_HORSE_STATUSES:
            return _err(f"Некорректный статус лошади. Допустимые: {', '.join(VALID_HORSE_STATUSES)}.", 400)
        sql += " AND status = ?"
        params.append(status)
    if only_avail:
        sql += " AND status = 'Доступна'"
    if q:
        like = f"%{q.lower()}%"
        sql += " AND (ru_lower(name) LIKE ? OR ru_lower(breed) LIKE ? OR ru_lower(coat_color) LIKE ? OR ru_lower(temperament) LIKE ?)"
        params.extend([like, like, like, like])
    sql += " ORDER BY id"

    conn = storage.open_db()
    try:
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
        return _ok({"count": len(rows), "horses": rows})
    finally:
        conn.close()

@api_bp.route("/horses/<int:horse_id>", methods=["GET"])
def api_horse_detail(horse_id: int) -> Response:
    conn = storage.open_db()
    try:
        row = conn.execute("SELECT * FROM horses WHERE id = ?", (horse_id,)).fetchone()
        if not row:
            return _err(f"Лошадь с id={horse_id} не найдена.", 404)
        return _ok({"horse": dict(row)})
    finally:
        conn.close()

@api_bp.route("/horses", methods=["POST"])
@_require_staff
def api_horse_create() -> Response:
    data = _json_body()
    name = str(data.get("name") or "").strip()
    breed = str(data.get("breed") or "").strip()
    coat = str(data.get("coat_color") or "").strip()
    temp = str(data.get("temperament") or "").strip()
    lvl = str(data.get("rider_level") or "Новичок").strip()
    status = str(data.get("status") or "Доступна").strip()
    photo_url = str(data.get("photo_url") or "").strip()

    if not name or not breed or not coat or not temp:
        return _err("Обязательные поля: name, breed, coat_color, temperament.", 400)
    if lvl not in VALID_LEVELS:
        return _err(f"rider_level должен быть одним из: {', '.join(VALID_LEVELS)}.", 400)
    if status not in VALID_HORSE_STATUSES:
        return _err(f"status должен быть одним из: {', '.join(VALID_HORSE_STATUSES)}.", 400)

    try:
        birth_year = int(data.get("birth_year", 2020))
    except (TypeError, ValueError):
        return _err("birth_year должен быть целым числом.", 400)
    if not (1985 <= birth_year <= 2026):
        return _err("birth_year должен быть в диапазоне 1985–2026.", 400)

    if photo_url and not (photo_url.startswith("http://") or photo_url.startswith("https://") or photo_url.startswith("/assets/")):
        return _err("photo_url должен начинаться с http://, https:// или /assets/.", 400)

    conn = storage.open_db()
    try:
        cur = conn.execute(
            """
            INSERT INTO horses(name, breed, coat_color, birth_year, rider_level, temperament, status, photo_url)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (name[:100], breed[:100], coat[:80], birth_year, lvl, temp[:500], status, photo_url[:500]),
        )
        conn.commit()
        created = conn.execute("SELECT * FROM horses WHERE id = ?", (cur.lastrowid,)).fetchone()
        return _ok({"horse": dict(created)}, 201)
    except sqlite3.IntegrityError:
        return _err(f"Лошадь с кличкой «{name}» уже существует.", 409)
    finally:
        conn.close()

@api_bp.route("/horses/<int:horse_id>", methods=["PATCH", "PUT"])
@_require_staff
def api_horse_update(horse_id: int) -> Response:
    data = _json_body()
    if not data:
        return _err("Передайте JSON-объект с полями для обновления.", 400)

    conn = storage.open_db()
    try:
        existing = conn.execute("SELECT * FROM horses WHERE id = ?", (horse_id,)).fetchone()
        if not existing:
            return _err(f"Лошадь с id={horse_id} не найдена.", 404)

        updates: list[str] = []
        params: list[Any] = []

        for field, max_len in (("name", 100), ("breed", 100), ("coat_color", 80), ("temperament", 500)):
            if field in data:
                val = str(data[field] or "").strip()
                if not val:
                    return _err(f"Поле {field} не может быть пустым.", 400)
                updates.append(f"{field} = ?")
                params.append(val[:max_len])

        if "birth_year" in data:
            try:
                yr = int(data["birth_year"])
            except (TypeError, ValueError):
                return _err("birth_year должен быть целым числом.", 400)
            if not (1985 <= yr <= 2026):
                return _err("birth_year должен быть в диапазоне 1985–2026.", 400)
            updates.append("birth_year = ?")
            params.append(yr)

        if "rider_level" in data:
            lvl = str(data["rider_level"] or "").strip()
            if lvl not in VALID_LEVELS:
                return _err(f"rider_level должен быть одним из: {', '.join(VALID_LEVELS)}.", 400)
            updates.append("rider_level = ?")
            params.append(lvl)

        if "status" in data:
            st = str(data["status"] or "").strip()
            if st not in VALID_HORSE_STATUSES:
                return _err(f"status должен быть одним из: {', '.join(VALID_HORSE_STATUSES)}.", 400)
            updates.append("status = ?")
            params.append(st)

        if "photo_url" in data:
            p_url = str(data["photo_url"] or "").strip()
            if p_url and not (p_url.startswith("http://") or p_url.startswith("https://") or p_url.startswith("/assets/")):
                return _err("photo_url должен начинаться с http://, https:// или /assets/.", 400)
            updates.append("photo_url = ?")
            params.append(p_url[:500])

        if not updates:
            return _err("Нет допустимых полей для обновления.", 400)

        params.append(horse_id)
        try:
            conn.execute(f"UPDATE horses SET {', '.join(updates)} WHERE id = ?", params)
            conn.commit()
        except sqlite3.IntegrityError:
            return _err("Лошадь с такой кличкой уже существует.", 409)

        updated = conn.execute("SELECT * FROM horses WHERE id = ?", (horse_id,)).fetchone()
        return _ok({"horse": dict(updated)})
    finally:
        conn.close()

@api_bp.route("/horses/<int:horse_id>", methods=["DELETE"])
@_require_staff
def api_horse_delete(horse_id: int) -> Response:
    conn = storage.open_db()
    try:
        existing = conn.execute("SELECT id FROM horses WHERE id = ?", (horse_id,)).fetchone()
        if not existing:
            return _err(f"Лошадь с id={horse_id} не найдена.", 404)

        linked = conn.execute("SELECT COUNT(*) FROM bookings WHERE horse_id = ?", (horse_id,)).fetchone()[0]
        if linked > 0:
            return _err(
                f"Невозможно удалить лошадь: на неё оформлено заявок ({linked}). Переведите её в статус «Отдых».",
                409,
            )

        conn.execute("DELETE FROM horses WHERE id = ?", (horse_id,))
        conn.commit()
        return _ok({"deleted_id": horse_id})
    finally:
        conn.close()

                                                                             
               
                                                                             

@api_bp.route("/services", methods=["GET"])
def api_services_list() -> Response:
    q = (request.args.get("q") or "").strip()
    max_price_raw = (request.args.get("max_price") or "").strip()

    sql = "SELECT * FROM services WHERE 1=1"
    params: list[Any] = []
    if max_price_raw:
        if not max_price_raw.isdigit():
            return _err("Параметр max_price должен быть положительным целым числом.", 400)
        sql += " AND price <= ?"
        params.append(int(max_price_raw))
    if q:
        like = f"%{q.lower()}%"
        sql += " AND (ru_lower(title) LIKE ? OR ru_lower(description) LIKE ?)"
        params.extend([like, like])
    sql += " ORDER BY price"

    conn = storage.open_db()
    try:
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
        return _ok({"count": len(rows), "services": rows})
    finally:
        conn.close()

@api_bp.route("/services/<int:service_id>", methods=["GET"])
def api_service_detail(service_id: int) -> Response:
    conn = storage.open_db()
    try:
        row = conn.execute("SELECT * FROM services WHERE id = ?", (service_id,)).fetchone()
        if not row:
            return _err(f"Услуга с id={service_id} не найдена.", 404)
        return _ok({"service": dict(row)})
    finally:
        conn.close()

@api_bp.route("/services", methods=["POST"])
@_require_staff
def api_service_create() -> Response:
    data = _json_body()
    title = str(data.get("title") or "").strip()
    description = str(data.get("description") or "").strip()
    try:
        duration_min = int(data.get("duration_min", 0))
        price = int(data.get("price", 0))
    except (TypeError, ValueError):
        return _err("duration_min и price должны быть целыми числами.", 400)

    if not title or not description:
        return _err("Обязательные поля: title, description, duration_min, price.", 400)
    if duration_min <= 0 or price <= 0:
        return _err("duration_min и price должны быть больше нуля.", 400)

    conn = storage.open_db()
    try:
        cur = conn.execute(
            "INSERT INTO services(title, duration_min, price, description) VALUES (?, ?, ?, ?)",
            (title[:120], duration_min, price, description[:500]),
        )
        conn.commit()
        created = conn.execute("SELECT * FROM services WHERE id = ?", (cur.lastrowid,)).fetchone()
        return _ok({"service": dict(created)}, 201)
    except sqlite3.IntegrityError:
        return _err(f"Услуга «{title}» уже существует.", 409)
    finally:
        conn.close()

@api_bp.route("/services/<int:service_id>", methods=["PATCH", "PUT"])
@_require_staff
def api_service_update(service_id: int) -> Response:
    data = _json_body()
    if not data:
        return _err("Передайте JSON-объект с полями для обновления.", 400)

    conn = storage.open_db()
    try:
        existing = conn.execute("SELECT * FROM services WHERE id = ?", (service_id,)).fetchone()
        if not existing:
            return _err(f"Услуга с id={service_id} не найдена.", 404)

        updates: list[str] = []
        params: list[Any] = []
        for field, max_len in (("title", 120), ("description", 500)):
            if field in data:
                val = str(data[field] or "").strip()
                if not val:
                    return _err(f"Поле {field} не может быть пустым.", 400)
                updates.append(f"{field} = ?")
                params.append(val[:max_len])
        for field in ("duration_min", "price"):
            if field in data:
                try:
                    num = int(data[field])
                except (TypeError, ValueError):
                    return _err(f"Поле {field} должно быть целым числом.", 400)
                if num <= 0:
                    return _err(f"Поле {field} должно быть больше нуля.", 400)
                updates.append(f"{field} = ?")
                params.append(num)

        if not updates:
            return _err("Нет допустимых полей для обновления.", 400)

        params.append(service_id)
        try:
            conn.execute(f"UPDATE services SET {', '.join(updates)} WHERE id = ?", params)
            conn.commit()
        except sqlite3.IntegrityError:
            return _err("Услуга с таким названием уже существует.", 409)

        updated = conn.execute("SELECT * FROM services WHERE id = ?", (service_id,)).fetchone()
        return _ok({"service": dict(updated)})
    finally:
        conn.close()

@api_bp.route("/services/<int:service_id>", methods=["DELETE"])
@_require_staff
def api_service_delete(service_id: int) -> Response:
    conn = storage.open_db()
    try:
        existing = conn.execute("SELECT id FROM services WHERE id = ?", (service_id,)).fetchone()
        if not existing:
            return _err(f"Услуга с id={service_id} не найдена.", 404)

        linked = conn.execute("SELECT COUNT(*) FROM bookings WHERE service_id = ?", (service_id,)).fetchone()[0]
        if linked > 0:
            return _err(f"Невозможно удалить услугу: с ней связаны заявки ({linked}).", 409)

        conn.execute("DELETE FROM services WHERE id = ?", (service_id,))
        conn.commit()
        return _ok({"deleted_id": service_id})
    finally:
        conn.close()

                                                                             
         
                                                                             

@api_bp.route("/trainers", methods=["GET"])
def api_trainers_list() -> Response:
    conn = storage.open_db()
    try:
        rows = [dict(r) for r in conn.execute("SELECT * FROM trainers ORDER BY id").fetchall()]
        return _ok({"count": len(rows), "trainers": rows})
    finally:
        conn.close()

@api_bp.route("/trainers/<int:trainer_id>", methods=["GET"])
def api_trainer_detail(trainer_id: int) -> Response:
    conn = storage.open_db()
    try:
        row = conn.execute("SELECT * FROM trainers WHERE id = ?", (trainer_id,)).fetchone()
        if not row:
            return _err(f"Тренер с id={trainer_id} не найден.", 404)
        return _ok({"trainer": dict(row)})
    finally:
        conn.close()

                                                                             
                                                
                                                                             

_BOOKING_SELECT = """
    SELECT b.*, s.title AS service_title, s.price AS service_price,
           h.name AS horse_name, t.full_name AS trainer_name
    FROM bookings b
    JOIN services s ON s.id = b.service_id
    LEFT JOIN horses h ON h.id = b.horse_id
    LEFT JOIN trainers t ON t.id = b.trainer_id
"""

@api_bp.route("/bookings", methods=["GET"])
def api_bookings_list() -> Response:
    is_admin = auth.is_staff_request(request)
    phone_q = (request.args.get("phone") or "").strip()
    status_q = (request.args.get("status") or "").strip()
    date_q = (request.args.get("date") or "").strip()
    horse_id_raw = (request.args.get("horse_id") or "").strip()

    if not is_admin and not phone_q:
        return _err(
            "Для просмотра всех заявок нужна авторизация администратора. Клиенты могут искать свои заявки по параметру ?phone=...",
            401,
        )

    sql = _BOOKING_SELECT + " WHERE 1=1"
    params: list[Any] = []

    if phone_q:
        norm = storage.normalize_phone(phone_q)
        if not is_admin and len(norm) < 4:
            return _err("Укажите не менее 4 цифр номера телефона для поиска заявок.", 400)
        if len(norm) >= 4:
            sql += " AND (phone_norm(b.client_phone) LIKE ? OR b.client_phone LIKE ?)"
            params.extend([f"%{norm}%", f"%{phone_q}%"])
        else:
            sql += " AND b.client_phone LIKE ?"
            params.append(f"%{phone_q}%")

    if status_q:
        if status_q not in VALID_BOOKING_STATUSES:
            return _err(f"Некорректный статус. Допустимые: {', '.join(VALID_BOOKING_STATUSES)}.", 400)
        sql += " AND b.status = ?"
        params.append(status_q)

    if date_q:
        if not DATE_RE.match(date_q):
            return _err("Параметр date должен быть в формате YYYY-MM-DD.", 400)
        sql += " AND b.visit_date = ?"
        params.append(date_q)

    if horse_id_raw:
        if not horse_id_raw.isdigit():
            return _err("Параметр horse_id должен быть целым числом.", 400)
        sql += " AND b.horse_id = ?"
        params.append(int(horse_id_raw))

    sql += " ORDER BY b.id DESC"

    conn = storage.open_db()
    try:
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
        return _ok({"count": len(rows), "bookings": rows})
    finally:
        conn.close()

@api_bp.route("/bookings/<int:booking_id>", methods=["GET"])
@_require_staff
def api_booking_detail(booking_id: int) -> Response:
    conn = storage.open_db()
    try:
        row = conn.execute(_BOOKING_SELECT + " WHERE b.id = ?", (booking_id,)).fetchone()
        if not row:
            return _err(f"Заявка с id={booking_id} не найдена.", 404)
        return _ok({"booking": dict(row)})
    finally:
        conn.close()

@api_bp.route("/bookings", methods=["POST"])
def api_booking_create() -> Response:
    data = _json_body()
    name = str(data.get("client_name") or "").strip()
    phone = str(data.get("client_phone") or "").strip()
    v_date = str(data.get("visit_date") or "").strip()
    v_time = str(data.get("visit_time") or "").strip()
    comment = str(data.get("comment") or "").strip()

    if len(name) < 2 or len(storage.normalize_phone(phone)) < 7:
        return _err("Укажите имя и корректный номер client_phone (не менее 7 цифр).", 400)
    if not DATE_RE.match(v_date) or not TIME_RE.match(v_time):
        return _err("Укажите корректные visit_date (YYYY-MM-DD) и visit_time (HH:MM).", 400)

    try:
        srv_id = int(data["service_id"])
    except (KeyError, TypeError, ValueError):
        return _err("Укажите корректный числовой service_id.", 400)

    horse_id: int | None = None
    if data.get("horse_id") not in (None, ""):
        try:
            horse_id = int(data["horse_id"])
        except (TypeError, ValueError):
            return _err("horse_id должен быть целым числом или null.", 400)

    trainer_id: int | None = None
    if data.get("trainer_id") not in (None, ""):
        try:
            trainer_id = int(data["trainer_id"])
        except (TypeError, ValueError):
            return _err("trainer_id должен быть целым числом или null.", 400)

    conn = storage.open_db()
    try:
        if not conn.execute("SELECT 1 FROM services WHERE id = ?", (srv_id,)).fetchone():
            return _err(f"Услуга с id={srv_id} не найдена.", 404)

        if horse_id is not None:
            horse = conn.execute("SELECT name, status FROM horses WHERE id = ?", (horse_id,)).fetchone()
            if not horse:
                return _err(f"Лошадь с id={horse_id} не найдена.", 404)
            if horse["status"] != "Доступна":
                return _err(f"Лошадь «{horse['name']}» сейчас на отдыхе.", 409)
            clash = conn.execute(
                "SELECT 1 FROM bookings WHERE horse_id = ? AND visit_date = ? AND visit_time = ? AND status IN ('Новая', 'Подтверждена')",
                (horse_id, v_date, v_time),
            ).fetchone()
            if clash:
                return _err(f"Лошадь «{horse['name']}» уже занята {v_date} в {v_time}.", 409)

        if trainer_id is not None:
            trainer = conn.execute("SELECT full_name FROM trainers WHERE id = ?", (trainer_id,)).fetchone()
            if not trainer:
                return _err(f"Тренер с id={trainer_id} не найден.", 404)
            clash_t = conn.execute(
                "SELECT 1 FROM bookings WHERE trainer_id = ? AND visit_date = ? AND visit_time = ? AND status IN ('Новая', 'Подтверждена')",
                (trainer_id, v_date, v_time),
            ).fetchone()
            if clash_t:
                return _err(f"Тренер {trainer['full_name']} уже занят {v_date} в {v_time}.", 409)

        client_id = storage.get_or_create_client(conn, name[:100], phone[:40])
        cur = conn.execute(
            """
            INSERT INTO bookings(client_id, client_name, client_phone, service_id, horse_id, trainer_id, visit_date, visit_time, comment)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (client_id, name[:100], phone[:40], srv_id, horse_id, trainer_id, v_date, v_time, comment[:500]),
        )
        conn.execute("UPDATE clients SET visits_count = visits_count + 1 WHERE id = ?", (client_id,))
        conn.commit()
        created = conn.execute(_BOOKING_SELECT + " WHERE b.id = ?", (cur.lastrowid,)).fetchone()
        return _ok({"booking": dict(created)}, 201)
    finally:
        conn.close()

@api_bp.route("/bookings/<int:booking_id>", methods=["PATCH", "PUT"])
@_require_staff
def api_booking_update(booking_id: int) -> Response:
    data = _json_body()
    if not data:
        return _err("Передайте JSON-объект с полями для обновления.", 400)

    conn = storage.open_db()
    try:
        existing = conn.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)).fetchone()
        if not existing:
            return _err(f"Заявка с id={booking_id} не найдена.", 404)

        updates: list[str] = []
        params: list[Any] = []

        if "status" in data:
            st = str(data["status"] or "").strip()
            if st not in VALID_BOOKING_STATUSES:
                return _err(f"status должен быть одним из: {', '.join(VALID_BOOKING_STATUSES)}.", 400)
            updates.append("status = ?")
            params.append(st)

        if "visit_date" in data:
            vd = str(data["visit_date"] or "").strip()
            if not DATE_RE.match(vd):
                return _err("visit_date должен быть в формате YYYY-MM-DD.", 400)
            updates.append("visit_date = ?")
            params.append(vd)

        if "visit_time" in data:
            vt = str(data["visit_time"] or "").strip()
            if not TIME_RE.match(vt):
                return _err("visit_time должен быть в формате HH:MM.", 400)
            updates.append("visit_time = ?")
            params.append(vt)

        if "comment" in data:
            updates.append("comment = ?")
            params.append(str(data["comment"] or "").strip()[:500])

        if not updates:
            return _err("Нет допустимых полей для обновления.", 400)

        params.append(booking_id)
        conn.execute(f"UPDATE bookings SET {', '.join(updates)} WHERE id = ?", params)
        conn.commit()
        updated = conn.execute(_BOOKING_SELECT + " WHERE b.id = ?", (booking_id,)).fetchone()
        return _ok({"booking": dict(updated)})
    finally:
        conn.close()

@api_bp.route("/bookings/<int:booking_id>", methods=["DELETE"])
@_require_staff
def api_booking_delete(booking_id: int) -> Response:
    conn = storage.open_db()
    try:
        existing = conn.execute("SELECT id FROM bookings WHERE id = ?", (booking_id,)).fetchone()
        if not existing:
            return _err(f"Заявка с id={booking_id} не найдена.", 404)
        conn.execute("DELETE FROM bookings WHERE id = ?", (booking_id,))
        conn.commit()
        return _ok({"deleted_id": booking_id})
    finally:
        conn.close()

                                                                             
               
                                                                             

@api_bp.route("/reviews", methods=["GET"])
def api_reviews_list() -> Response:
    min_rating_raw = (request.args.get("min_rating") or "").strip()
    sql = "SELECT * FROM reviews WHERE 1=1"
    params: list[Any] = []
    if min_rating_raw:
        if not min_rating_raw.isdigit() or not (1 <= int(min_rating_raw) <= 5):
            return _err("min_rating должен быть целым числом от 1 до 5.", 400)
        sql += " AND rating >= ?"
        params.append(int(min_rating_raw))
    sql += " ORDER BY id DESC"

    conn = storage.open_db()
    try:
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
        return _ok({"count": len(rows), "reviews": rows})
    finally:
        conn.close()

@api_bp.route("/reviews", methods=["POST"])
def api_review_create() -> Response:
    data = _json_body()
    author = str(data.get("author_name") or "").strip()
    body = str(data.get("body") or "").strip()
    try:
        rating = int(data.get("rating", 5))
    except (TypeError, ValueError):
        return _err("rating должен быть целым числом от 1 до 5.", 400)

    if len(author) < 2 or len(body) < 3:
        return _err("Укажите author_name (от 2 символов) и body (от 3 символов).", 400)
    if not (1 <= rating <= 5):
        return _err("rating должен быть в диапазоне от 1 до 5.", 400)

    conn = storage.open_db()
    try:
        client_id = storage.find_client_by_name(conn, author[:80])
        cur = conn.execute(
            "INSERT INTO reviews(client_id, author_name, rating, body) VALUES (?, ?, ?, ?)",
            (client_id, author[:80], rating, body[:1500]),
        )
        conn.commit()
        created = conn.execute("SELECT * FROM reviews WHERE id = ?", (cur.lastrowid,)).fetchone()
        return _ok({"review": dict(created)}, 201)
    finally:
        conn.close()

@api_bp.route("/reviews/<int:review_id>", methods=["DELETE"])
@_require_staff
def api_review_delete(review_id: int) -> Response:
    conn = storage.open_db()
    try:
        existing = conn.execute("SELECT id FROM reviews WHERE id = ?", (review_id,)).fetchone()
        if not existing:
            return _err(f"Отзыв с id={review_id} не найден.", 404)
        conn.execute("DELETE FROM reviews WHERE id = ?", (review_id,))
        conn.commit()
        return _ok({"deleted_id": review_id})
    finally:
        conn.close()

                                                                             
                                                         
                                                                             

@api_bp.route("/currency/convert", methods=["GET"])
def api_currency_convert() -> Response:
    currency = (request.args.get("currency") or "USD").strip().upper()
    mode = (request.args.get("mode") or request.args.get("api_mode") or "").strip().lower()
    if mode not in ("", "live", "demo", "offline"):
        return _err("Параметр mode должен быть live, demo или offline.", 400)

    service_id_raw = (request.args.get("service_id") or "").strip()
    amount_raw = (request.args.get("amount") or "").strip()

    title = "Произвольная сумма"
    price_rub: float

    if service_id_raw:
        if not service_id_raw.isdigit():
            return _err("service_id должен быть целым числом.", 400)
        conn = storage.open_db()
        try:
            row = conn.execute("SELECT title, price FROM services WHERE id = ?", (int(service_id_raw),)).fetchone()
        finally:
            conn.close()
        if not row:
            return _err(f"Услуга с id={service_id_raw} не найдена.", 404)
        title = row["title"]
        price_rub = float(row["price"])
    elif amount_raw:
        try:
            price_rub = float(amount_raw.replace(",", "."))
        except ValueError:
            return _err("amount должен быть числом.", 400)
        if price_rub <= 0:
            return _err("amount должен быть больше нуля.", 400)
    else:
        return _err("Укажите service_id или amount для пересчёта стоимости.", 400)

    result = currency_api.convert_service_price(title, price_rub, currency, mode=mode or None)
    if not result.get("ok"):
        return make_response(jsonify({**result, "code": 502}), 502)
    return make_response(jsonify(result), 200)

@api_bp.route("/weather", methods=["GET"])
def api_weather() -> Response:
    visit_date = (request.args.get("date") or "").strip()[:10] or None
    mode = (request.args.get("mode") or "").strip().lower() or None
    result = weather_api.fetch_riding_weather(visit_date=visit_date, mode=mode)
    return make_response(jsonify(result), 200 if result.get("ok") else 502)

@api_bp.route("/queries", methods=["GET"])
@_require_staff
def api_queries_list() -> Response:
    selected = (request.args.get("name") or "").strip()
    if not selected:
        return _ok({"count": len(queries.QUERY_CATALOG), "queries": queries.QUERY_CATALOG})
    if selected not in queries.QUERY_BY_NAME:
        return _err("Запрос не найден.", 404)
    conn = storage.open_db()
    try:
        res = queries.run_named_query(conn, selected, limit=100)
        return _ok({"name": selected, "columns": res["columns"], "rows": res["rows"], "count": len(res["rows"])})
    finally:
        conn.close()
