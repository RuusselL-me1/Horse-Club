"""Веб-сервер конного клуба UMA Horse Club на стандартной библиотеке Python 3."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import db
import views

ADMIN_PASSWORD = os.environ.get("CLUB_ADMIN_PASSWORD", "club2026")
ADMIN_TOKEN = hmac.new(b"uma-horse-club-key", ADMIN_PASSWORD.encode(), hashlib.sha256).hexdigest()
STATIC_DIR = Path(__file__).resolve().parent / "static"


class ClubHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:  # noqa: A003
        return

    def _is_admin(self) -> bool:
        raw = self.headers.get("Cookie", "")
        c = cookies.SimpleCookie()
        c.load(raw)
        morsel = c.get("club_admin")
        return bool(morsel and hmac.compare_digest(morsel.value, ADMIN_TOKEN))

    def _send_html(self, html: str, status: int = 200, extra_headers: list[tuple[str, str]] | None = None) -> None:
        data = html.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (extra_headers or []):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _send_json(self, obj: object, status: int = 200) -> None:
        data = json.dumps(obj, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _redirect(self, location: str, extra_headers: list[tuple[str, str]] | None = None) -> None:
        self.send_response(303)
        self.send_header("Location", location)
        for k, v in (extra_headers or []):
            self.send_header(k, v)
        self.end_headers()

    def _read_form(self) -> dict[str, str]:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length).decode("utf-8", errors="replace")
        parsed = parse_qs(raw, keep_blank_values=True)
        return {k: v[0].strip() for k, v in parsed.items()}

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        qs = {k: v[0] for k, v in parse_qs(parsed.query).items()}

        if path == "/static/style.css":
            css = (STATIC_DIR / "style.css").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/css; charset=utf-8")
            self.send_header("Content-Length", str(len(css)))
            self.end_headers()
            self.wfile.write(css)
            return

        conn = db.get_conn()
        try:
            if path == "/":
                stats = {
                    "horses": conn.execute("SELECT COUNT(*) FROM horses").fetchone()[0],
                    "trainers": conn.execute("SELECT COUNT(*) FROM trainers").fetchone()[0],
                    "bookings": conn.execute("SELECT COUNT(*) FROM bookings").fetchone()[0],
                }
                services = conn.execute("SELECT * FROM services ORDER BY price").fetchall()
                horses = conn.execute("SELECT * FROM horses WHERE status = 'Доступна' ORDER BY id").fetchall()
                self._send_html(views.render_home(stats, services, horses))
                return

            if path == "/horses":
                level = qs.get("level", "")
                if level in ("Новичок", "Средний", "Опытный"):
                    horses = conn.execute("SELECT * FROM horses WHERE rider_level = ? ORDER BY id", (level,)).fetchall()
                else:
                    level = ""
                    horses = conn.execute("SELECT * FROM horses ORDER BY id").fetchall()
                self._send_html(views.render_horses(horses, level))
                return

            if path == "/services":
                services = conn.execute("SELECT * FROM services ORDER BY price").fetchall()
                trainers = conn.execute("SELECT * FROM trainers ORDER BY id").fetchall()
                self._send_html(views.render_services(services, trainers))
                return

            if path == "/booking":
                services = conn.execute("SELECT * FROM services ORDER BY price").fetchall()
                horses = conn.execute("SELECT * FROM horses ORDER BY name").fetchall()
                trainers = conn.execute("SELECT * FROM trainers ORDER BY full_name").fetchall()
                found = None
                if qs.get("phone", "").strip():
                    found = conn.execute(
                        """
                        SELECT b.*, s.title AS service_title
                        FROM bookings b JOIN services s ON s.id = b.service_id
                        WHERE b.client_phone LIKE ? ORDER BY b.id DESC
                        """,
                        (f"%{qs['phone'].strip()}%",),
                    ).fetchall()
                notice = "Заявка успешно отправлена! Администратор свяжется с вами для подтверждения." if qs.get("ok") == "1" else ""
                self._send_html(views.render_booking(services, horses, trainers, qs.get("service_id", ""), found, notice=notice))
                return

            if path == "/reviews":
                reviews = conn.execute("SELECT * FROM reviews ORDER BY id DESC").fetchall()
                notice = "Спасибо! Ваш отзыв опубликован." if qs.get("ok") == "1" else ""
                self._send_html(views.render_reviews(reviews, notice=notice))
                return

            if path == "/admin":
                if not self._is_admin():
                    self._send_html(views.render_admin_login())
                    return
                bookings = conn.execute(
                    """
                    SELECT b.*, s.title AS service_title, h.name AS horse_name
                    FROM bookings b
                    JOIN services s ON s.id = b.service_id
                    LEFT JOIN horses h ON h.id = b.horse_id
                    ORDER BY b.id DESC
                    """
                ).fetchall()
                horses = conn.execute("SELECT * FROM horses ORDER BY id").fetchall()
                notice = "Изменения сохранены." if qs.get("ok") == "1" else ""
                self._send_html(views.render_admin_panel(bookings, horses, notice=notice))
                return

            if path == "/api/horses":
                rows = [dict(r) for r in conn.execute("SELECT * FROM horses ORDER BY id").fetchall()]
                self._send_json({"count": len(rows), "horses": rows})
                return

            if path == "/api/services":
                rows = [dict(r) for r in conn.execute("SELECT * FROM services ORDER BY price").fetchall()]
                self._send_json({"count": len(rows), "services": rows})
                return

            self._send_html(views.layout("404", '<div class="wrap section"><div class="card"><h2>Страница не найдена</h2><a class="btn" href="/">На главную</a></div></div>'), status=404)
        finally:
            conn.close()

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        form = self._read_form()
        conn = db.get_conn()
        try:
            if path == "/booking":
                name = form.get("client_name", "")
                phone = form.get("client_phone", "")
                if len(name) < 2 or len(phone) < 5:
                    self._redirect("/booking")
                    return
                horse_id = int(form["horse_id"]) if form.get("horse_id", "").isdigit() else None
                trainer_id = int(form["trainer_id"]) if form.get("trainer_id", "").isdigit() else None
                conn.execute(
                    """
                    INSERT INTO bookings(client_name, client_phone, service_id, horse_id, trainer_id, visit_date, visit_time, comment)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (name, phone, int(form["service_id"]), horse_id, trainer_id, form.get("visit_date", ""), form.get("visit_time", ""), form.get("comment", "")),
                )
                conn.commit()
                self._redirect("/booking?ok=1")
                return

            if path == "/reviews":
                author = form.get("author_name", "")
                body = form.get("body", "")
                rating = max(1, min(5, int(form.get("rating", "5"))))
                if author and body:
                    conn.execute("INSERT INTO reviews(author_name, rating, body) VALUES (?, ?, ?)", (author, rating, body))
                    conn.commit()
                self._redirect("/reviews?ok=1")
                return

            if path == "/admin/login":
                if hmac.compare_digest(form.get("password", ""), ADMIN_PASSWORD):
                    self._redirect("/admin", [("Set-Cookie", f"club_admin={ADMIN_TOKEN}; Path=/; HttpOnly; SameSite=Lax")])
                else:
                    self._send_html(views.render_admin_login("Неверный пароль администратора."), status=401)
                return

            if path == "/admin/logout":
                self._redirect("/", [("Set-Cookie", "club_admin=; Path=/; Max-Age=0")])
                return

            if path == "/admin/booking-status":
                if not self._is_admin():
                    self._send_html(views.render_admin_login("Требуется вход."), status=403)
                    return
                status = form.get("status", "Новая")
                if status in ("Новая", "Подтверждена", "Завершена", "Отменена"):
                    conn.execute("UPDATE bookings SET status = ? WHERE id = ?", (status, int(form["booking_id"])))
                    conn.commit()
                self._redirect("/admin?ok=1")
                return

            if path == "/admin/add-horse":
                if not self._is_admin():
                    self._send_html(views.render_admin_login("Требуется вход."), status=403)
                    return
                conn.execute(
                    "INSERT INTO horses(name, breed, coat_color, birth_year, rider_level, temperament) VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        form["name"],
                        form["breed"],
                        form["coat_color"],
                        int(form.get("birth_year", "2020")),
                        form.get("rider_level", "Новичок"),
                        form["temperament"],
                    ),
                )
                conn.commit()
                self._redirect("/admin?ok=1")
                return

            self._redirect("/")
        finally:
            conn.close()


def run() -> None:
    db.init_and_seed()
    host = os.environ.get("CLUB_HOST", "127.0.0.1")
    port = int(os.environ.get("CLUB_PORT", "8080"))
    server = ThreadingHTTPServer((host, port), ClubHandler)
    print(f"UMA Horse Club запущен: http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    run()
