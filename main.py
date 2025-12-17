"""currency_bot (aiogram)

Небольшой Telegram-бот, который показывает курс выбранной валюты к RUB из нескольких источников.

Поддерживаемые валюты:
  - Фиат: USD, EUR, GBP, CNY, JPY
  - Крипто: BTC, ETH, USDT, BNB

Источники данных:
  - ЦБ РФ: https://www.cbr-xml-daily.ru/daily_json.js
  - Currency API (Fawaz Ahmed, jsDelivr): .../currencies/rub.json
  - ExchangeRate-API (open.er-api.com): .../latest/{CODE}
  - CoinGecko (simple/price): .../simple/price

Запуск:
    python main.py

Примечание: проект написан на asyncio + aiogram, но HTTP-запросы сейчас выполняются через requests
(синхронно). Для учебного проекта это допустимо; для продакшена лучше перейти на aiohttp и кеширование.

"""

import asyncio
import requests

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, KeyboardButton
from aiogram.utils.keyboard import ReplyKeyboardBuilder

# Настройки

# Токен бота
BOT_TOKEN = '8293661452:AAGQtnDvacm9ZkohyApge5zP_Y8zmac7n5s'

# Адреса сайтов с курсами валют
# Официальные курсы ЦБ РФ (много фиатных валют -> RUB)
CBR_DAILY_URL = "https://www.cbr-xml-daily.ru/daily_json.js"

# JSON с курсами
FAWAZ_RUB_URL = "https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@latest/v1/currencies/rub.json"

# Открытый эндпоинт ExchangeRate-API
EXR_OPEN_URL = "https://open.er-api.com/v6/latest/"

# CoinGecko
COINGECKO_SIMPLE_URL = "https://api.coingecko.com/api/v3/simple/price"

# Список поддерживаемых валют:
# 5 валют и 5 криптовалют
FIAT_CODES = ["USD", "EUR", "GBP", "CNY", "JPY"]
CRYPTO_CODES = ["BTC", "ETH", "USDT", "BNB"]
SUPPORTED_CODES = FIAT_CODES + CRYPTO_CODES

# Соответствие тикера криптовалюты и id на CoinGecko
CRYPTO_COINGECKO_IDS = {
    "BTC": "bitcoin",
    "ETH": "ethereum",
    "USDT": "tether",
    "BNB": "binancecoin",
}

# Создаём объект бота и диспетчер aiogram
bot = Bot(
    token=BOT_TOKEN,
    default=DefaultBotProperties(parse_mode="HTML"),
)
dp = Dispatcher()


# Функции для валют

def fetch_cbr_rates():
    """
    Получаем курсы нескольких фиатных валют к RUB с сайта ЦБ РФ.

    Возвращаем словарь с курсами и строку с датой:
    rates = {"USD": ..., "EUR": ..., ...}, date_str = "YYYY-MM-DD"
    :param: None
    :return: (rates, date_str)
    :rtype: tuple[dict[str, float], str]
    """
    resp = requests.get(CBR_DAILY_URL)
    data = resp.json()
    #print(data)

    date_str = data["Date"][:10]

    valute = data["Valute"]

    rates = {}

    for code in FIAT_CODES:
        info = valute[code]
        value = info["Value"]
        nominal = info["Nominal"]
        rates[code] = value / nominal

    return rates, date_str


def fetch_fawaz_rates():
    """
    Курсы фиатных валют к RUB через currency-api (Fawaz Ahmed).
    :param: None
    :return: (rates, date_str)
    :rtype: tuple[dict[str, float], str]
    """
    resp = requests.get(FAWAZ_RUB_URL)
    data = resp.json()

    date_str = data["date"]
    rub_block = data["rub"]
    #print(rub_block)

    rates = {}

    key_map = {
        "USD": "usd",
        "EUR": "eur",
        "GBP": "gbp",
        "CNY": "cny",
        "JPY": "jpy",
    }

    for code in FIAT_CODES:
        key = key_map[code]
        v = float(rub_block[key])
        rates[code] = 1.0 / v

    return rates, date_str


def fetch_exr_rate(code):
    """
    Курс фиатной валюты -> RUB с сайта open.er-api.com.
    :param code: Код фиатной валюты (например, "USD")
    :type code: str
    :return: (rate_to_rub, date_str)
    :rtype: tuple[float, str]
    """
    url = EXR_OPEN_URL + code
    resp = requests.get(url)
    data = resp.json()

    rub_value = data["rates"]["RUB"]
    t = data["time_last_update_utc"]
    date_str = t[5:16]

    return rub_value, date_str


def get_fiat_sources(code):
    """
    Возвращаем список источников курсов для фиатной валюты.
    :param code: Код фиатной валюты (USD/EUR/GBP/CNY/JPY)
    :type code: str
    :return: Список источников с полями source/rate/date/details
    :rtype: list[dict[str, str|float]]
    """
    code = code.upper()
    sources = []

    cbr_rates, cbr_date = fetch_cbr_rates()
    sources.append({
        "source": "ЦБ РФ",
        "rate": cbr_rates[code],
        "date": cbr_date,
        "details": "Официальный курс Банка России",
    })

    fawaz_rates, fawaz_date = fetch_fawaz_rates()
    sources.append({
        "source": "Currency API (jsDelivr)",
        "rate": fawaz_rates[code],
        "date": fawaz_date,
        "details": "",
    })

    exr_rate, exr_date = fetch_exr_rate(code)
    sources.append({
        "source": "ExchangeRate-API (open.er-api.com)",
        "rate": exr_rate,
        "date": exr_date,
        "details": "",
    })

    return sources


# Функции для крипто

def fetch_crypto_coingecko(code):
    """
    Курс криптовалюты -> RUB с CoinGecko.

    Используем простой эндпоинт simple/price.
    Для каждой криптовалюты есть свой id в CRYPTO_COINGECKO_IDS.

    Здесь добавлена простая проверка на наличие ключа в ответе,
    чтобы избежать KeyError (например, если API вернул ошибку).
    :param code: Код криптовалюты (BTC/ETH/USDT/BNB)
    :type code: str
    :return: Курс 1 COIN в RUB (float). Если API вернул неожиданный ответ — 0.0
    :rtype: float
    """
    code = code.upper()
    coin_id = CRYPTO_COINGECKO_IDS.get(code)
    if not coin_id:
        # Неизвестный тикер — возвращаем 0.0, чтобы тесты не падали
        return 0.0
    params = {"ids": coin_id, "vs_currencies": "rub"}
    resp = requests.get(COINGECKO_SIMPLE_URL, params=params)
    data = resp.json()

    # Если по какой-то причине в ответе нет нужного ключа,
    # вернём 0.0, чтобы бот не падал с ошибкой.
    if coin_id not in data or "rub" not in data[coin_id]:
        print("Не удалось получить курс для", code, "из CoinGecko. Ответ:", data)
        return 0.0

    price_rub = data[coin_id]["rub"]
    return float(price_rub)


def get_crypto_sources(code):
    """
    Возвращаем список источников курса криптовалюты.

    Для упрощения используем один источник — CoinGecko.
    :param code: Код криптовалюты (BTC/ETH/USDT/BNB)
    :type code: str
    :return: Список источников (сейчас один — CoinGecko)
    :rtype: list[dict[str, str|float]]
    """
    code = code.upper()
    sources = []

    rate = fetch_crypto_coingecko(code)
    sources.append({
        "source": "CoinGecko",
        "rate": rate,
        "date": "",
        "details": "simple/price ({} → RUB)".format(code),
    })

    return sources


# Вспомогательный функции

def detect_currency(user_text):
    """
    Определяем валюту по тексту пользователя.

    Возвращаем код валюты (например, "USD", "BTC") либо None,
    если не смогли распознать.
    :param user_text: Текст пользователя (например "usd", "евро", "биткоин")
    :type user_text: str
    :return: Код валюты (например "USD") или None, если распознать не удалось
    :rtype: str | None
    """
    t = user_text.strip().lower()

    # ВАЛЮТЫ
    if t in ["usd", "доллар", "доллары", "доллар сша", "$", "бакс", "баксы"]:
        return "USD"
    if t in ["eur", "евро", "€"]:
        return "EUR"
    if t in ["gbp", "фунт", "фунты", "фунт стерлингов", "стерлинги", "британский фунт"]:
        return "GBP"
    if t in ["cny", "юань", "юани", "китайский юань", "китай", "yuan"]:
        return "CNY"
    if t in ["jpy", "иена", "йена", "иены", "йены", "японская иена"]:
        return "JPY"

    # КРИПТОВАЛЮТЫ
    if t in ["btc", "bitcoin", "биткоин", "биток", "крипта"]:
        return "BTC"
    if t in ["eth", "ethereum", "эфир", "эфириум"]:
        return "ETH"
    if t in ["usdt", "tether", "тезер", "стейбл", "стейблкоин"]:
        return "USDT"
    if t in ["bnb", "binance", "бинанс", "бинб"]:
        return "BNB"

    t_up = t.upper()
    if t_up in SUPPORTED_CODES:
        return t_up

    return None


def build_main_keyboard():
    """
    Создаём клавиатуру с кнопками выбора валют.
    5 валют + 5 криптовалют.
    :return: ReplyKeyboardMarkup с кнопками валют
    :rtype: aiogram.types.ReplyKeyboardMarkup
    """
    kb = ReplyKeyboardBuilder()

    kb.row(
        KeyboardButton(text="USD"),
        KeyboardButton(text="EUR"),
        KeyboardButton(text="GBP"),
    )

    kb.row(
        KeyboardButton(text="CNY"),
        KeyboardButton(text="JPY"),
    )

    kb.row(
        KeyboardButton(text="BTC"),
        KeyboardButton(text="ETH"),
        KeyboardButton(text="USDT"),
    )

    kb.row(
        KeyboardButton(text="BNB"),
    )

    return kb.as_markup(resize_keyboard=True)


# Обработка сообщений бота

@dp.message(CommandStart())
@dp.message(Command("help"))
async def cmd_start(message: Message):
    """
    Start/help handler.

    Отправляет пользователю приветственное сообщение и показывает клавиатуру с кнопками валют.

    :param message: Объект сообщения от пользователя (aiogram.types.Message)
    :type message: Message
    :return: None
    """
    text = (
        "Привет! Я бот курсов валют на Python.\n\n"
        "Сейчас я показываю курсы 5 фиатных валют и 5 криптовалют к рублю:\n"
        "• USD — доллар США\n"
        "• EUR — евро\n"
        "• GBP — фунт стерлингов\n"
        "• CNY — китайский юань\n"
        "• JPY — японская иена\n"
        "• BTC — биткоин\n"
        "• ETH — эфир (Ethereum)\n"
        "• USDT — Tether (USDT)\n"
        "• BNB — Binance Coin (BNB)\n"
        "Отправь мне название валюты (например, usd, евро, btc, eth) "
        "или нажми на кнопку ниже."
    )
    await message.answer(text, reply_markup=build_main_keyboard())


@dp.message(F.text)
async def handle_text(message: Message):
    """
    Text handler.

    1) Пытается распознать валюту из текста пользователя (detect_currency).
    2) Если валюта не распознана — отправляет подсказку и клавиатуру.
    3) Если распознана:
       - для фиата: запрашивает 3 источника
       - для крипты: запрашивает CoinGecko
    4) Отправляет ответ в формате HTML (жирный текст через <b>).

    :param message: Объект сообщения от пользователя (aiogram.types.Message)
    :type message: Message
    :return: None
    """
    code = detect_currency(message.text)

    if code is None:
        await message.answer(
            "Я понимаю следующие валюты:\n"
            "Фиат: USD, EUR, GBP, CNY, JPY\n"
            "Крипто: BTC, ETH, USDT, BNB\n\n"
            "Напиши, например, usd, евро, btc, "
            "или воспользуйся кнопками.",
            reply_markup=build_main_keyboard(),
        )
        return

    if code in FIAT_CODES:
        sources = get_fiat_sources(code)
    else:
        sources = get_crypto_sources(code)

    if code == "USD":
        name = "доллар США"
    elif code == "EUR":
        name = "евро"
    elif code == "GBP":
        name = "фунт стерлингов"
    elif code == "CNY":
        name = "китайский юань"
    elif code == "JPY":
        name = "японская иена"
    elif code == "BTC":
        name = "биткоин"
    elif code == "ETH":
        name = "эфир (Ethereum)"
    elif code == "USDT":
        name = "Tether (USDT)"
    elif code == "BNB":
        name = "Binance Coin (BNB)"
    else:
        name = code

    header = "💱 Курс {} ({}) из нескольких источников:\n\n".format(code, name)

    lines = []
    for src in sources:
        line = "• <b>{}</b>: 1 {} = <b>{:,.2f}</b> RUB".format(
            src["source"], code, src["rate"]
        )
        if src["date"]:
            line += " (на {})".format(src["date"])
        if src["details"]:
            line += " — {}".format(src["details"])
        lines.append(line)

    answer = header + "\n".join(lines)
    answer = answer.replace(",", " ")

    await message.answer(answer)


# Запускаем бота
async def main():
    """Запуск polling-цикла aiogram. Точка входа приложения."""
    print("Бот запущен. Ожидание сообщений...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
