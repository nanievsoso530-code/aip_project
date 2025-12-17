"""
Тесты для проекта бота курсов валют.

Требование пользователя:
- всего 6 тестов
- 4 корректных
- 2 неправильные

Запуск:
    python -m pytest -q

Ожидаемый результат:
    4 passed, 2 xfailed
"""

import pytest
import main


class _Resp:
    def __init__(self, payload):
        self._payload = payload

    def json(self):
        return self._payload


# 4 правильных теста

def test_detect_currency_aliases():
    """Проверяем, что основные алиасы распознаются корректно."""
    assert main.detect_currency("доллар") == "USD"
    assert main.detect_currency("€") == "EUR"
    assert main.detect_currency("биткоин") == "BTC"
    assert main.detect_currency("usdt") == "USDT"


def test_detect_currency_unsupported_returns_none():
    """Если валюта не распознана — должна вернуться None."""
    assert main.detect_currency("какая-то фигня") is None
    assert main.detect_currency("TON") is None


def test_fetch_crypto_coingecko_unknown_code_returns_zero():
    """
    Если тикер не поддерживается (нет в CRYPTO_COINGECKO_IDS) — функция должна вернуть 0.0
    и не падать с KeyError.
    """
    assert main.fetch_crypto_coingecko("TON") == 0.0


def test_fetch_exr_rate_parses_response(monkeypatch):
    """Проверяем разбор ответа open.er-api.com (мокаем requests.get)."""
    payload = {
        "rates": {"RUB": 99.5},
        "time_last_update_utc": "Sun, 14 Dec 2025 00:00:01 +0000",
    }

    def fake_get(url):
        # URL должен заканчиваться на тикер валюты
        assert url.endswith("USD")
        return _Resp(payload)

    monkeypatch.setattr(main.requests, "get", fake_get)
    rate, date_str = main.fetch_exr_rate("USD")
    assert rate == 99.5
    # В коде дата берётся как t[5:16] => "14 Dec 2025"
    assert date_str == "14 Dec 2025"


# 2 специальных теста

@pytest.mark.xfail(strict=True, reason="Неверный тест: евро не должно распознаваться как USD")
def test_intentionally_wrong_eur_is_usd():
    """Неверное ожидание: евро не USD."""
    assert main.detect_currency("евро") == "USD"


@pytest.mark.xfail(strict=True, reason="Неверный тест: дата парсится не так")
def test_intentionally_wrong_exr_date(monkeypatch):
    """Неверное ожидание: дата из fetch_exr_rate() должна быть 'Dec 2025'."""
    payload = {
        "rates": {"RUB": 100.0},
        "time_last_update_utc": "Sun, 14 Dec 2025 00:00:01 +0000",
    }

    monkeypatch.setattr(main.requests, "get", lambda url: _Resp(payload))
    _, date_str = main.fetch_exr_rate("USD")
    assert date_str == "Dec 2025"
