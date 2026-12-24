from __future__ import annotations

import csv
import io
import logging
import os
import re
import sqlite3
from pathlib import Path
from urllib.parse import quote

from flask import Flask, Response, jsonify, make_response, redirect, request, send_file, send_from_directory

from . import auth, currency_api, pages, queries, storage
from .api import api_bp

ADMIN_PASSWORD = auth.ADMIN_PASSWORD
ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"

ASSET_MAP = {
    "theme.css": "text/css; charset=utf-8",
    "app.js": "application/javascript; charset=utf-8",
    "emblem.svg": "image/svg+xml",
    "horse_placeholder.svg": "image/svg+xml",
}

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TIME_RE = re.compile(r"^\d{2}:\d{2}$")

def _html_response(html: str, status: int = 200) -> Response:
    resp = make_response(html, status)
    resp.headers["Content-Type"] = "text/html; charset=utf-8"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return resp

def create_app() -> Flask:
    app = Flask(__name__, static_folder=None)
    app.json.ensure_ascii = False
    app.json.sort_keys = False

    app.register_blueprint(api_bp)

    @app.route("/assets/<path:filename>", methods=["GET"])
    def serve_asset(filename: str) -> Response:
        if filename not in ASSET_MAP:
            return _html_response(pages.build_not_found(request.path), 404)
        resp = send_from_directory(str(ASSETS_DIR), filename, mimetype=ASSET_MAP[filename])
        resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        return resp

    @app.route("/favicon.ico", methods=["GET"])
    def favicon() -> Response:
        return send_from_directory(str(ASSETS_DIR), "emblem.svg", mimetype="image/svg+xml")

    @app.route("/", methods=["GET"])
    def home() -> Response:
        conn = storage.open_db()
        try:
            stats = {
                "horses": conn.execute("SELECT COUNT(*) FROM horses").fetchone()[0],
                "available_horses": conn.execute("SELECT COUNT(*) FROM horses WHERE status = 'Доступна'").fetchone()[0],
                "trainers": conn.execute("SELECT COUNT(*) FROM trainers").fetchone()[0],
                "bookings": conn.execute("SELECT COUNT(*) FROM bookings").fetchone()[0],
            }
            services = [dict(r) for r in conn.execute("SELECT * FROM services ORDER BY price").fetchall()]
            horses = [dict(r) for r in conn.execute("SELECT * FROM horses WHERE status = 'Доступна' ORDER BY id").fetchall()]
            return _html_response(pages.build_home(stats, services, horses))
        finally:
            conn.close()

    @app.get("/domain")
    def domain_page() -> Response:
        return _html_response(pages.build_domain())

    @app.get("/domain/diagram.png")
    def domain_diagram() -> Response:
        return send_from_directory(storage.PROJECT_ROOT, "StarUML.png")

    @app.route("/horses", methods=["GET"])
    def stable() -> Response:
        level = request.args.get("level", "")
        q = request.args.get("q", "").strip()
        only_avail = request.args.get("available") == "1"

        sql = "SELECT * FROM horses WHERE 1=1"
        params: list = []
        if level in ("Новичок", "Средний", "Опытный"):
            sql += " AND rider_level = ?"
            params.append(level)
        else:
            level = ""
        if only_avail:
            sql += " AND status = 'Доступна'"
        if q:
            like = f"%{q.lower()}%"
            sql += " AND (ru_lower(name) LIKE ? OR ru_lower(breed) LIKE ? OR ru_lower(coat_color) LIKE ? OR ru_lower(temperament) LIKE ?)"
            params.extend([like, like, like, like])
        sql += " ORDER BY CASE status WHEN 'Доступна' THEN 0 ELSE 1 END, id"

        conn = storage.open_db()
        try:
            horses = [dict(r) for r in conn.execute(sql, params).fetchall()]
            return _html_response(pages.build_stable(horses, level, q=q, only_available=only_avail))
        finally:
            conn.close()

    @app.route("/services", methods=["GET"])
    def services_page() -> Response:
        conn = storage.open_db()
        try:
            services = [dict(r) for r in conn.execute("SELECT * FROM services ORDER BY price").fetchall()]
            trainers = [dict(r) for r in conn.execute("SELECT * FROM trainers ORDER BY id").fetchall()]
        finally:
            conn.close()

        selected_currency = request.args.get("currency", "").strip().upper()
        selected_srv_id = request.args.get("service_id", "").strip()
        api_mode = request.args.get("api_mode", "").strip().lower()
        if api_mode not in ("", "live", "demo", "offline"):
            api_mode = ""

        conversion = None
        if selected_currency:
            target = None
            if selected_srv_id.isdigit():
                target = next((s for s in services if s["id"] == int(selected_srv_id)), None)
            if target is None and services:
                target = services[0]
                selected_srv_id = str(target["id"])
            if target is not None:
                conversion = currency_api.convert_service_price(
                    target["title"],
                    target["price"],
                    selected_currency,
                    mode=api_mode or None,
                )

        return _html_response(
            pages.build_price(
                services,
                trainers,
                conversion=conversion,
                selected_service_id=selected_srv_id,
                selected_currency=selected_currency or "USD",
                api_mode=api_mode,
            )
        )

    @app.route("/booking", methods=["GET", "POST"])
    def booking_page() -> Response:
        conn = storage.open_db()
        try:
            if request.method == "POST":
                name = request.form.get("client_name", "").strip()
                phone = request.form.get("client_phone", "").strip()
                v_date = request.form.get("visit_date", "").strip()
                v_time = request.form.get("visit_time", "").strip()
                if len(name) < 2 or len(storage.normalize_phone(phone)) < 7:
                    return redirect(f"/booking?err={quote('Укажите корректные имя и телефон.')}", code=303)
                if not DATE_RE.match(v_date) or not TIME_RE.match(v_time):
                    return redirect(f"/booking?err={quote('Укажите корректные дату и время визита.')}", code=303)
                if not request.form.get("service_id", "").isdigit():
                    return redirect(f"/booking?err={quote('Выберите программу из списка.')}", code=303)
                srv_id = int(request.form["service_id"])
                if not conn.execute("SELECT 1 FROM services WHERE id = ?", (srv_id,)).fetchone():
                    return redirect(f"/booking?err={quote('Выбранная программа не найдена.')}", code=303)

                horse_id = int(request.form["horse_id"]) if request.form.get("horse_id", "").isdigit() else None
                trainer_id = int(request.form["trainer_id"]) if request.form.get("trainer_id", "").isdigit() else None

                if horse_id is not None:
                    horse = conn.execute("SELECT name, status FROM horses WHERE id = ?", (horse_id,)).fetchone()
                    if not horse or horse["status"] != "Доступна":
                        return redirect(f"/booking?err={quote('Выбранная лошадь сейчас на отдыхе.')}", code=303)
                    clash = conn.execute(
                        "SELECT 1 FROM bookings WHERE horse_id = ? AND visit_date = ? AND visit_time = ? AND status IN ('Новая', 'Подтверждена')",
                        (horse_id, v_date, v_time),
                    ).fetchone()
                    if clash:
                        h_nm = horse["name"]
                        return redirect(f"/booking?err={quote(f'Лошадь «{h_nm}» уже занята {v_date} в {v_time}.')}", code=303)

                if trainer_id is not None:
                    trainer = conn.execute("SELECT full_name FROM trainers WHERE id = ?", (trainer_id,)).fetchone()
                    if not trainer:
                        trainer_id = None
                    else:
                        clash_t = conn.execute(
                            "SELECT 1 FROM bookings WHERE trainer_id = ? AND visit_date = ? AND visit_time = ? AND status IN ('Новая', 'Подтверждена')",
                            (trainer_id, v_date, v_time),
                        ).fetchone()
                        if clash_t:
                            t_nm = trainer["full_name"]
                            return redirect(f"/booking?err={quote(f'Тренер {t_nm} уже занят {v_date} в {v_time}.')}", code=303)

                client_id = storage.get_or_create_client(conn, name[:100], phone[:40])
                conn.execute(
                    """
                    INSERT INTO bookings(client_id, client_name, client_phone, service_id, horse_id, trainer_id, visit_date, visit_time, comment)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        client_id,
                        name[:100],
                        phone[:40],
                        srv_id,
                        horse_id,
                        trainer_id,
                        v_date,
                        v_time,
                        request.form.get("comment", "").strip()[:500],
                    ),
                )
                conn.execute("UPDATE clients SET visits_count = visits_count + 1 WHERE id = ?", (client_id,))
                conn.commit()
                return redirect("/booking?ok=1", code=303)

            services = [dict(r) for r in conn.execute("SELECT * FROM services ORDER BY price").fetchall()]
            horses = [dict(r) for r in conn.execute("SELECT * FROM horses ORDER BY name").fetchall()]
            trainers = [dict(r) for r in conn.execute("SELECT * FROM trainers ORDER BY full_name").fetchall()]
            phone_q = request.args.get("phone", "").strip()
            found = None
            if phone_q:
                norm = storage.normalize_phone(phone_q)
                if len(norm) >= 4:
                    rows = conn.execute(
                        """
                        SELECT b.*, s.title AS service_title, h.name AS horse_name, t.full_name AS trainer_name
                        FROM bookings b
                        JOIN services s ON s.id = b.service_id
                        LEFT JOIN horses h ON h.id = b.horse_id
                        LEFT JOIN trainers t ON t.id = b.trainer_id
                        WHERE phone_norm(b.client_phone) LIKE ? OR b.client_phone LIKE ?
                        ORDER BY b.id DESC
                        """,
                        (f"%{norm}%", f"%{phone_q}%"),
                    ).fetchall()
                else:
                    rows = conn.execute(
                        """
                        SELECT b.*, s.title AS service_title, h.name AS horse_name, t.full_name AS trainer_name
                        FROM bookings b
                        JOIN services s ON s.id = b.service_id
                        LEFT JOIN horses h ON h.id = b.horse_id
                        LEFT JOIN trainers t ON t.id = b.trainer_id
                        WHERE b.client_phone LIKE ?
                        ORDER BY b.id DESC
                        """,
                        (f"%{phone_q}%",),
                    ).fetchall()
                found = [dict(r) for r in rows]

            notice = (
                "Заявка успешно отправлена! Администратор свяжется с вами для подтверждения."
                if request.args.get("ok") == "1"
                else ""
            )
            return _html_response(
                pages.build_reserve(
                    services,
                    horses,
                    trainers,
                    selected_srv=request.args.get("service_id", ""),
                    selected_horse=request.args.get("horse_id", ""),
                    selected_trainer=request.args.get("trainer_id", ""),
                    phone_query=phone_q,
                    found=found,
                    notice=notice,
                    error=request.args.get("err", ""),
                )
            )
        finally:
            conn.close()

    @app.route("/reviews", methods=["GET", "POST"])
    def reviews_page() -> Response:
        conn = storage.open_db()
        try:
            if request.method == "POST":
                author = request.form.get("author_name", "").strip()
                body = request.form.get("body", "").strip()
                try:
                    rating = max(1, min(5, int(request.form.get("rating", "5"))))
                except ValueError:
                    rating = 5
                if len(author) < 2 or len(body) < 3:
                    return redirect(f"/reviews?err={quote('Заполните имя и текст отзыва.')}", code=303)
                client_id = storage.find_client_by_name(conn, author[:80])
                conn.execute(
                    "INSERT INTO reviews(client_id, author_name, rating, body) VALUES (?, ?, ?, ?)",
                    (client_id, author[:80], rating, body[:1500]),
                )
                conn.commit()
                return redirect("/reviews?ok=1", code=303)

            reviews = [dict(r) for r in conn.execute("SELECT * FROM reviews ORDER BY id DESC").fetchall()]
            notice = "Спасибо! Ваш отзыв опубликован." if request.args.get("ok") == "1" else ""
            return _html_response(
                pages.build_guestbook(reviews, notice=notice, error=request.args.get("err", ""))
            )
        finally:
            conn.close()

    @app.route("/admin", methods=["GET"])
    def admin_panel() -> Response:
        if not auth.is_staff_request(request):
            return _html_response(pages.build_staff_login())

        active_tab = request.args.get("tab", "bookings").strip()
        if active_tab not in ("bookings", "horses", "trainers", "services", "clients", "vet", "reviews", "queries"):
            active_tab = "bookings"

        st_filter = request.args.get("status", "")
        if st_filter not in ("Новая", "Подтверждена", "Завершена", "Отменена"):
            st_filter = ""

        conn = storage.open_db()
        try:
            sql = """
                SELECT b.*, s.title AS service_title, h.name AS horse_name, t.full_name AS trainer_name
                FROM bookings b
                JOIN services s ON s.id = b.service_id
                LEFT JOIN horses h ON h.id = b.horse_id
                LEFT JOIN trainers t ON t.id = b.trainer_id
            """
            params: list = []
            if st_filter:
                sql += " WHERE b.status = ?"
                params.append(st_filter)
            sql += " ORDER BY b.id DESC"
            bookings = [dict(r) for r in conn.execute(sql, params).fetchall()]
            horses = [dict(r) for r in conn.execute("SELECT * FROM horses ORDER BY id").fetchall()]
            trainers = [dict(r) for r in conn.execute("SELECT * FROM trainers ORDER BY id").fetchall()]
            services = [dict(r) for r in conn.execute("SELECT * FROM services ORDER BY price").fetchall()]
            clients = [dict(r) for r in conn.execute("SELECT * FROM clients ORDER BY visits_count DESC, id DESC").fetchall()]
            vet_logs = [
                dict(r)
                for r in conn.execute(
                    "SELECT v.*, h.name AS horse_name FROM vet_logs v JOIN horses h ON h.id = v.horse_id ORDER BY v.event_date DESC, v.id DESC"
                ).fetchall()
            ]
            reviews = [dict(r) for r in conn.execute("SELECT * FROM reviews ORDER BY id DESC").fetchall()]
            counts = {
                "total_bookings": conn.execute("SELECT COUNT(*) FROM bookings").fetchone()[0],
                "new_bookings": conn.execute("SELECT COUNT(*) FROM bookings WHERE status = 'Новая'").fetchone()[0],
                "confirmed_bookings": conn.execute("SELECT COUNT(*) FROM bookings WHERE status = 'Подтверждена'").fetchone()[0],
                "available_horses": conn.execute("SELECT COUNT(*) FROM horses WHERE status = 'Доступна'").fetchone()[0],
            }
            selected_query = request.args.get("query", queries.DEFAULT_QUERY_NAME).strip()
            if selected_query not in queries.QUERY_BY_NAME:
                selected_query = queries.DEFAULT_QUERY_NAME
            query_result = queries.run_named_query(conn, selected_query) if active_tab == "queries" else None
            table_counts = [
                {"name": tbl, "label": lbl, "count": int(conn.execute(f"SELECT COUNT(*) FROM [{tbl}]").fetchone()[0])}
                for tbl, lbl in queries.TABLE_SUMMARY_META
            ]
            notice = "Изменения сохранены." if request.args.get("ok") == "1" else ""
            return _html_response(
                pages.build_staff_panel(
                    bookings,
                    horses,
                    reviews,
                    counts,
                    status_filter=st_filter,
                    notice=notice,
                    error=request.args.get("err", ""),
                    active_tab=active_tab,
                    trainers=trainers,
                    services=services,
                    clients=clients,
                    vet_logs=vet_logs,
                    query_catalog=queries.QUERY_CATALOG,
                    query_result=query_result,
                    selected_query=selected_query,
                    table_counts=table_counts,
                )
            )
        finally:
            conn.close()

    @app.route("/admin/queries/export", methods=["GET"])
    def admin_export_query() -> Response:
        if not auth.is_staff_request(request):
            return _html_response(pages.build_staff_login("Требуется вход."), 403)
        qname = request.args.get("query", queries.DEFAULT_QUERY_NAME).strip()
        if qname not in queries.QUERY_BY_NAME:
            return _html_response(pages.build_not_found(request.path), 404)
        conn = storage.open_db()
        try:
            res = queries.run_named_query(conn, qname, limit=1000)
        finally:
            conn.close()
        buf = io.StringIO()
        writer = csv.writer(buf, delimiter=";")
        writer.writerow(res["columns"])
        writer.writerows(res["rows"])
        safe = re.sub(r"[^0-9A-Za-zА-Яа-яЁё_-]+", "_", qname).strip("_") or "query"
        return send_file(
            io.BytesIO(buf.getvalue().encode("utf-8-sig")),
            mimetype="text/csv", as_attachment=True, download_name=f"{safe}.csv",
        )

    @app.route("/admin/login", methods=["POST"])
    def admin_login() -> Response:
        pwd = request.form.get("password", "").strip()
        if auth.verify_password(pwd):
            resp = redirect("/admin", code=303)
            resp.set_cookie(auth.COOKIE_NAME, auth.get_admin_token(), path="/", httponly=True, samesite="Lax")
            return resp
        return _html_response(pages.build_staff_login("Неверный пароль администратора."), 401)

    @app.route("/admin/logout", methods=["POST"])
    def admin_logout() -> Response:
        resp = redirect("/", code=303)
        resp.set_cookie(auth.COOKIE_NAME, "", path="/", max_age=0)
        return resp

    @app.route("/admin/booking-status", methods=["POST"])
    def admin_booking_status() -> Response:
        if not auth.is_staff_request(request):
            return _html_response(pages.build_staff_login("Требуется вход."), 403)
        st = request.form.get("status", "Новая").strip()
        bid = request.form.get("booking_id", "").strip()
        if st in ("Новая", "Подтверждена", "Завершена", "Отменена") and bid.isdigit():
            conn = storage.open_db()
            try:
                conn.execute("UPDATE bookings SET status = ? WHERE id = ?", (st, int(bid)))
                conn.commit()
            finally:
                conn.close()
        return redirect("/admin?tab=bookings&ok=1", code=303)

    @app.route("/admin/horse-status", methods=["POST"])
    def admin_horse_status() -> Response:
        if not auth.is_staff_request(request):
            return _html_response(pages.build_staff_login("Требуется вход."), 403)
        hid_raw = request.form.get("horse_id", "").strip()
        if hid_raw.isdigit():
            hid = int(hid_raw)
            conn = storage.open_db()
            try:
                row = conn.execute("SELECT status FROM horses WHERE id = ?", (hid,)).fetchone()
                if row:
                    nxt = "Отдых" if row["status"] == "Доступна" else "Доступна"
                    conn.execute("UPDATE horses SET status = ? WHERE id = ?", (nxt, hid))
                    conn.commit()
            finally:
                conn.close()
        return redirect("/admin?tab=horses&ok=1", code=303)

    @app.route("/admin/add-horse", methods=["POST"])
    def admin_add_horse() -> Response:
        if not auth.is_staff_request(request):
            return _html_response(pages.build_staff_login("Требуется вход."), 403)
        name = request.form.get("name", "").strip()
        breed = request.form.get("breed", "").strip()
        coat = request.form.get("coat_color", "").strip()
        temp = request.form.get("temperament", "").strip()
        lvl = request.form.get("rider_level", "Новичок").strip()
        if lvl not in ("Новичок", "Средний", "Опытный"):
            lvl = "Новичок"
        try:
            year = max(1990, min(2026, int(request.form.get("birth_year", "2020"))))
        except ValueError:
            year = 2020
        if not name or not breed or not coat or not temp:
            return redirect(f"/admin?tab=horses&err={quote('Заполните все поля карточки лошади.')}", code=303)
        p_url = request.form.get("photo_url", "").strip()
        if p_url and not (p_url.startswith("http://") or p_url.startswith("https://") or p_url.startswith("/assets/")):
            p_url = ""
        conn = storage.open_db()
        try:
            conn.execute(
                "INSERT INTO horses(name, breed, coat_color, birth_year, rider_level, temperament, photo_url) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (name, breed, coat, year, lvl, temp, p_url[:500]),
            )
            conn.commit()
        except sqlite3.IntegrityError:
            return redirect(f"/admin?tab=horses&err={quote(f'Лошадь с кличкой «{name}» уже есть в базе.')}", code=303)
        finally:
            conn.close()
        return redirect("/admin?tab=horses&ok=1", code=303)

    @app.route("/admin/delete-horse", methods=["POST"])
    def admin_delete_horse() -> Response:
        if not auth.is_staff_request(request):
            return _html_response(pages.build_staff_login("Требуется вход."), 403)
        hid = request.form.get("horse_id", "").strip()
        if hid.isdigit():
            conn = storage.open_db()
            try:
                if conn.execute("SELECT 1 FROM bookings WHERE horse_id = ?", (int(hid),)).fetchone():
                    return redirect(f"/admin?tab=horses&err={quote('Нельзя удалить лошадь, указанную в заявках. Переведите её на отдых.')}", code=303)
                conn.execute("DELETE FROM horses WHERE id = ?", (int(hid),))
                conn.commit()
            finally:
                conn.close()
        return redirect("/admin?tab=horses&ok=1", code=303)

    @app.route("/admin/add-trainer", methods=["POST"])
    def admin_add_trainer() -> Response:
        if not auth.is_staff_request(request):
            return _html_response(pages.build_staff_login("Требуется вход."), 403)
        name = request.form.get("full_name", "").strip()
        spec = request.form.get("specialization", "").strip()
        phone = request.form.get("phone", "").strip()
        try:
            yrs = max(1, min(50, int(request.form.get("experience_yrs", "5"))))
        except ValueError:
            yrs = 5
        if len(name) < 2 or len(spec) < 2 or len(phone) < 5:
            return redirect(f"/admin?tab=trainers&err={quote('Заполните данные тренера.')}", code=303)
        conn = storage.open_db()
        try:
            conn.execute("INSERT INTO trainers(full_name, specialization, experience_yrs, phone) VALUES (?, ?, ?, ?)", (name, spec, yrs, phone))
            conn.commit()
        finally:
            conn.close()
        return redirect("/admin?tab=trainers&ok=1", code=303)

    @app.route("/admin/delete-trainer", methods=["POST"])
    def admin_delete_trainer() -> Response:
        if not auth.is_staff_request(request):
            return _html_response(pages.build_staff_login("Требуется вход."), 403)
        tid = request.form.get("trainer_id", "").strip()
        if tid.isdigit():
            conn = storage.open_db()
            try:
                if conn.execute("SELECT 1 FROM bookings WHERE trainer_id = ?", (int(tid),)).fetchone():
                    return redirect(f"/admin?tab=trainers&err={quote('У тренера есть связанные заявки.')}", code=303)
                conn.execute("DELETE FROM trainers WHERE id = ?", (int(tid),))
                conn.commit()
            finally:
                conn.close()
        return redirect("/admin?tab=trainers&ok=1", code=303)

    @app.route("/admin/add-service", methods=["POST"])
    def admin_add_service() -> Response:
        if not auth.is_staff_request(request):
            return _html_response(pages.build_staff_login("Требуется вход."), 403)
        title = request.form.get("title", "").strip()
        desc = request.form.get("description", "").strip()
        try:
            dur = max(15, min(480, int(request.form.get("duration_min", "60"))))
            price = max(100, int(request.form.get("price", "2000")))
        except ValueError:
            return redirect(f"/admin?tab=services&err={quote('Проверьте длительность и цену.')}", code=303)
        if len(title) < 2 or len(desc) < 3:
            return redirect(f"/admin?tab=services&err={quote('Заполните название и описание программы.')}", code=303)
        conn = storage.open_db()
        try:
            conn.execute("INSERT INTO services(title, duration_min, price, description) VALUES (?, ?, ?, ?)", (title, dur, price, desc))
            conn.commit()
        except sqlite3.IntegrityError:
            return redirect(f"/admin?tab=services&err={quote('Такая программа уже существует.')}", code=303)
        finally:
            conn.close()
        return redirect("/admin?tab=services&ok=1", code=303)

    @app.route("/admin/update-service", methods=["POST"])
    def admin_update_service() -> Response:
        if not auth.is_staff_request(request):
            return _html_response(pages.build_staff_login("Требуется вход."), 403)
        sid = request.form.get("service_id", "").strip()
        price_raw = request.form.get("price", "").strip()
        if sid.isdigit() and price_raw.isdigit() and int(price_raw) >= 100:
            conn = storage.open_db()
            try:
                conn.execute("UPDATE services SET price = ? WHERE id = ?", (int(price_raw), int(sid)))
                conn.commit()
            finally:
                conn.close()
        return redirect("/admin?tab=services&ok=1", code=303)

    @app.route("/admin/delete-service", methods=["POST"])
    def admin_delete_service() -> Response:
        if not auth.is_staff_request(request):
            return _html_response(pages.build_staff_login("Требуется вход."), 403)
        sid = request.form.get("service_id", "").strip()
        if sid.isdigit():
            conn = storage.open_db()
            try:
                if conn.execute("SELECT 1 FROM bookings WHERE service_id = ?", (int(sid),)).fetchone():
                    return redirect(f"/admin?tab=services&err={quote('Нельзя удалить услугу, на которую есть заявки.')}", code=303)
                conn.execute("DELETE FROM services WHERE id = ?", (int(sid),))
                conn.commit()
            finally:
                conn.close()
        return redirect("/admin?tab=services&ok=1", code=303)

    @app.route("/admin/add-client", methods=["POST"])
    def admin_add_client() -> Response:
        if not auth.is_staff_request(request):
            return _html_response(pages.build_staff_login("Требуется вход."), 403)
        name = request.form.get("full_name", "").strip()
        phone = request.form.get("phone", "").strip()
        email = request.form.get("email", "").strip()
        lvl = request.form.get("rider_level", "Новичок").strip()
        if lvl not in ("Новичок", "Средний", "Опытный"):
            lvl = "Новичок"
        try:
            visits = max(0, int(request.form.get("visits_count", "1")))
        except ValueError:
            visits = 1
        notes = request.form.get("notes", "").strip()[:300]
        if len(name) < 2 or len(phone) < 5:
            return redirect(f"/admin?tab=clients&err={quote('Заполните имя и телефон клиента.')}", code=303)
        conn = storage.open_db()
        try:
            conn.execute("INSERT INTO clients(full_name, phone, email, rider_level, visits_count, notes) VALUES (?, ?, ?, ?, ?, ?)", (name, phone, email, lvl, visits, notes))
            conn.commit()
        except sqlite3.IntegrityError:
            return redirect(f"/admin?tab=clients&err={quote('Клиент с таким телефоном уже есть в базе.')}", code=303)
        finally:
            conn.close()
        return redirect("/admin?tab=clients&ok=1", code=303)

    @app.route("/admin/delete-client", methods=["POST"])
    def admin_delete_client() -> Response:
        if not auth.is_staff_request(request):
            return _html_response(pages.build_staff_login("Требуется вход."), 403)
        cid = request.form.get("client_id", "").strip()
        if cid.isdigit():
            conn = storage.open_db()
            try:
                conn.execute("DELETE FROM clients WHERE id = ?", (int(cid),))
                conn.commit()
            finally:
                conn.close()
        return redirect("/admin?tab=clients&ok=1", code=303)

    @app.route("/admin/add-vet", methods=["POST"])
    def admin_add_vet() -> Response:
        if not auth.is_staff_request(request):
            return _html_response(pages.build_staff_login("Требуется вход."), 403)
        hid = request.form.get("horse_id", "").strip()
        ev_type = request.form.get("event_type", "").strip()
        ev_date = request.form.get("event_date", "").strip()
        spec = request.form.get("specialist", "").strip()
        st = request.form.get("status", "Выполнено").strip()
        if st not in ("Выполнено", "Запланировано"):
            st = "Выполнено"
        notes = request.form.get("notes", "").strip()[:500]
        if not hid.isdigit() or len(ev_type) < 2 or not DATE_RE.match(ev_date) or len(spec) < 2:
            return redirect(f"/admin?tab=vet&err={quote('Заполните все поля ветеринарной записи.')}", code=303)
        conn = storage.open_db()
        try:
            conn.execute("INSERT INTO vet_logs(horse_id, event_type, event_date, specialist, notes, status) VALUES (?, ?, ?, ?, ?, ?)", (int(hid), ev_type, ev_date, spec, notes, st))
            conn.commit()
        finally:
            conn.close()
        return redirect("/admin?tab=vet&ok=1", code=303)

    @app.route("/admin/delete-vet", methods=["POST"])
    def admin_delete_vet() -> Response:
        if not auth.is_staff_request(request):
            return _html_response(pages.build_staff_login("Требуется вход."), 403)
        vid = request.form.get("vet_id", "").strip()
        if vid.isdigit():
            conn = storage.open_db()
            try:
                conn.execute("DELETE FROM vet_logs WHERE id = ?", (int(vid),))
                conn.commit()
            finally:
                conn.close()
        return redirect("/admin?tab=vet&ok=1", code=303)

    @app.route("/admin/delete-review", methods=["POST"])
    def admin_delete_review() -> Response:
        if not auth.is_staff_request(request):
            return _html_response(pages.build_staff_login("Требуется вход."), 403)
        rid = request.form.get("review_id", "").strip()
        if rid.isdigit():
            conn = storage.open_db()
            try:
                conn.execute("DELETE FROM reviews WHERE id = ?", (int(rid),))
                conn.commit()
            finally:
                conn.close()
        return redirect("/admin?tab=reviews&ok=1", code=303)

    @app.errorhandler(404)
    def handle_404(_err):
        if request.path.startswith("/api"):
            return make_response(jsonify({"ok": False, "error": f"Эндпоинт {request.path} не найден.", "code": 404}), 404)
        return _html_response(pages.build_not_found(request.path), 404)

    @app.errorhandler(405)
    def handle_405(_err):
        if request.path.startswith("/api"):
            return make_response(jsonify({"ok": False, "error": "Метод HTTP не поддерживается для этого эндпоинта.", "code": 405}), 405)
        return _html_response(pages.build_not_found(request.path), 405)

    @app.errorhandler(500)
    def handle_500(_err):
        if request.path.startswith("/api"):
            return make_response(jsonify({"ok": False, "error": "Внутренняя ошибка сервера.", "code": 500}), 500)
        return _html_response(pages.build_not_found(request.path), 500)

    return app

app = create_app()

def start_server(host: str | None = None, port: int | None = None) -> None:
    import flask.cli

    storage.setup_database()
    bind_host = host or os.environ.get("UMA_HOST") or os.environ.get("CLUB_HOST") or "127.0.0.1"
    bind_port = port or int(os.environ.get("UMA_PORT") or os.environ.get("CLUB_PORT") or "8080")
    flask.cli.show_server_banner = lambda *_, **__: None
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    print(f"Запущено: http://{bind_host}:{bind_port}", flush=True)
    app.run(host=bind_host, port=bind_port, debug=False, threaded=True)
