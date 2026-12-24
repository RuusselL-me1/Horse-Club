from __future__ import annotations

from datetime import date, timedelta
from html import escape as e
from pathlib import Path
from string import Template
from urllib.parse import quote

TPL_DIR = Path(__file__).resolve().parent / "templates"
ASSET_VER = "5"

MONTHS_RU = {
    1: "янв", 2: "фев", 3: "мар", 4: "апр", 5: "мая", 6: "июн",
    7: "июл", 8: "авг", 9: "сен", 10: "окт", 11: "ноя", 12: "дек",
}

                                                                 
PHOTO_FALLBACKS = {
    "Голд Шип (Gold Ship)": "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcQrCxrzF1AmlPPl8ln3TvwAxFuA_cN78onV4K0h1Xqjj48kYWQfLsMvTK6p&s=10",
    "Мэйсё Дото (Meisho Doto)": "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcTpj-fsipjZNp7U4doARTBe8C6ChzyAU9oAL-M4DZRv0R-gDWe0wrNZJWtP&s=10",
    "Дайва Скарлет (Daiwa Scarlet)": "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcRvC1iUGPrJkgr5qQnicYatG9KlWzOdedPurMjOxRtyqKFyXCkqC5kCbgg&s=10",
    "Китасан Блэк (Kitasan Black)": "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcSQ0uH1fXAfCvZXT93nB5RwwBS-KdyDg4uJHhDDDuobbCHJ74utIXklR15v&s=10",
    "Сатоно Даймонд (Satono Diamond)": "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcSq3-k21JHybd_3Eq6BxvSR_Gd6avXGTcbpKyN1OOWQkFppX_Dhb4fGYVA&s=10",
    "Орфевр (Orfevre)": "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcSwBtVq5I7EM4zPwEW9qv58OUdDQnK2oYK5tWWnNOkkWWUw9E3rREmJVw0&s=10",
}

def _tpl(name: str) -> Template:
    return Template((TPL_DIR / name).read_text(encoding="utf-8"))

def fmt_rub(val: int | float) -> str:
    return f"{int(round(val)):,}".replace(",", " ") + " ₽"

def plural_ru(n: int, one: str, few: str, many: str) -> str:
    v = abs(int(n))
    r100, r10 = v % 100, v % 10
    if 11 <= r100 <= 14:
        w = many
    elif r10 == 1:
        w = one
    elif 2 <= r10 <= 4:
        w = few
    else:
        w = many
    return f"{v} {w}"

def fmt_date(iso_str: str) -> str:
    raw = (iso_str or "").strip()[:10]
    parts = raw.split("-")
    if len(parts) == 3 and all(p.isdigit() for p in parts):
        y, m, d = int(parts[0]), int(parts[1]), int(parts[2])
        if 1 <= m <= 12:
            return f"{d} {MONTHS_RU[m]} {y}"
    return raw

def horse_age(birth_year: int) -> str:
    return plural_ru(max(1, date.today().year - int(birth_year)), "год", "года", "лет")

def monogram(name: str) -> str:
    parts = [p for p in (name or "").strip().split() if p]
    if not parts:
        return "УК"
    return parts[0][:2].upper() if len(parts) == 1 else (parts[0][0] + parts[1][0]).upper()

def coat_class(coat: str) -> str:
    low = (coat or "").lower()
    if "сер" in low:
        return "coat-dapple"
    if "тёмно-гнед" in low or "темно-гнед" in low:
        return "coat-black"
    if "гнед" in low:
        return "coat-bay"
    if "ворон" in low or "чёрн" in low or "черн" in low:
        return "coat-black"
    if "пег" in low:
        return "coat-pinto"
    if "рыж" in low:
        return "coat-chest"
    if "бел" in low:
        return "coat-white"
    return "coat-other"

def status_stamp(status: str) -> str:
    return {
        "Новая": "stamp-brass",
        "Подтверждена": "stamp-cognac",
        "Завершена": "stamp-ok",
        "Отменена": "stamp-danger",
    }.get(status, "")

def level_stamp(level: str) -> str:
    return {
        "Новичок": "stamp-ok",
        "Средний": "stamp-brass",
        "Опытный": "stamp-cognac",
    }.get(level, "")

def _horse_photo(h: dict) -> tuple[str, str]:
    primary = (h.get("photo_url") or "").strip() or "/assets/horse_placeholder.svg"
    fallback = PHOTO_FALLBACKS.get(h.get("name", ""), "/assets/horse_placeholder.svg")
    return primary, fallback

def _render_shell(title: str, content: str, current_path: str = "/", notice: str = "", error: str = "") -> str:
    banners = ""
    if notice:
        banners += (
            f'<div class="shell banner-wrap"><div class="banner">'
            f'<span>{e(notice)}</span>'
            f'<button type="button" class="banner-close" data-banner-close aria-label="Закрыть">&times;</button>'
            f'</div></div>'
        )
    if error:
        banners += (
            f'<div class="shell banner-wrap"><div class="banner banner-err">'
            f'<span>{e(error)}</span>'
            f'<button type="button" class="banner-close" data-banner-close aria-label="Закрыть">&times;</button>'
            f'</div></div>'
        )

    return _tpl("shell.html").safe_substitute(
        page_title=e(title),
        ver=ASSET_VER,
        nav_horses="is-active" if current_path.startswith("/horses") else "",
        nav_services="is-active" if current_path.startswith("/services") else "",
        nav_reviews="is-active" if current_path.startswith("/reviews") else "",
        nav_domain="is-active" if current_path == "/domain" else "",
        nav_booking="is-active" if current_path.startswith("/booking") else "",
        banners=banners,
        content=content,
    )

def build_domain() -> str:
    return _render_shell("Предметная область", _tpl("domain.html").substitute(), "/domain")

def _horse_dossier_html(h: dict) -> str:
    avail = h["status"] == "Доступна"
    photo_src, photo_fb = _horse_photo(h)
    action = (
        f'<a class="btn btn-sm" href="/booking?horse_id={h["id"]}">Записаться</a>'
        if avail
        else '<span class="muted" style="font-size:0.83rem;">На плановом отдыхе</span>'
    )
    return (
        f'<article class="dossier">'
        f'  <div class="dossier-photo">'
        f'    <img src="{e(photo_src)}" data-fallback="{e(photo_fb)}" alt="{e(h["name"])}" loading="lazy" referrerpolicy="no-referrer">'
        f'  </div>'
        f'  <div class="dossier-body">'
        f'    <div class="dossier-top">'
        f'      <div class="dossier-id">'
        f'        <span class="coat-swatch {coat_class(h["coat_color"])}" title="Масть: {e(h["coat_color"])}"></span>'
        f'        <div><h3 class="dossier-name">{e(h["name"])}</h3><div class="dossier-breed">{e(h["breed"])}</div></div>'
        f'      </div>'
        f'      <span class="stamp {"stamp-ok" if avail else ""}">{e(h["status"])}</span>'
        f'    </div>'
        f'    <div class="spec-pair">'
        f'      <div class="spec-cell"><span>Масть</span><strong>{e(h["coat_color"])}</strong></div>'
        f'      <div class="spec-cell"><span>Возраст</span><strong class="num">{horse_age(h["birth_year"])} ({h["birth_year"]})</strong></div>'
        f'      <div class="spec-cell"><span>Уровень</span><span class="stamp {level_stamp(h["rider_level"])}">{e(h["rider_level"])}</span></div>'
        f'    </div>'
        f'    <p class="dossier-note">«{e(h["temperament"])}»</p>'
        f'    <div class="dossier-foot">'
        f'      <span class="muted" style="font-size:0.82rem;">Карточка #{h["id"]}</span>'
        f'      {action}'
        f'    </div>'
        f'  </div>'
        f'</article>'
    )

def _ledger_row_html(s: dict) -> str:
    return (
        f'<div class="ledger-row">'
        f'  <div><h3 class="ledger-title">{e(s["title"])}</h3><p class="ledger-desc">{e(s["description"])}</p></div>'
        f'  <div class="ledger-price"><strong>{fmt_rub(s["price"])}</strong><span>{s["duration_min"]} мин</span></div>'
        f'  <div><a class="btn btn-line btn-sm" href="/booking?service_id={s["id"]}">Выбрать</a></div>'
        f'</div>'
    )

def build_home(stats: dict, services: list, horses: list) -> str:
    min_price = f"от {fmt_rub(services[0]['price'])}" if services else "от 1 200 ₽"
    content = _tpl("home.html").safe_substitute(
        horses_stat=f"{plural_ru(stats['horses'], 'лошадь', 'лошади', 'лошадей')} ({stats['available_horses']} в работе)",
        trainers_stat=plural_ru(stats["trainers"], "инструктор", "инструктора", "инструкторов"),
        min_price=min_price,
        service_rows="".join(_ledger_row_html(s) for s in services[:4]),
        horse_cards="".join(_horse_dossier_html(h) for h in horses[:4]),
    )
    return _render_shell("Главная", content, current_path="/")

def build_stable(horses: list, level: str, q: str = "", only_available: bool = False) -> str:
    tabs = []
    for lvl_val, lbl in [("", "Все уровни"), ("Новичок", "Новичок"), ("Средний", "Средний"), ("Опытный", "Опытный")]:
        cls = "tab-link is-active" if level == lvl_val else "tab-link"
        parts = []
        if lvl_val:
            parts.append(f"level={quote(lvl_val)}")
        if q:
            parts.append(f"q={quote(q)}")
        if only_available:
            parts.append("available=1")
        href = "/horses" + ("?" + "&".join(parts) if parts else "")
        tabs.append(f'<a class="{cls}" href="{href}">{lbl}</a>')

    cards_block = (
        f'<div class="dossier-grid">{"".join(_horse_dossier_html(h) for h in horses)}</div>'
        if horses
        else '<div class="empty-box"><h3 style="margin:0 0 8px;">По заданным условиям лошадей не нашлось</h3><p class="muted" style="margin:0 0 14px;">Попробуйте сбросить фильтры или поискать по другой кличке.</p><a class="btn btn-line btn-sm" href="/horses">Показать всю конюшню</a></div>'
    )

    content = _tpl("stable.html").safe_substitute(
        count_label=plural_ru(len(horses), "лошадь", "лошади", "лошадей"),
        level_tabs="".join(tabs),
        hidden_level=f'<input type="hidden" name="level" value="{e(level)}">' if level else "",
        q_val=e(q),
        avail_checked="checked" if only_available else "",
        reset_btn='<a class="btn btn-line btn-sm" href="/horses">Сброс</a>' if (level or q or only_available) else "",
        cards_block=cards_block,
    )
    return _render_shell("Конюшня", content, current_path="/horses")

def build_price(
    services: list,
    trainers: list,
    conversion: dict | None = None,
    selected_service_id: str = "",
    selected_currency: str = "USD",
    api_mode: str = "",
) -> str:
    default_sid = selected_service_id or (str(services[0]["id"]) if services else "")
    srv_opts = "".join(
        f'<option value="{s["id"]}" {"selected" if str(s["id"]) == str(default_sid) else ""}>'
        f'{e(s["title"])} — {fmt_rub(s["price"])}</option>'
        for s in services
    )
    curr_opts = "".join(
        f'<option value="{code}" {"selected" if selected_currency == code else ""}>{code}</option>'
        for code in ("USD", "EUR")
    )
    mode_input = (
        f'<input type="hidden" name="api_mode" value="{e(api_mode)}">'
        if api_mode and api_mode != "live"
        else ""
    )

    result_html = ""
    if conversion:
        if conversion.get("ok"):
            badge = '<span class="api-badge">Учебный пример</span>' if conversion.get("is_demo") else ""
            result_html = (
                f'<div class="api-result">'
                f'  <div class="api-result-main">'
                f'    <strong>{e(conversion["service_title"])}:</strong>'
                f'    <span class="api-result-value">{e(conversion["formatted"])}</span>'
                f'    <span class="muted">({fmt_rub(conversion["price_rub"])})</span>'
                f'  </div>'
                f'  <div class="api-result-meta">Курс ЦБ РФ: 1 {e(conversion["currency"])} = {e(conversion["rate_formatted"])} ₽ &middot; от {e(conversion["date"])}</div>'
                f'  {badge}'
                f'</div>'
            )
        else:
            result_html = (
                f'<div class="api-error" role="alert">'
                f'  <strong>Ошибка внешнего сервиса</strong>'
                f'  <div>{e(conversion.get("error", "Не удалось получить курс валют."))}</div>'
                f'</div>'
            )

    currency_panel = (
        f'<div class="sheet api-panel">'
        f'  <div class="api-panel-head">'
        f'    <h2>Пересчёт стоимости по курсу ЦБ РФ</h2>'
        f'    <p class="muted" style="margin:0;">Выберите программу и валюту для расчёта эквивалента через внешний сервис cbr-xml-daily.ru</p>'
        f'  </div>'
        f'  <form method="get" action="/services" class="api-form">'
        f'    <div class="field">'
        f'      <label for="api-srv">Программа</label>'
        f'      <select id="api-srv" name="service_id">{srv_opts}</select>'
        f'    </div>'
        f'    <div class="field">'
        f'      <label for="api-curr">Валюта</label>'
        f'      <select id="api-curr" name="currency">{curr_opts}</select>'
        f'    </div>'
        f'    {mode_input}'
        f'    <button type="submit" class="btn btn-dark btn-sm">Пересчитать стоимость</button>'
        f'  </form>'
        f'  {result_html}'
        f'</div>'
    )

    trainer_rows = "".join(
        f'<article class="trainer-strip">'
        f'  <div class="monogram">{e(monogram(t["full_name"]))}</div>'
        f'  <div>'
        f'    <h3 style="margin:0 0 4px; font-size:1.22rem;">{e(t["full_name"])}</h3>'
        f'    <p class="muted" style="margin:0 0 6px;">{e(t["specialization"])}</p>'
        f'    <div class="muted num" style="font-size:0.84rem;">Стаж: <strong style="color:var(--ink);">{plural_ru(t["experience_yrs"], "год", "года", "лет")}</strong> &middot; {e(t["phone"])}</div>'
        f'  </div>'
        f'  <div><a class="btn btn-line btn-sm" href="/booking?trainer_id={t["id"]}">Записаться к тренеру</a></div>'
        f'</article>'
        for t in trainers
    )
    content = _tpl("price.html").safe_substitute(
        currency_panel=currency_panel,
        service_rows="".join(_ledger_row_html(s) for s in services),
        trainer_rows=trainer_rows,
    )
    return _render_shell("Услуги и тренеры", content, current_path="/services")

def build_reserve(
    services: list,
    horses: list,
    trainers: list,
    selected_srv: str = "",
    selected_horse: str = "",
    selected_trainer: str = "",
    phone_query: str = "",
    found: list | None = None,
    notice: str = "",
    error: str = "",
) -> str:
    default_date = (date.today() + timedelta(days=1)).isoformat()

    service_opts = "".join(
        f'<option value="{s["id"]}" data-price="{s["price"]}" data-duration="{s["duration_min"]}" data-desc="{e(s["description"])}" {"selected" if str(s["id"]) == selected_srv else ""}>{e(s["title"])} — {fmt_rub(s["price"])} ({s["duration_min"]} мин)</option>'
        for s in services
    )

    horse_opt_items = ['<option value="">На усмотрение тренера</option>']
    for h in horses:
        if h["status"] != "Доступна":
            continue
        p_src, p_fb = _horse_photo(h)
        sel = "selected" if str(h["id"]) == selected_horse else ""
        horse_opt_items.append(
            f'<option value="{h["id"]}" data-photo="{e(p_src)}" data-fallback="{e(p_fb)}" '
            f'data-name="{e(h["name"])}" data-breed="{e(h["breed"])}" data-coat="{e(h["coat_color"])}" '
            f'data-level="{e(h["rider_level"])}" {sel}>{e(h["name"])} ({e(h["rider_level"])})</option>'
        )
    horse_opts = "".join(horse_opt_items)

    trainer_opts = '<option value="">Любой свободный тренер</option>' + "".join(
        f'<option value="{t["id"]}" {"selected" if str(t["id"]) == selected_trainer else ""}>{e(t["full_name"])}</option>'
        for t in trainers
    )

    lookup_block = ""
    if found is not None:
        if found:
            rows = "".join(
                f'<tr>'
                f'  <td class="num">#{b["id"]}</td>'
                f'  <td class="num"><strong>{e(b["visit_date"])}</strong><br><span class="muted">{e(b["visit_time"])}</span></td>'
                f'  <td><strong>{e(b["service_title"])}</strong><div class="muted" style="font-size:0.8rem;">Лошадь: {e(b["horse_name"] or "подберёт тренер")}</div></td>'
                f'  <td><span class="stamp {status_stamp(b["status"])}">{e(b["status"])}</span></td>'
                f'</tr>'
                for b in found
            )
            lookup_block = (
                f'<div class="table-scroll" style="margin-top:14px;">'
                f'<table><thead><tr><th>№</th><th>Дата</th><th>Программа</th><th>Статус</th></tr></thead>'
                f'<tbody>{rows}</tbody></table></div>'
            )
        else:
            lookup_block = '<p class="muted" style="margin:12px 0 0;">Заявок с таким номером пока нет. Проверьте цифры или оформите новую запись справа.</p>'

    first_srv = next((s for s in services if str(s["id"]) == selected_srv), services[0] if services else None)
    content = _tpl("reserve.html").safe_substitute(
        phone_query=e(phone_query),
        lookup_block=lookup_block,
        service_opts=service_opts,
        horse_opts=horse_opts,
        trainer_opts=trainer_opts,
        default_date=default_date,
        init_dur=f"{first_srv['duration_min']} мин" if first_srv else "—",
        init_price=fmt_rub(first_srv["price"]) if first_srv else "—",
        init_desc=e(first_srv["description"]) if first_srv else "",
    )
    return _render_shell("Онлайн-запись", content, current_path="/booking", notice=notice, error=error)

def build_guestbook(reviews: list, notice: str = "", error: str = "") -> str:
    if reviews:
        avg = round(sum(int(r["rating"]) for r in reviews) / len(reviews), 1)
        rating_summary = (
            f'<div style="text-align:right;">'
            f'<div class="serif num" style="font-size:1.35rem; color:var(--cognac);">&#9733; {avg} / 5</div>'
            f'<div class="muted" style="font-size:0.82rem;">{plural_ru(len(reviews), "отзыв", "отзыва", "отзывов")}</div>'
            f'</div>'
        )
        entries_block = "".join(
            f'<article class="review-entry">'
            f'  <div style="display:flex; justify-content:space-between; align-items:center; gap:10px; flex-wrap:wrap; margin-bottom:8px;">'
            f'    <strong class="serif" style="font-size:1.1rem;">{e(r["author_name"])}</strong>'
            f'    <span class="review-stars" title="Оценка {r["rating"]} из 5">{"&#9733;" * int(r["rating"])}{"&#9734;" * (5 - int(r["rating"]))}</span>'
            f'  </div>'
            f'  <p style="margin:0 0 8px; color:var(--ink-mid); white-space:pre-line;">{e(r["body"])}</p>'
            f'  <div class="muted" style="font-size:0.8rem;">{e(fmt_date(r["created_at"]))}</div>'
            f'</article>'
            for r in reviews
        )
    else:
        rating_summary = ""
        entries_block = (
            '<div class="empty-box">'
            '<h3 style="margin:0 0 6px;">Книга отзывов пока пуста</h3>'
            '<p class="muted" style="margin:0;">Станьте первым гостем, который оставит впечатление о прогулке или тренировке.</p>'
            '</div>'
        )

    content = _tpl("guestbook.html").safe_substitute(
        rating_summary=rating_summary,
        entries_block=entries_block,
    )
    return _render_shell("Книга отзывов", content, current_path="/reviews", notice=notice, error=error)

def build_staff_login(error: str = "") -> str:
    content = _tpl("staff_login.html").safe_substitute()
    return _render_shell("Вход для администратора", content, current_path="/admin", error=error)

def build_staff_panel(
    bookings: list,
    horses: list,
    reviews: list,
    counts: dict,
    status_filter: str = "",
    notice: str = "",
    error: str = "",
    active_tab: str = "bookings",
    trainers: list | None = None,
    services: list | None = None,
    clients: list | None = None,
    vet_logs: list | None = None,
    query_catalog: list | None = None,
    query_result: dict | None = None,
    selected_query: str = "",
    table_counts: list | None = None,
) -> str:
    trainers = trainers or []
    services = services or []
    clients = clients or []
    vet_logs = vet_logs or []
    query_catalog = query_catalog or []
    table_counts = table_counts or []

    nav_items = [
        ("bookings", "Заявки"),
        ("horses", "Конюшня"),
        ("trainers", "Тренеры"),
        ("services", "Услуги"),
        ("clients", "Клиенты"),
        ("vet", "Ветконтроль"),
        ("reviews", "Отзывы"),
        ("queries", "Запросы БД"),
    ]
    admin_tabs = "".join(
        f'<a class="tab-link {"is-active" if active_tab == code else ""}" href="/admin?tab={code}">{label}</a>'
        for code, label in nav_items
    )

    if active_tab == "bookings":
        tabs = []
        for st_val, lbl in [("", "Все"), ("Новая", "Новые"), ("Подтверждена", "Подтверждены"), ("Завершена", "Завершены"), ("Отменена", "Отменены")]:
            cls = "tab-link is-active" if status_filter == st_val else "tab-link"
            href = f"/admin?tab=bookings&status={quote(st_val)}" if st_val else "/admin?tab=bookings"
            tabs.append(f'<a class="{cls}" href="{href}">{lbl}</a>')
        if bookings:
            rows = []
            for b in bookings:
                comm_html = f'<div class="muted" style="font-size:0.8rem;">«{e(b["comment"])}»</div>' if b["comment"] else ""
                opts = "".join(
                    f'<option value="{st}" {"selected" if b["status"] == st else ""}>{st}</option>'
                    for st in ("Новая", "Подтверждена", "Завершена", "Отменена")
                )
                rows.append(
                    f'<tr>'
                    f'<td class="num">#{b["id"]}</td>'
                    f'<td><strong>{e(b["client_name"])}</strong><div class="muted num" style="font-size:0.82rem;">{e(b["client_phone"])}</div>{comm_html}</td>'
                    f'<td><div>{e(b["service_title"])}</div><div class="muted" style="font-size:0.82rem;">Тренер: {e(b["trainer_name"] or "не выбран")}</div></td>'
                    f'<td>{e(b["horse_name"] or "—")}</td>'
                    f'<td class="num" style="white-space:nowrap;"><strong>{e(b["visit_date"])}</strong><br><span class="muted">{e(b["visit_time"])}</span></td>'
                    f'<td><span class="stamp {status_stamp(b["status"])}">{e(b["status"])}</span></td>'
                    f'<td><form method="post" action="/admin/booking-status" style="display:flex; gap:5px; margin:0; align-items:center;">'
                    f'<input type="hidden" name="booking_id" value="{b["id"]}">'
                    f'<select name="status" style="padding:5px 7px; border:1px solid var(--line-dark); border-radius:2px; background:#fff; font-size:0.82rem;">{opts}</select>'
                    f'<button type="submit" class="btn btn-dark btn-sm">ОК</button></form></td>'
                    f'</tr>'
                )
            b_table = (
                f'<div class="table-scroll"><table><thead><tr><th>№</th><th>Клиент</th><th>Программа</th><th>Лошадь</th><th>Дата</th><th>Статус</th><th>Обновить</th></tr></thead>'
                f'<tbody>{"".join(rows)}</tbody></table></div>'
            )
        else:
            b_table = '<p class="muted" style="margin:0;">Заявок с таким статусом нет.</p>'
        active_section = (
            f'<div class="sheet">'
            f'<div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:12px; margin-bottom:16px;">'
            f'<h2 style="margin:0; font-size:1.3rem;">Журнал заявок ({len(bookings)})</h2>'
            f'<div class="tab-row">{"".join(tabs)}</div></div>{b_table}</div>'
        )

    elif active_tab == "horses":
        h_rows = []
        for h in horses:
            p_src, p_fb = _horse_photo(h)
            btn_lbl = "На отдых" if h["status"] == "Доступна" else "Вернуть в работу"
            h_rows.append(
                f'<tr>'
                f'<td><div class="horse-cell"><img class="horse-thumb" src="{e(p_src)}" data-fallback="{e(p_fb)}" alt="{e(h["name"])}" loading="lazy" referrerpolicy="no-referrer"><strong>{e(h["name"])}</strong></div></td>'
                f'<td>{e(h["breed"])} &middot; {e(h["coat_color"])}</td>'
                f'<td class="num">{h["birth_year"]}</td>'
                f'<td><span class="stamp {level_stamp(h["rider_level"])}">{e(h["rider_level"])}</span></td>'
                f'<td><span class="stamp {"stamp-ok" if h["status"] == "Доступна" else ""}">{e(h["status"])}</span></td>'
                f'<td style="text-align:right; white-space:nowrap;">'
                f'<form method="post" action="/admin/horse-status" style="display:inline; margin-right:6px;">'
                f'<input type="hidden" name="horse_id" value="{h["id"]}">'
                f'<button type="submit" class="btn btn-line btn-sm">{btn_lbl}</button></form>'
                f'<form method="post" action="/admin/delete-horse" data-ask="Удалить лошадь из базы?" style="display:inline;">'
                f'<input type="hidden" name="horse_id" value="{h["id"]}">'
                f'<button type="submit" class="btn btn-danger btn-sm">Удалить</button></form></td>'
                f'</tr>'
            )
        active_section = (
            f'<div class="sheet">'
            f'<h2 style="margin:0 0 14px; font-size:1.3rem;">Поголовье конюшни ({len(horses)})</h2>'
            f'<div class="table-scroll" style="margin-bottom:22px;"><table>'
            f'<thead><tr><th>Кличка</th><th>Порода и масть</th><th>Год р.</th><th>Уровень</th><th>Статус</th><th></th></tr></thead>'
            f'<tbody>{"".join(h_rows)}</tbody></table></div>'
            f'<h3 style="margin:0 0 14px; font-size:1.12rem;">Добавить лошадь в базу</h3>'
            f'<form method="post" action="/admin/add-horse" class="three-col">'
            f'<div class="field"><label>Кличка</label><input type="text" name="name" required></div>'
            f'<div class="field"><label>Порода</label><input type="text" name="breed" required></div>'
            f'<div class="field"><label>Масть</label><input type="text" name="coat_color" required></div>'
            f'<div class="field"><label>Год рождения</label><input type="number" name="birth_year" value="2020" min="1995" max="2026" required></div>'
            f'<div class="field"><label>Уровень всадника</label><select name="rider_level"><option>Новичок</option><option>Средний</option><option>Опытный</option></select></div>'
            f'<div class="field"><label>Характер</label><input type="text" name="temperament" required></div>'
            f'<div class="field" style="grid-column:1/-1;"><label>Ссылка на фото (необязательно)</label><input type="url" name="photo_url"></div>'
            f'<div><button type="submit" class="btn btn-dark">Добавить лошадь</button></div></form></div>'
        )

    elif active_tab == "trainers":
        t_rows = "".join(
            f'<tr><td><strong>{e(t["full_name"])}</strong></td><td>{e(t["specialization"])}</td>'
            f'<td class="num">{t["experience_yrs"]} лет</td><td class="num">{e(t["phone"])}</td>'
            f'<td style="text-align:right;"><form method="post" action="/admin/delete-trainer" data-ask="Удалить тренера?" style="margin:0;">'
            f'<input type="hidden" name="trainer_id" value="{t["id"]}"><button type="submit" class="btn btn-danger btn-sm">Удалить</button></form></td></tr>'
            for t in trainers
        )
        active_section = (
            f'<div class="sheet"><h2 style="margin:0 0 14px; font-size:1.3rem;">Тренерский состав ({len(trainers)})</h2>'
            f'<div class="table-scroll" style="margin-bottom:22px;"><table><thead><tr><th>ФИО</th><th>Специализация</th><th>Стаж</th><th>Телефон</th><th></th></tr></thead><tbody>{t_rows}</tbody></table></div>'
            f'<h3 style="margin:0 0 14px; font-size:1.12rem;">Добавить тренера</h3>'
            f'<form method="post" action="/admin/add-trainer" class="three-col">'
            f'<div class="field"><label>ФИО</label><input type="text" name="full_name" required></div>'
            f'<div class="field"><label>Специализация</label><input type="text" name="specialization" required></div>'
            f'<div class="field"><label>Стаж (лет)</label><input type="number" name="experience_yrs" value="5" min="1" max="50" required></div>'
            f'<div class="field"><label>Телефон</label><input type="text" name="phone" required placeholder="+7 (900) 000-00-00"></div>'
            f'<div style="align-self:end;"><button type="submit" class="btn btn-dark">Добавить тренера</button></div></form></div>'
        )

    elif active_tab == "services":
        s_rows = "".join(
            f'<tr><td><strong>{e(s["title"])}</strong><div class="muted" style="font-size:0.82rem;">{e(s["description"])}</div></td>'
            f'<td class="num">{s["duration_min"]} мин</td>'
            f'<td><form method="post" action="/admin/update-service" style="display:flex; gap:6px; margin:0; align-items:center;">'
            f'<input type="hidden" name="service_id" value="{s["id"]}">'
            f'<input type="number" name="price" value="{s["price"]}" min="100" style="width:100px; padding:5px;">'
            f'<button type="submit" class="btn btn-dark btn-sm">Сохранить</button></form></td>'
            f'<td style="text-align:right;"><form method="post" action="/admin/delete-service" data-ask="Удалить услугу?" style="margin:0;">'
            f'<input type="hidden" name="service_id" value="{s["id"]}"><button type="submit" class="btn btn-danger btn-sm">Удалить</button></form></td></tr>'
            for s in services
        )
        active_section = (
            f'<div class="sheet"><h2 style="margin:0 0 14px; font-size:1.3rem;">Программы и прайс-лист ({len(services)})</h2>'
            f'<div class="table-scroll" style="margin-bottom:22px;"><table><thead><tr><th>Программа</th><th>Длительность</th><th>Цена, ₽</th><th></th></tr></thead><tbody>{s_rows}</tbody></table></div>'
            f'<h3 style="margin:0 0 14px; font-size:1.12rem;">Добавить программу</h3>'
            f'<form method="post" action="/admin/add-service" class="three-col">'
            f'<div class="field"><label>Название</label><input type="text" name="title" required></div>'
            f'<div class="field"><label>Длительность (мин)</label><input type="number" name="duration_min" value="60" min="15" max="480" required></div>'
            f'<div class="field"><label>Цена (₽)</label><input type="number" name="price" value="2000" min="100" required></div>'
            f'<div class="field" style="grid-column:1/-1;"><label>Описание</label><input type="text" name="description" required></div>'
            f'<div><button type="submit" class="btn btn-dark">Добавить программу</button></div></form></div>'
        )

    elif active_tab == "clients":
        c_rows = "".join(
            f'<tr><td><strong>{e(c["full_name"])}</strong><div class="muted" style="font-size:0.82rem;">{e(c["email"])}</div></td>'
            f'<td class="num">{e(c["phone"])}</td><td><span class="stamp {level_stamp(c["rider_level"])}">{e(c["rider_level"])}</span></td>'
            f'<td class="num">{c["visits_count"]}</td><td>{e(c["notes"])}</td>'
            f'<td style="text-align:right;"><form method="post" action="/admin/delete-client" data-ask="Удалить клиента?" style="margin:0;">'
            f'<input type="hidden" name="client_id" value="{c["id"]}"><button type="submit" class="btn btn-danger btn-sm">Удалить</button></form></td></tr>'
            for c in clients
        )
        active_section = (
            f'<div class="sheet"><h2 style="margin:0 0 14px; font-size:1.3rem;">Постоянные клиенты ({len(clients)})</h2>'
            f'<div class="table-scroll" style="margin-bottom:22px;"><table><thead><tr><th>Клиент</th><th>Телефон</th><th>Уровень</th><th>Визиты</th><th>Примечание</th><th></th></tr></thead><tbody>{c_rows}</tbody></table></div>'
            f'<h3 style="margin:0 0 14px; font-size:1.12rem;">Добавить клиента</h3>'
            f'<form method="post" action="/admin/add-client" class="three-col">'
            f'<div class="field"><label>ФИО</label><input type="text" name="full_name" required></div>'
            f'<div class="field"><label>Телефон</label><input type="text" name="phone" required></div>'
            f'<div class="field"><label>Email</label><input type="email" name="email"></div>'
            f'<div class="field"><label>Уровень</label><select name="rider_level"><option>Новичок</option><option>Средний</option><option>Опытный</option></select></div>'
            f'<div class="field"><label>Визитов</label><input type="number" name="visits_count" value="1" min="0"></div>'
            f'<div class="field"><label>Примечание</label><input type="text" name="notes"></div>'
            f'<div><button type="submit" class="btn btn-dark">Добавить клиента</button></div></form></div>'
        )

    elif active_tab == "vet":
        v_rows = "".join(
            f'<tr><td class="num">{e(v["event_date"])}</td><td><strong>{e(v["horse_name"])}</strong></td><td>{e(v["event_type"])}</td>'
            f'<td>{e(v["specialist"])}</td><td>{e(v["notes"])}</td><td><span class="stamp {"stamp-ok" if v["status"] == "Выполнено" else "stamp-brass"}">{e(v["status"])}</span></td>'
            f'<td style="text-align:right;"><form method="post" action="/admin/delete-vet" data-ask="Удалить запись?" style="margin:0;">'
            f'<input type="hidden" name="vet_id" value="{v["id"]}"><button type="submit" class="btn btn-danger btn-sm">Удалить</button></form></td></tr>'
            for v in vet_logs
        )
        h_opts = "".join(f'<option value="{h["id"]}">{e(h["name"])}</option>' for h in horses)
        active_section = (
            f'<div class="sheet"><h2 style="margin:0 0 14px; font-size:1.3rem;">Ветеринарный журнал ({len(vet_logs)})</h2>'
            f'<div class="table-scroll" style="margin-bottom:22px;"><table><thead><tr><th>Дата</th><th>Лошадь</th><th>Процедура</th><th>Специалист</th><th>Заметки</th><th>Статус</th><th></th></tr></thead><tbody>{v_rows}</tbody></table></div>'
            f'<h3 style="margin:0 0 14px; font-size:1.12rem;">Добавить запись ветухода</h3>'
            f'<form method="post" action="/admin/add-vet" class="three-col">'
            f'<div class="field"><label>Лошадь</label><select name="horse_id" required>{h_opts}</select></div>'
            f'<div class="field"><label>Процедура</label><input type="text" name="event_type" required placeholder="Осмотр / расчистка / прививка"></div>'
            f'<div class="field"><label>Дата</label><input type="date" name="event_date" required></div>'
            f'<div class="field"><label>Специалист</label><input type="text" name="specialist" required></div>'
            f'<div class="field"><label>Статус</label><select name="status"><option>Выполнено</option><option>Запланировано</option></select></div>'
            f'<div class="field"><label>Комментарий</label><input type="text" name="notes"></div>'
            f'<div><button type="submit" class="btn btn-dark">Сохранить запись</button></div></form></div>'
        )

    elif active_tab == "reviews":
        if reviews:
            rev_rows = "".join(
                f'<tr><td><strong>{e(r["author_name"])}</strong></td><td class="num">{r["rating"]} / 5</td><td>{e(r["body"])}</td>'
                f'<td class="num" style="white-space:nowrap;">{e(fmt_date(r["created_at"]))}</td>'
                f'<td style="text-align:right;"><form method="post" action="/admin/delete-review" data-ask="Удалить отзыв?" style="margin:0;">'
                f'<input type="hidden" name="review_id" value="{r["id"]}"><button type="submit" class="btn btn-danger btn-sm">Удалить</button></form></td></tr>'
                for r in reviews
            )
            active_section = (
                f'<div class="sheet"><h2 style="margin:0 0 14px; font-size:1.3rem;">Модерация отзывов ({len(reviews)})</h2>'
                f'<div class="table-scroll"><table><thead><tr><th>Автор</th><th>Оценка</th><th>Текст</th><th>Дата</th><th></th></tr></thead><tbody>{rev_rows}</tbody></table></div></div>'
            )
        else:
            active_section = '<div class="sheet"><p class="muted" style="margin:0;">Отзывов пока нет.</p></div>'

    else:
        q_links = "".join(
            f'<a class="tab-link {"is-active" if q["name"] == selected_query else ""}" href="/admin?tab=queries&query={quote(q["name"])}">{e(q["name"])}</a>'
            for q in query_catalog
        )
        res_block = ""
        if query_result:
            cols_th = "".join(f"<th>{e(c)}</th>" for c in query_result["columns"])
            rows_tr = "".join(
                "<tr>" + "".join(f"<td>{e(val)}</td>" for val in row) + "</tr>"
                for row in query_result["rows"]
            )
            meta = query_result["meta"]
            res_block = (
                f'<div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px; margin:16px 0 10px;">'
                f'<div><h3 style="margin:0;">{e(meta["name"])}</h3><p class="muted" style="margin:4px 0 0;">{e(meta["description"])} (строк: {len(query_result["rows"])})</p></div>'
                f'<a class="btn btn-line btn-sm" href="/admin/queries/export?query={quote(selected_query)}">Скачать CSV</a></div>'
                f'<div class="table-scroll"><table><thead><tr>{cols_th}</tr></thead><tbody>{rows_tr}</tbody></table></div>'
                f'<details style="margin-top:12px;"><summary style="cursor:pointer;">SQL-код представления VIEW</summary>'
                f'<pre style="background:#f5f2ea; padding:12px; overflow:auto; font-size:0.82rem;">{e(meta["sql"])}</pre></details>'
            )
        tbl_rows = "".join(
            f'<tr><td><code>{e(t["name"])}</code></td><td>{e(t["label"])}</td><td class="num"><strong>{t["count"]}</strong></td></tr>'
            for t in table_counts
        )
        active_section = (
            f'<div class="sheet" style="margin-bottom:24px;">'
            f'<h2 style="margin:0 0 12px; font-size:1.3rem;">Сохранённые запросы БД (VIEW — {len(query_catalog)})</h2>'
            f'<div class="tab-row" style="flex-wrap:wrap; gap:6px;">{q_links}</div>{res_block}</div>'
            f'<div class="sheet"><h2 style="margin:0 0 12px; font-size:1.25rem;">Сводка таблиц SQLite</h2>'
            f'<div class="table-scroll"><table><thead><tr><th>Таблица</th><th>Назначение</th><th>Записей</th></tr></thead><tbody>{tbl_rows}</tbody></table></div></div>'
        )

    content = _tpl("staff_panel.html").safe_substitute(
        admin_tabs=admin_tabs,
        kpi_total=str(counts["total_bookings"]),
        kpi_new=str(counts["new_bookings"]),
        kpi_confirmed=str(counts["confirmed_bookings"]),
        kpi_horses=f"{counts['available_horses']} / {len(horses)}",
        active_section=active_section,
    )
    return _render_shell("Управление клубом", content, current_path="/admin", notice=notice, error=error)

def build_not_found(path: str) -> str:
    content = (
        '<section class="band"><div class="shell" style="max-width:520px;">'
        '<div class="empty-box">'
        '<div class="stamp stamp-danger" style="margin-bottom:10px;">Ошибка 404</div>'
        '<h1 style="margin:0 0 8px; font-size:1.6rem;">Страница не найдена</h1>'
        '<p class="muted" style="margin:0 0 18px;">Запрошенный адрес не существует.</p>'
        '<a class="btn" href="/">Вернуться на главную</a>'
        '</div></div></section>'
    )
    return _render_shell("Страница не найдена", content, current_path=path)

def build_api_docs() -> str:
    content = _tpl("api_docs.html").safe_substitute()
    return _render_shell("REST API", content, current_path="/api/docs")
