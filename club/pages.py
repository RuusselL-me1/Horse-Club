"""Рендеринг HTML-страниц из отдельных шаблонов club/templates/ без сторонних библиотек."""
from __future__ import annotations

from datetime import date, timedelta
from html import escape as e
from pathlib import Path
from string import Template
from urllib.parse import quote

TPL_DIR = Path(__file__).resolve().parent / "templates"
ASSET_VER = "4"

MONTHS_RU = {
    1: "янв", 2: "фев", 3: "мар", 4: "апр", 5: "мая", 6: "июн",
    7: "июл", 8: "авг", 9: "сен", 10: "окт", 11: "ноя", 12: "дек",
}

# Резервные ссылки на фото, если основной CDN временно недоступен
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
        nav_booking="is-active" if current_path.startswith("/booking") else "",
        banners=banners,
        content=content,
    )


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
) -> str:
    tabs = []
    for st_val, lbl in [("", "Все"), ("Новая", "Новые"), ("Подтверждена", "Подтверждены"), ("Завершена", "Завершены"), ("Отменена", "Отменены")]:
        cls = "tab-link is-active" if status_filter == st_val else "tab-link"
        href = f"/admin?status={quote(st_val)}" if st_val else "/admin"
        tabs.append(f'<a class="{cls}" href="{href}">{lbl}</a>')

    if bookings:
        b_row_list = []
        for b in bookings:
            comment_val = b["comment"]
            comm_html = f'<div class="muted" style="font-size:0.8rem;">«{e(comment_val)}»</div>' if comment_val else ""
            tr_label = e(b["trainer_name"] or "не выбран")
            h_label = e(b["horse_name"] or "—")
            b_id = b["id"]
            c_name = e(b["client_name"])
            c_phone = e(b["client_phone"])
            s_title = e(b["service_title"])
            v_date = e(b["visit_date"])
            v_time = e(b["visit_time"])
            st_val = b["status"]
            st_cls = status_stamp(st_val)
            opt_new = "selected" if st_val == "Новая" else ""
            opt_conf = "selected" if st_val == "Подтверждена" else ""
            opt_done = "selected" if st_val == "Завершена" else ""
            opt_canc = "selected" if st_val == "Отменена" else ""
            b_row_list.append(
                f'<tr>'
                f'  <td class="num">#{b_id}</td>'
                f'  <td><strong>{c_name}</strong><div class="muted num" style="font-size:0.82rem;">{c_phone}</div>{comm_html}</td>'
                f'  <td><div>{s_title}</div><div class="muted" style="font-size:0.82rem;">Тренер: {tr_label}</div></td>'
                f'  <td>{h_label}</td>'
                f'  <td class="num" style="white-space:nowrap;"><strong>{v_date}</strong><br><span class="muted">{v_time}</span></td>'
                f'  <td><span class="stamp {st_cls}">{e(st_val)}</span></td>'
                f'  <td>'
                f'    <form method="post" action="/admin/booking-status" style="display:flex; gap:5px; margin:0; align-items:center;">'
                f'      <input type="hidden" name="booking_id" value="{b_id}">'
                f'      <select name="status" style="padding:5px 7px; border:1px solid var(--line-dark); border-radius:2px; background:#fff; font-size:0.82rem;">'
                f'        <option value="Новая" {opt_new}>Новая</option>'
                f'        <option value="Подтверждена" {opt_conf}>Подтверждена</option>'
                f'        <option value="Завершена" {opt_done}>Завершена</option>'
                f'        <option value="Отменена" {opt_canc}>Отменена</option>'
                f'      </select>'
                f'      <button type="submit" class="btn btn-dark btn-sm">ОК</button>'
                f'    </form>'
                f'  </td>'
                f'</tr>'
            )
        b_rows = "".join(b_row_list)
        bookings_table = (
            f'<div class="table-scroll"><table>'
            f'<thead><tr><th>№</th><th>Клиент</th><th>Программа</th><th>Лошадь</th><th>Дата</th><th>Статус</th><th>Обновить</th></tr></thead>'
            f'<tbody>{b_rows}</tbody></table></div>'
        )
    else:
        bookings_table = '<p class="muted" style="margin:0;">Заявок с таким статусом нет.</p>'

    horse_row_list = []
    for h in horses:
        p_src, p_fb = _horse_photo(h)
        h_id = h["id"]
        h_name = e(h["name"])
        h_breed = e(h["breed"])
        h_coat = e(h["coat_color"])
        h_year = h["birth_year"]
        h_lvl = e(h["rider_level"])
        lvl_cls = level_stamp(h["rider_level"])
        h_st = e(h["status"])
        st_cls = "stamp-ok" if h["status"] == "Доступна" else ""
        btn_lbl = "На отдых" if h["status"] == "Доступна" else "Вернуть в работу"
        horse_row_list.append(
            f'<tr>'
            f'  <td><div class="horse-cell"><img class="horse-thumb" src="{e(p_src)}" data-fallback="{e(p_fb)}" alt="{h_name}" loading="lazy" referrerpolicy="no-referrer"><strong>{h_name}</strong></div></td>'
            f'  <td>{h_breed} &middot; {h_coat}</td>'
            f'  <td class="num">{h_year}</td>'
            f'  <td><span class="stamp {lvl_cls}">{h_lvl}</span></td>'
            f'  <td><span class="stamp {st_cls}">{h_st}</span></td>'
            f'  <td style="text-align:right;">'
            f'    <form method="post" action="/admin/horse-status" style="margin:0;">'
            f'      <input type="hidden" name="horse_id" value="{h_id}">'
            f'      <button type="submit" class="btn btn-line btn-sm">{btn_lbl}</button>'
            f'    </form>'
            f'  </td>'
            f'</tr>'
        )
    horse_rows = "".join(horse_row_list)

    if reviews:
        rev_rows = "".join(
            f'<tr>'
            f'  <td><strong>{e(r["author_name"])}</strong></td>'
            f'  <td class="num">{r["rating"]} / 5</td>'
            f'  <td>{e(r["body"])}</td>'
            f'  <td class="num" style="white-space:nowrap;">{e(fmt_date(r["created_at"]))}</td>'
            f'  <td style="text-align:right;">'
            f'    <form method="post" action="/admin/delete-review" data-ask="Удалить этот отзыв?" style="margin:0;">'
            f'      <input type="hidden" name="review_id" value="{r["id"]}">'
            f'      <button type="submit" class="btn btn-danger btn-sm">Удалить</button>'
            f'    </form>'
            f'  </td>'
            f'</tr>'
            for r in reviews
        )
        reviews_section = (
            f'<div class="sheet">'
            f'<h2 style="margin:0 0 14px; font-size:1.3rem;">Модерация отзывов ({len(reviews)})</h2>'
            f'<div class="table-scroll"><table>'
            f'<thead><tr><th>Автор</th><th>Оценка</th><th>Текст</th><th>Дата</th><th></th></tr></thead>'
            f'<tbody>{rev_rows}</tbody></table></div></div>'
        )
    else:
        reviews_section = ""

    content = _tpl("staff_panel.html").safe_substitute(
        kpi_total=str(counts["total_bookings"]),
        kpi_new=str(counts["new_bookings"]),
        kpi_confirmed=str(counts["confirmed_bookings"]),
        kpi_horses=f"{counts['available_horses']} / {len(horses)}",
        bookings_count=str(len(bookings)),
        status_tabs="".join(tabs),
        bookings_table=bookings_table,
        horses_count=str(len(horses)),
        horse_rows=horse_rows,
        reviews_section=reviews_section,
    )
    return _render_shell("Панель администратора", content, current_path="/admin", notice=notice, error=error)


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
