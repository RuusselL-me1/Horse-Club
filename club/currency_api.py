"""Модуль интеграции с внешним API курсов валют ЦБ РФ (cbr-xml-daily.ru).

Пересчитывает стоимость программы занятий конного клуба из рублей (RUB) в USD или EUR.
Режимы работы:
- live    — живой HTTP GET-запрос к https://www.cbr-xml-daily.ru/daily_json.js;
- demo    — учебный пример с фиксированным ответом JSON без выхода в сеть;
- offline — имитация недоступности сервиса для проверки отказоустойчивости.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any

API_URL = "https://www.cbr-xml-daily.ru/daily_json.js"
SUPPORTED_CURRENCIES = ("USD", "EUR")
DEFAULT_TIMEOUT = 5.0

DEMO_RESPONSE: dict[str, Any] = {
    "Date": "2026-12-17T11:30:00+03:00",
    "Valute": {
        "USD": {
            "CharCode": "USD",
            "Nominal": 1,
            "Name": "Доллар США",
            "Value": 91.50,
        },
        "EUR": {
            "CharCode": "EUR",
            "Nominal": 1,
            "Name": "Евро",
            "Value": 98.40,
        },
    },
}


class CurrencyApiError(RuntimeError):
    """Ошибка обращения к внешнему сервису курсов валют или разбора JSON-ответа."""


def _parse_rate_payload(payload: Any, currency: str) -> dict[str, Any]:
    """Извлекает курс выбранной валюты и дату из JSON-ответа ЦБ РФ."""
    if not isinstance(payload, dict):
        raise CurrencyApiError("Получен пустой или некорректный ответ от сервиса курсов валют.")

    valute = payload.get("Valute")
    if not isinstance(valute, dict) or currency not in valute:
        raise CurrencyApiError(f"В ответе сервиса отсутствует курс для валюты {currency}.")

    entry = valute[currency]
    if not isinstance(entry, dict):
        raise CurrencyApiError(f"Некорректный формат записи курса для валюты {currency}.")

    try:
        value = float(entry["Value"])
        nominal = int(entry.get("Nominal", 1))
    except (KeyError, TypeError, ValueError) as exc:
        raise CurrencyApiError("Не удалось прочитать числовое значение курса валюты.") from exc

    if value <= 0 or nominal <= 0:
        raise CurrencyApiError("Сервис вернул некорректное нулевое или отрицательное значение курса.")

    raw_date = str(payload.get("Date") or "").strip()
    rate_date = raw_date[:10] if len(raw_date) >= 10 else "н/д"

    return {
        "currency": currency,
        "name": str(entry.get("Name") or currency),
        "rate": round(value / nominal, 4),
        "date": rate_date,
    }


def fetch_currency_rate(
    currency: str,
    mode: str | None = None,
    timeout: float | None = None,
) -> dict[str, Any]:
    """Возвращает курс выбранной валюты (USD или EUR) к рублю."""
    code = (currency or "").strip().upper()
    if code not in SUPPORTED_CURRENCIES:
        raise CurrencyApiError(f"Неподдерживаемая валюта: {currency}. Доступны USD и EUR.")

    active_mode = (mode or os.environ.get("CURRENCY_API_MODE", "live")).strip().lower()
    if active_mode not in ("live", "demo", "offline"):
        active_mode = "live"

    if active_mode == "offline":
        raise CurrencyApiError(
            "Сервис курсов валют временно недоступен (режим offline). "
            "Исходные цены в рублях сохранены на странице."
        )

    if active_mode == "demo":
        result = _parse_rate_payload(DEMO_RESPONSE, code)
        result["mode"] = "demo"
        result["is_demo"] = True
        return result

    effective_timeout = float(
        timeout if timeout is not None else os.environ.get("CURRENCY_API_TIMEOUT", DEFAULT_TIMEOUT)
    )
    req = urllib.request.Request(
        API_URL,
        headers={"User-Agent": "UMAHorseClub/1.0 (+http://127.0.0.1:8080)"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=effective_timeout) as response:
            raw_body = response.read().decode("utf-8", errors="replace").strip()
    except urllib.error.HTTPError as exc:
        raise CurrencyApiError(
            f"Сервис курсов валют вернул код ошибки HTTP {exc.code}. "
            "Исходные цены в рублях сохранены на странице."
        ) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise CurrencyApiError(
            "Не удалось получить ответ от сервиса курсов валют (тайм-аут или нет сети). "
            "Исходные цены в рублях сохранены на странице."
        ) from exc

    if not raw_body:
        raise CurrencyApiError(
            "Сервис курсов валют вернул пустой ответ. Исходные цены в рублях сохранены на странице."
        )

    try:
        payload = json.loads(raw_body)
    except json.JSONDecodeError as exc:
        raise CurrencyApiError("Не удалось разобрать JSON-ответ сервиса курсов валют.") from exc

    result = _parse_rate_payload(payload, code)
    result["mode"] = "live"
    result["is_demo"] = False
    return result


def convert_service_price(
    service_title: str,
    price_rub: int | float,
    currency: str,
    mode: str | None = None,
    timeout: float | None = None,
) -> dict[str, Any]:
    """Пересчитывает стоимость программы занятий из RUB в USD или EUR.

    При любом сбое возвращает словарь с ``ok=False`` и текстом ошибки,
    не нарушая работу страницы услуг и онлайн-записи.
    """
    code = (currency or "").strip().upper()
    try:
        rate_info = fetch_currency_rate(code, mode=mode, timeout=timeout)
    except CurrencyApiError as exc:
        return {
            "ok": False,
            "service_title": service_title,
            "price_rub": int(round(price_rub)),
            "currency": code,
            "error": str(exc),
        }

    rate = rate_info["rate"]
    converted = round(float(price_rub) / rate, 2)
    formatted = f"{converted:,.2f}".replace(",", " ").replace(".", ",") + f" {code}"

    return {
        "ok": True,
        "service_title": service_title,
        "price_rub": int(round(price_rub)),
        "currency": code,
        "currency_name": rate_info["name"],
        "rate": rate,
        "rate_formatted": f"{rate:.2f}".replace(".", ","),
        "date": rate_info["date"],
        "amount": converted,
        "formatted": formatted,
        "mode": rate_info["mode"],
        "is_demo": rate_info["is_demo"],
    }
