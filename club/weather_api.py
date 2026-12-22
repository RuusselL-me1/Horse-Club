from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from typing import Any

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
DEFAULT_LAT = float(os.environ.get("CLUB_LAT", "56.8527"))
DEFAULT_LON = float(os.environ.get("CLUB_LON", "53.2115"))
DEFAULT_CITY = os.environ.get("CLUB_CITY", "Ижевск (загородный манеж)")
DEFAULT_TIMEOUT = 5.0
CACHE_TTL_SEC = 900.0

_WEATHER_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}

WMO_LABELS: dict[int, str] = {
    0: "Ясно",
    1: "Преимущественно ясно",
    2: "Переменная облачность",
    3: "Пасмурно",
    45: "Туман",
    48: "Изморозь",
    51: "Лёгкая морось",
    53: "Морось",
    55: "Сильная морось",
    61: "Небольшой дождь",
    63: "Дождь",
    65: "Сильный дождь",
    71: "Небольшой снег",
    73: "Снегопад",
    75: "Сильный снегопад",
    77: "Снежная крупа",
    80: "Кратковременный дождь",
    81: "Ливневый дождь",
    82: "Сильный ливень",
    85: "Снежный заряд",
    86: "Сильный снегопад",
    95: "Гроза",
}

def clear_cache() -> None:
    _WEATHER_CACHE.clear()

def _riding_advice(temp_max: float, wind_max: float, precip_prob: int, wmo_code: int) -> tuple[str, str]:
    if wmo_code >= 95 or wind_max >= 38 or precip_prob >= 75:
        return (
            "Рекомендуем крытый манеж",
            "Ожидаются неблагоприятные погодные условия для выезда в лес — крытый манеж работает в штатном режиме.",
        )
    if temp_max <= -15 or precip_prob >= 45 or wind_max >= 26:
        return (
            "Лучше крытый манеж или короткий выезд",
            "Захватите тёплые перчатки и ветрозащитную куртку; при усилении ветра перенесём занятие под крышу.",
        )
    return (
        "Комфортно для лесной прогулки и плаца",
        "Подходящая погода для выезда на открытый плац и лесной маршрут в сопровождении инструктора.",
    )

def fetch_riding_weather(
    visit_date: str | None = None,
    mode: str | None = None,
    timeout: float | None = None,
) -> dict[str, Any]:
    target_date = (visit_date or date.today().isoformat()).strip()[:10]
    active_mode = (mode or os.environ.get("WEATHER_API_MODE", "live")).strip().lower()
    if active_mode not in ("live", "demo", "offline"):
        active_mode = "live"

    if active_mode == "offline":
        return {
            "ok": False,
            "date": target_date,
            "error": "Сервис прогноза погоды временно недоступен. Крытый манеж работает в любую погоду.",
        }

    if active_mode == "demo":
        advice, detail = _riding_advice(-4.0, 12.0, 15, 2)
        return {
            "ok": True,
            "date": target_date,
            "city": DEFAULT_CITY,
            "temp_min": -8.5,
            "temp_max": -4.0,
            "wind_max": 12.0,
            "precip_prob": 15,
            "condition": WMO_LABELS[2],
            "recommendation": advice,
            "detail": detail,
            "source": "Open-Meteo (учебный режим)",
            "is_demo": True,
        }

    now = time.monotonic()
    cached = _WEATHER_CACHE.get(target_date)
    if cached and (now - cached[0]) < CACHE_TTL_SEC:
        return dict(cached[1])

    params = urllib.parse.urlencode({
        "latitude": DEFAULT_LAT,
        "longitude": DEFAULT_LON,
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,wind_speed_10m_max,precipitation_probability_max",
        "timezone": "auto",
        "forecast_days": 14,
    })
    url = f"{OPEN_METEO_URL}?{params}"
    effective_timeout = float(
        timeout if timeout is not None else os.environ.get("WEATHER_API_TIMEOUT", DEFAULT_TIMEOUT)
    )
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "UMAHorseClub/2.0", "Accept": "application/json"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=effective_timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8", errors="replace"))
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
        return {
            "ok": False,
            "date": target_date,
            "error": "Не удалось загрузить прогноз Open-Meteo. Запись на занятие работает в обычном режиме.",
        }

    daily = payload.get("daily") if isinstance(payload, dict) else None
    if not isinstance(daily, dict) or not daily.get("time"):
        return {
            "ok": False,
            "date": target_date,
            "error": "Прогноз на выбранную дату недоступен.",
        }

    times = daily["time"]
    if target_date in times:
        idx = times.index(target_date)
    else:
        idx = 0
        target_date = str(times[0])

    t_max = float(daily["temperature_2m_max"][idx])
    t_min = float(daily["temperature_2m_min"][idx])
    wind = float(daily["wind_speed_10m_max"][idx])
    precip_raw = daily.get("precipitation_probability_max", [0])[idx]
    precip = int(precip_raw) if precip_raw is not None else 0
    wmo = int(daily.get("weather_code", [0])[idx] or 0)
    advice, detail = _riding_advice(t_max, wind, precip, wmo)

    result = {
        "ok": True,
        "date": target_date,
        "city": DEFAULT_CITY,
        "temp_min": round(t_min, 1),
        "temp_max": round(t_max, 1),
        "wind_max": round(wind, 1),
        "precip_prob": precip,
        "condition": WMO_LABELS.get(wmo, "Переменная погода"),
        "recommendation": advice,
        "detail": detail,
        "source": "Open-Meteo",
        "is_demo": False,
    }
    _WEATHER_CACHE[target_date] = (now, dict(result))
    return result
