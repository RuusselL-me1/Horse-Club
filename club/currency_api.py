from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from typing import Any

CBR_JSON_URL = "https://www.cbr-xml-daily.ru/daily_json.js"
OPEN_ER_URL = "https://open.er-api.com/v6/latest/RUB"
CBR_XML_URL = "https://www.cbr.ru/scripts/XML_daily.asp"

SUPPORTED_CURRENCIES = ("USD", "EUR", "CNY")
CURRENCY_NAMES = {
    "USD": "Доллар США",
    "EUR": "Евро",
    "CNY": "Китайский юань",
}
DEFAULT_TIMEOUT = 6.0
CACHE_TTL_SEC = 600.0

_RATE_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}

DEMO_RESPONSE: dict[str, Any] = {
    "Date": "2026-12-22T11:30:00+03:00",
    "Valute": {
        "USD": {"CharCode": "USD", "Nominal": 1, "Name": "Доллар США", "Value": 91.50},
        "EUR": {"CharCode": "EUR", "Nominal": 1, "Name": "Евро", "Value": 98.40},
        "CNY": {"CharCode": "CNY", "Nominal": 1, "Name": "Китайский юань", "Value": 12.60},
    },
}

class CurrencyApiError(RuntimeError):
    pass

def clear_cache() -> None:
    _RATE_CACHE.clear()

def _http_get_bytes(url: str, timeout: float) -> bytes:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) UMAHorseClub/2.0",
            "Accept": "application/json, application/xml, text/xml, */*",
        },
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return response.read()

def _parse_cbr_json(payload: Any, currency: str) -> dict[str, Any]:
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
        raise CurrencyApiError("Сервис вернул некорректное значение курса.")
    raw_date = str(payload.get("Date") or "").strip()
    rate_date = raw_date[:10] if len(raw_date) >= 10 else "н/д"
    return {
        "currency": currency,
        "name": str(entry.get("Name") or CURRENCY_NAMES.get(currency, currency)),
        "rate": round(value / nominal, 4),
        "date": rate_date,
        "source": "ЦБ РФ (cbr-xml-daily.ru)",
    }

def _parse_open_er_json(payload: Any, currency: str) -> dict[str, Any]:
    if not isinstance(payload, dict) or payload.get("result") != "success":
        raise CurrencyApiError("Резервный сервис курсов вернул некорректный ответ.")
    rates = payload.get("rates")
    if not isinstance(rates, dict) or currency not in rates:
        raise CurrencyApiError(f"Курс {currency} отсутствует в ответе open.er-api.com.")
    per_rub = float(rates[currency])
    if per_rub <= 0:
        raise CurrencyApiError("Некорректный курс от open.er-api.com.")
    rub_per_unit = 1.0 / per_rub
    raw_date = str(payload.get("time_last_update_utc") or "").strip()
    return {
        "currency": currency,
        "name": CURRENCY_NAMES.get(currency, currency),
        "rate": round(rub_per_unit, 4),
        "date": raw_date[:16] if raw_date else "актуальная дата",
        "source": "ExchangeRate-API (open.er-api.com)",
    }

def _parse_cbr_xml(raw_bytes: bytes, currency: str) -> dict[str, Any]:
    if not raw_bytes or not raw_bytes.strip():
        raise CurrencyApiError("Пустой XML-ответ ЦБ РФ.")
    try:
        root = ET.fromstring(raw_bytes)
    except ET.ParseError as exc:
        raise CurrencyApiError("Некорректный XML-ответ ЦБ РФ.") from exc
    raw_date = (root.attrib.get("Date") or "").strip()
    parts = raw_date.split(".")
    rate_date = f"{parts[2]}-{parts[1]}-{parts[0]}" if len(parts) == 3 else (raw_date or "н/д")
    for item in root.findall("Valute"):
        code = (item.findtext("CharCode") or "").strip().upper()
        if code != currency:
            continue
        val = float((item.findtext("Value") or "0").replace(",", "."))
        nom = float((item.findtext("Nominal") or "1").replace(",", "."))
        if val > 0 and nom > 0:
            return {
                "currency": currency,
                "name": (item.findtext("Name") or CURRENCY_NAMES.get(currency, currency)).strip(),
                "rate": round(val / nom, 4),
                "date": rate_date,
                "source": "Банк России (cbr.ru)",
            }
    raise CurrencyApiError(f"Валюта {currency} не найдена в XML ЦБ РФ.")

def fetch_currency_rate(
    currency: str,
    mode: str | None = None,
    timeout: float | None = None,
) -> dict[str, Any]:
    code = (currency or "").strip().upper()
    if code not in SUPPORTED_CURRENCIES:
        raise CurrencyApiError(f"Неподдерживаемая валюта: {currency}. Доступны USD, EUR и CNY.")

    active_mode = (mode or os.environ.get("CURRENCY_API_MODE", "live")).strip().lower()
    if active_mode not in ("live", "demo", "offline"):
        active_mode = "live"

    if active_mode == "offline":
        raise CurrencyApiError(
            "Сервис курсов валют временно недоступен (режим offline). Исходные цены в рублях сохранены на странице."
        )

    if active_mode == "demo":
        result = _parse_cbr_json(DEMO_RESPONSE, code)
        result["mode"] = "demo"
        result["is_demo"] = True
        return result

    cached = _RATE_CACHE.get(code)
    now = time.monotonic()
    if cached and (now - cached[0]) < CACHE_TTL_SEC:
        return dict(cached[1])

    effective_timeout = float(
        timeout if timeout is not None else os.environ.get("CURRENCY_API_TIMEOUT", DEFAULT_TIMEOUT)
    )
    providers = (
        (CBR_JSON_URL, lambda b: _parse_cbr_json(json.loads(b.decode("utf-8", errors="replace")), code)),
        (OPEN_ER_URL, lambda b: _parse_open_er_json(json.loads(b.decode("utf-8", errors="replace")), code)),
        (CBR_XML_URL, lambda b: _parse_cbr_xml(b, code)),
    )
    for url, parser in providers:
        try:
            raw = _http_get_bytes(url, effective_timeout)
            if not raw or not raw.strip():
                raise CurrencyApiError("Сервис вернул пустой ответ.")
            parsed = parser(raw)
            parsed["mode"] = "live"
            parsed["is_demo"] = False
            _RATE_CACHE[code] = (now, dict(parsed))
            return parsed
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, CurrencyApiError, ValueError):
            continue

    raise CurrencyApiError(
        "Не удалось получить актуальный курс валют ни от одного внешнего источника. "
        "Исходные цены в рублях сохранены на странице."
    )

def convert_service_price(
    service_title: str,
    price_rub: int | float,
    currency: str,
    mode: str | None = None,
    timeout: float | None = None,
) -> dict[str, Any]:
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
        "source": rate_info.get("source", "ЦБ РФ"),
        "amount": converted,
        "formatted": formatted,
        "mode": rate_info["mode"],
        "is_demo": rate_info["is_demo"],
    }
