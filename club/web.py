"""HTTP-сервер и маршрутизация информационной системы UMA Horse Club (Python 3 stdlib)."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import sqlite3
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

from . import currency_api, pages, storage

ADMIN_PASSWORD = os.environ.get("CLUB_ADMIN_PASSWORD", "club2026")
ADMIN_TOKEN = hmac.new(b"uma-horse-club-session", ADMIN_PASSWORD.encode(), hashlib.sha256).hexdigest()
ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"

ASSET_MAP = {
    "/assets/theme.css": ("theme.css", "text/css; charset=utf-8"),
    "/assets/app.js": ("app.js", "application/javascript; charset=utf-8"),
    "/assets/emblem.svg": ("emblem.svg", "image/svg+xml"),
    "/assets/horse_placeholder.svg": ("horse_placeholder.svg", "image/svg+xml"),
    "/favicon.ico": ("emblem.svg", "image/svg+xml"),
}

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TIME_RE = re.compile(r"^\d{2}:\d{2}$")


class HorseClubHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:  # noqa: A003
        return

    def _is_staff(self) -> bool:
        raw = self.headers.get("Cookie", "")
        jar = cookies.SimpleCookie()
        try:
            jar.load(raw)
        except Exception:
            return False
        item = jar.get("uma_staff")
        return bool(item and hmac.compare_digest(item.value, ADMIN_TOKEN))

    def _reply_html(self, html: str, status: int = 200, headers: list[tuple[str, str]] | None = None) -> None:
        blob = html.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(blob)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        for k, v in (headers or []):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(blob)

    def _reply_json(self, payload: object, status: int = 200) -> None:
        blob = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(blob)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(blob)

    def _redirect(self, location: str, headers: list[tuple[str, str]] | None = None) -> None:
        self.send_response(303)
        self.send_header("Location", location)
        for k, v in (headers or []):
            self.send_header(k, v)
        self.end_headers()

    def _read_post(self) -> dict[str, str]:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        raw = self.rfile.read(max(0, min(length, 65536))).decode("utf-8", errors="replace")
        parsed = parse_qs(raw, keep_blank_values=True)
        return {k: v[0].strip() for k, v in parsed.items()}

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        qs = {k: v[0] for k, v in parse_qs(parsed.query).items()}

        if path in ASSET_MAP:
            fname, mime = ASSET_MAP[path]
            fpath = ASSETS_DIR / fname
            if fpath.exists():
                blob = fpath.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", mime)
                self.send_header("Content-Length", str(len(blob)))
                self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
                self.end_headers()
                self.wfile.write(blob)
                return

        conn = storage.open_db()
        try:
            if path == "/":
                stats = {
                    "horses": conn.execute("SELECT COUNT(*) FROM horses").fetchone()[0],
                    "available_horses": conn.execute("SELECT COUNT(*) FROM horses WHERE status = 'Доступна'").fetchone()[0],
                    "trainers": conn.execute("SELECT COUNT(*) FROM trainers").fetchone()[0],
                    "bookings": conn.execute("SELECT COUNT(*) FROM bookings").fetchone()[0],
                }
                services = [dict(r) for r in conn.execute("SELECT * FROM services ORDER BY price").fetchall()]
                horses = [dict(r) for r in conn.execute("SELECT * FROM horses WHERE status = 'Доступна' ORDER BY id").fetchall()]
                self._reply_html(pages.build_home(stats, services, horses))
                return

            if path == "/horses":
                level = qs.get("level", "")
                q = qs.get("q", "").strip()
                only_avail = qs.get("available") == "1"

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
                horses = [dict(r) for r in conn.execute(sql, params).fetchall()]
                self._reply_html(pages.build_stable(horses, level, q=q, only_available=only_avail))
                return

            if path == "/services":
                services = [dict(r) for r in conn.execute("SELECT * FROM services ORDER BY price").fetchall()]
                trainers = [dict(r) for r in conn.execute("SELECT * FROM trainers ORDER BY id").fetchall()]
                selected_currency = qs.get("currency", "").strip().upper()
                selected_srv_id = qs.get("service_id", "").strip()
                api_mode = qs.get("api_mode", "").strip().lower()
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
                self._reply_html(
                    pages.build_price(
                        services,
                        trainers,
                        conversion=conversion,
                        selected_service_id=selected_srv_id,
                        selected_currency=selected_currency or "USD",
                        api_mode=api_mode,
                    )
                )
                return

            if path == "/booking":
                services = [dict(r) for r in conn.execute("SELECT * FROM services ORDER BY price").fetchall()]
                horses = [dict(r) for r in conn.execute("SELECT * FROM horses ORDER BY name").fetchall()]
                trainers = [dict(r) for r in conn.execute("SELECT * FROM trainers ORDER BY full_name").fetchall()]
                phone_q = qs.get("phone", "").strip()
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
                    if qs.get("ok") == "1"
                    else ""
                )
                self._reply_html(
                    pages.build_reserve(
                        services, horses, trainers,
                        selected_srv=qs.get("service_id", ""),
                        selected_horse=qs.get("horse_id", ""),
                        selected_trainer=qs.get("trainer_id", ""),
                        phone_query=phone_q,
                        found=found,
                        notice=notice,
                        error=qs.get("err", ""),
                    )
                )
                return

            if path == "/reviews":
                reviews = [dict(r) for r in conn.execute("SELECT * FROM reviews ORDER BY id DESC").fetchall()]
                notice = "Спасибо! Ваш отзыв опубликован." if qs.get("ok") == "1" else ""
                self._reply_html(pages.build_guestbook(reviews, notice=notice, error=qs.get("err", "")))
                return

            if path == "/admin":
                if not self._is_staff():
                    self._reply_html(pages.build_staff_login())
                    return
                st_filter = qs.get("status", "")
                if st_filter not in ("Новая", "Подтверждена", "Завершена", "Отменена"):
                    st_filter = ""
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
                reviews = [dict(r) for r in conn.execute("SELECT * FROM reviews ORDER BY id DESC").fetchall()]
                counts = {
                    "total_bookings": conn.execute("SELECT COUNT(*) FROM bookings").fetchone()[0],
                    "new_bookings": conn.execute("SELECT COUNT(*) FROM bookings WHERE status = 'Новая'").fetchone()[0],
                    "confirmed_bookings": conn.execute("SELECT COUNT(*) FROM bookings WHERE status = 'Подтверждена'").fetchone()[0],
                    "available_horses": conn.execute("SELECT COUNT(*) FROM horses WHERE status = 'Доступна'").fetchone()[0],
                }
                notice = "Изменения сохранены." if qs.get("ok") == "1" else ""
                self._reply_html(
                    pages.build_staff_panel(
                        bookings, horses, reviews, counts,
                        status_filter=st_filter, notice=notice, error=qs.get("err", ""),
                    )
                )
                return

            if path == "/api/horses":
                rows = [dict(r) for r in conn.execute("SELECT * FROM horses ORDER BY id").fetchall()]
                self._reply_json({"count": len(rows), "horses": rows})
                return

            if path == "/api/services":
                rows = [dict(r) for r in conn.execute("SELECT * FROM services ORDER BY price").fetchall()]
                self._reply_json({"count": len(rows), "services": rows})
                return

            if path == "/api/trainers":
                rows = [dict(r) for r in conn.execute("SELECT * FROM trainers ORDER BY id").fetchall()]
                self._reply_json({"count": len(rows), "trainers": rows})
                return

            if path == "/api/stats":
                self._reply_json({
                    "horses": conn.execute("SELECT COUNT(*) FROM horses").fetchone()[0],
                    "available_horses": conn.execute("SELECT COUNT(*) FROM horses WHERE status = 'Доступна'").fetchone()[0],
                    "trainers": conn.execute("SELECT COUNT(*) FROM trainers").fetchone()[0],
                    "services": conn.execute("SELECT COUNT(*) FROM services").fetchone()[0],
                    "bookings": conn.execute("SELECT COUNT(*) FROM bookings").fetchone()[0],
                    "reviews": conn.execute("SELECT COUNT(*) FROM reviews").fetchone()[0],
                })
                return

            self._reply_html(pages.build_not_found(path), status=404)
        finally:
            conn.close()

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        form = self._read_post()
        conn = storage.open_db()
        try:
            if path == "/booking":
                name = form.get("client_name", "")
                phone = form.get("client_phone", "")
                v_date = form.get("visit_date", "")
                v_time = form.get("visit_time", "")
                if len(name) < 2 or len(phone) < 5:
                    self._redirect(f"/booking?err={quote('Укажите корректные имя и телефон.')}")
                    return
                if not DATE_RE.match(v_date) or not TIME_RE.match(v_time):
                    self._redirect(f"/booking?err={quote('Укажите корректные дату и время визита.')}")
                    return
                if not form.get("service_id", "").isdigit():
                    self._redirect(f"/booking?err={quote('Выберите программу из списка.')}")
                    return
                srv_id = int(form["service_id"])
                if not conn.execute("SELECT 1 FROM services WHERE id = ?", (srv_id,)).fetchone():
                    self._redirect(f"/booking?err={quote('Выбранная программа не найдена.')}")
                    return

                horse_id = int(form["horse_id"]) if form.get("horse_id", "").isdigit() else None
                trainer_id = int(form["trainer_id"]) if form.get("trainer_id", "").isdigit() else None

                if horse_id is not None:
                    horse = conn.execute("SELECT name, status FROM horses WHERE id = ?", (horse_id,)).fetchone()
                    if not horse or horse["status"] != "Доступна":
                        self._redirect(f"/booking?err={quote('Выбранная лошадь сейчас на отдыхе.')}")
                        return
                    clash = conn.execute(
                        "SELECT 1 FROM bookings WHERE horse_id = ? AND visit_date = ? AND visit_time = ? AND status IN ('Новая', 'Подтверждена')",
                        (horse_id, v_date, v_time),
                    ).fetchone()
                    if clash:
                        h_nm = horse["name"]
                        self._redirect(f"/booking?err={quote(f'Лошадь «{h_nm}» уже занята {v_date} в {v_time}.')}")
                        return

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
                            self._redirect(f"/booking?err={quote(f'Тренер {t_nm} уже занят {v_date} в {v_time}.')}")
                            return

                conn.execute(
                    """
                    INSERT INTO bookings(client_name, client_phone, service_id, horse_id, trainer_id, visit_date, visit_time, comment)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (name[:100], phone[:40], srv_id, horse_id, trainer_id, v_date, v_time, form.get("comment", "")[:500]),
                )
                conn.commit()
                self._redirect("/booking?ok=1")
                return

            if path == "/reviews":
                author = form.get("author_name", "")
                body = form.get("body", "")
                try:
                    rating = max(1, min(5, int(form.get("rating", "5"))))
                except ValueError:
                    rating = 5
                if len(author) < 2 or len(body) < 3:
                    self._redirect(f"/reviews?err={quote('Заполните имя и текст отзыва.')}")
                    return
                conn.execute("INSERT INTO reviews(author_name, rating, body) VALUES (?, ?, ?)", (author[:80], rating, body[:1500]))
                conn.commit()
                self._redirect("/reviews?ok=1")
                return

            if path == "/admin/login":
                if hmac.compare_digest(form.get("password", ""), ADMIN_PASSWORD):
                    self._redirect("/admin", [("Set-Cookie", f"uma_staff={ADMIN_TOKEN}; Path=/; HttpOnly; SameSite=Lax")])
                else:
                    self._reply_html(pages.build_staff_login("Неверный пароль администратора."), status=401)
                return

            if path == "/admin/logout":
                self._redirect("/", [("Set-Cookie", "uma_staff=; Path=/; Max-Age=0")])
                return

            if path == "/admin/booking-status":
                if not self._is_staff():
                    self._reply_html(pages.build_staff_login("Требуется вход."), status=403)
                    return
                st = form.get("status", "Новая")
                if st in ("Новая", "Подтверждена", "Завершена", "Отменена") and form.get("booking_id", "").isdigit():
                    conn.execute("UPDATE bookings SET status = ? WHERE id = ?", (st, int(form["booking_id"])))
                    conn.commit()
                self._redirect("/admin?ok=1")
                return

            if path == "/admin/horse-status":
                if not self._is_staff():
                    self._reply_html(pages.build_staff_login("Требуется вход."), status=403)
                    return
                if form.get("horse_id", "").isdigit():
                    hid = int(form["horse_id"])
                    row = conn.execute("SELECT status FROM horses WHERE id = ?", (hid,)).fetchone()
                    if row:
                        nxt = "Отдых" if row["status"] == "Доступна" else "Доступна"
                        conn.execute("UPDATE horses SET status = ? WHERE id = ?", (nxt, hid))
                        conn.commit()
                self._redirect("/admin?ok=1")
                return

            if path == "/admin/add-horse":
                if not self._is_staff():
                    self._reply_html(pages.build_staff_login("Требуется вход."), status=403)
                    return
                name = form.get("name", "")
                breed = form.get("breed", "")
                coat = form.get("coat_color", "")
                temp = form.get("temperament", "")
                lvl = form.get("rider_level", "Новичок")
                if lvl not in ("Новичок", "Средний", "Опытный"):
                    lvl = "Новичок"
                try:
                    year = max(1990, min(2026, int(form.get("birth_year", "2020"))))
                except ValueError:
                    year = 2020
                if not name or not breed or not coat or not temp:
                    self._redirect(f"/admin?err={quote('Заполните все поля карточки лошади.')}")
                    return
                try:
                    p_url = form.get("photo_url", "").strip()
                    if p_url and not (p_url.startswith("http://") or p_url.startswith("https://") or p_url.startswith("/assets/")):
                        p_url = ""
                    conn.execute(
                        "INSERT INTO horses(name, breed, coat_color, birth_year, rider_level, temperament, photo_url) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (name, breed, coat, year, lvl, temp, p_url[:500]),
                    )
                    conn.commit()
                except sqlite3.IntegrityError:
                    self._redirect(f"/admin?err={quote(f'Лошадь с кличкой «{name}» уже есть в базе.')}")
                    return
                self._redirect("/admin?ok=1")
                return

            if path == "/admin/delete-review":
                if not self._is_staff():
                    self._reply_html(pages.build_staff_login("Требуется вход."), status=403)
                    return
                if form.get("review_id", "").isdigit():
                    conn.execute("DELETE FROM reviews WHERE id = ?", (int(form["review_id"]),))
                    conn.commit()
                self._redirect("/admin?ok=1")
                return

            self._redirect("/")
        finally:
            conn.close()


def start_server(host: str | None = None, port: int | None = None) -> None:
    storage.setup_database()
    bind_host = host or os.environ.get("CLUB_HOST", "127.0.0.1")
    bind_port = port or int(os.environ.get("CLUB_PORT", "8080"))
    httpd = ThreadingHTTPServer((bind_host, bind_port), HorseClubHandler)
    print(f"UMA Horse Club запущен: http://{bind_host}:{bind_port}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
