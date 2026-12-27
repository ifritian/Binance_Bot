"""
Все настройки бота читаются из .env файла (см. .env.example).
Никаких ключей в коде - только через переменные окружения.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).parent

# --- Telegram (Bot API - бот добавлен админом в канал) ---
# Username канала без @, например: resultrsi
FOLLOWUP_CHANNEL_USERNAME = os.environ.get("FOLLOWUP_CHANNEL_USERNAME", "")
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")

# Канал для КРОССПОСТИНГА наших же постов (текст с Binance Square) -
# ОТДЕЛЬНЫЙ от FOLLOWUP_CHANNEL_USERNAME выше: тот канал бот только
# читает (источник дайджестов), а сюда сам ПУБЛИКУЕТ. Тот же бот
# (тот же TELEGRAM_BOT_TOKEN) должен быть добавлен админом и в этот
# канал тоже, с правом Post Messages.
# Формат: "@my_channel" (с собакой, для публичных) либо числовой
# chat_id вида "-1001234567890" (для приватных каналов).
TELEGRAM_PUBLISH_CHANNEL = os.environ.get("TELEGRAM_PUBLISH_CHANNEL", "")

# --- Bluesky (AT Protocol) - кросспостинг постов, как и в Telegram ---
# Оба значения ОПЦИОНАЛЬНЫ (как TELEGRAM_PUBLISH_CHANNEL выше) - если не
# заполнены, bluesky_publisher.is_configured() вернёт False и main.py
# молча пропустит кросспост в Bluesky, не считая это ошибкой.
#
# BLUESKY_HANDLE - твой handle в Bluesky (например "alexei.bsky.social").
# BLUESKY_APP_PASSWORD - App Password, НЕ основной пароль от аккаунта -
# создаётся в самом Bluesky: Settings -> App passwords -> Add App
# Password. Никакого Developer-портала или App Review не нужно.
BLUESKY_HANDLE = os.environ.get("BLUESKY_HANDLE", "")
BLUESKY_APP_PASSWORD = os.environ.get("BLUESKY_APP_PASSWORD", "")
# Формат "Тизер-график" - доля ОБЫЧНЫХ (не "сильных", см.
# post_format.BLUESKY_THREAD_MIN_SCORE) сигналов с картинкой, которые
# уходят в Bluesky минималистичным тизером (см. post_format.
# build_bluesky_teaser) вместо полного хука+сетапа. Не 100%, иначе
# переход в Telegram за разбором обесценился бы - тизер должен быть
# исключением, а не нормой.
BLUESKY_TEASER_PROBABILITY = float(os.environ.get("BLUESKY_TEASER_PROBABILITY", "0.25"))

# Вероятность добавить CTA-строку про выгоду/фичи Binance Square к посту
# на Square (см. post_format.maybe_binance_cta) - не 100%, иначе каждый
# пост выглядел бы как реклама и мог бы триггернуть модерацию.
BINANCE_CTA_PROBABILITY = float(os.environ.get("BINANCE_CTA_PROBABILITY", "0"))  # рекламы площадки в постах нет

# Белый список монет для сигналов на Square (см. coin_whitelist.py).
# ENABLED=false - публиковать любые монеты, как раньше. EXTRA/EXCLUDE -
# списки тикеров через запятую: добавить к базовому списку / убрать из него.
SQUARE_COIN_WHITELIST_ENABLED = os.environ.get("SQUARE_COIN_WHITELIST_ENABLED", "true").strip().lower() != "false"
SQUARE_COIN_WHITELIST_EXTRA = os.environ.get("SQUARE_COIN_WHITELIST_EXTRA", "")
SQUARE_COIN_WHITELIST_EXCLUDE = os.environ.get("SQUARE_COIN_WHITELIST_EXCLUDE", "")

# Как часто вместо короткого сигнала выходит вариант "простыми словами"
# (см. signal_explainer.py). 0 - никогда, только короткий формат.
SIGNAL_EXPLAIN_INTERVAL_HOURS = float(os.environ.get("SIGNAL_EXPLAIN_INTERVAL_HOURS") or "48")

# Общие #-хэштеги для постов на Square без собственной темы (список через
# запятую, например "#Crypto,#Trading"). Теги, забитые тысячами постов,
# почти не дают охвата - если на Square есть актуальная трендовая тема/
# кампания, добавь её сюда через секрет SQUARE_GENERAL_HASHTAGS в GitHub,
# код менять не нужно. К каждому посту берётся ОДИН тег из списка.
SQUARE_GENERAL_HASHTAGS = [
    tag.strip() if tag.strip().startswith("#") else f"#{tag.strip()}"
    for tag in (
        os.environ.get("SQUARE_GENERAL_HASHTAGS") or "#Crypto,#Trading,#Altcoins,#CryptoTrading"
    ).split(",")
    if tag.strip().lstrip("#")
] or ["#Crypto"]

# Вероятность добавить рукописные "от руки" пометки на график (круг у
# входа + галочка у выхода, см. chart_generator.draw_win_annotations)
# к посту "Забрали профит!" - не 100%, чтобы это читалось как живая,
# спонтанная деталь, а не как штамп на каждой картинке.
WIN_ANNOTATION_PROBABILITY = float(os.environ.get("WIN_ANNOTATION_PROBABILITY", "0.35"))

# То же самое, но для графика ОБЫЧНОГО (ещё не закрытого) сигнала - круг
# у зоны входа + стрелка по направлению сделки (см. chart_generator.
# draw_signal_annotations). Ниже, чем WIN_ANNOTATION_PROBABILITY: у
# ещё не подтверждённой сделки пометка "от руки" уместна реже, чем у
# уже сработавшего результата.
SIGNAL_ANNOTATION_PROBABILITY = float(os.environ.get("SIGNAL_ANNOTATION_PROBABILITY", "0.2"))

# Случайная задержка (в минутах) перед отложенным кросспостом в
# Telegram/Bluesky после публикации на Binance Square (см.
# main._schedule_crossposts) - каждая площадка получает свою
# независимую задержку в этом диапазоне, чтобы порядок публикации
# между площадками не был всегда одинаковым/механическим.
CROSSPOST_DELAY_MIN_MINUTES = float(os.environ.get("CROSSPOST_DELAY_MIN_MINUTES", "5"))
CROSSPOST_DELAY_MAX_MINUTES = float(os.environ.get("CROSSPOST_DELAY_MAX_MINUTES", "30"))

# Через сколько часов зависшая запись в очереди отложенных кросспостов
# считается устаревшей и удаляется (см. queue_manager.prune_stale_crossposts) -
# защита от бесконечного накопления в bot_state.db, если площадка была
# настроена в момент постановки в очередь, но перестала быть настроена.
CROSSPOST_STALE_HOURS = float(os.environ.get("CROSSPOST_STALE_HOURS", "24"))

# Твой Telegram USER_ID для слушания личных сообщений (опционально)
# Если заполнено - бот будет принимать сигналы и из личных сообщений от тебя
YOUR_USER_ID = os.environ.get("YOUR_USER_ID")
if YOUR_USER_ID:
    YOUR_USER_ID = int(YOUR_USER_ID)

# --- Binance Square ---
BINANCE_SQUARE_API_KEY = os.environ.get("BINANCE_SQUARE_API_KEY", "")
BINANCE_SQUARE_BASE_V1 = "https://www.binance.com/bapi/composite/v1/public/pgc/openApi"
BINANCE_SQUARE_BASE_V2 = "https://www.binance.com/bapi/composite/v2/public/pgc/openApi"
BINANCE_SQUARE_ENDPOINT = f"{BINANCE_SQUARE_BASE_V1}/content/add"

# --- Groq (генерация текста) ---
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
GROQ_MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")
GROQ_VISION_MODEL = os.environ.get("GROQ_VISION_MODEL", "qwen/qwen3.6-27b")
# Лимиты Groq free tier считаются ОТДЕЛЬНО по каждой модели (свой пул
# RPM/TPM/RPD на модель, см. https://console.groq.com/docs/rate-limits).
# GROQ_MODEL используется только для приоритетного формата (валютный
# сигнал - text_generator) - у него весь бюджет основной модели в
# одиночку. Все второстепенные форматы (мнение, хот-тейк, мини-урок,
# глоссарий, AMA, промо, поздравления, алерты волатильности, рибаланс)
# идут через GROQ_MODEL_SECONDARY - отдельная модель со своим пулом,
# поэтому они не конкурируют с публикацией сигналов за один и тот же
# TPM/RPM и не выбивают друг друга в 429, когда несколько окон публикации
# открываются в один тик.
GROQ_MODEL_SECONDARY = os.environ.get("GROQ_MODEL_SECONDARY", "openai/gpt-oss-20b")

# --- Поведение бота ---
MIN_POST_INTERVAL_HOURS = float(os.environ.get("MIN_POST_INTERVAL_HOURS", "2"))
# Общий "антидребезг" между ЛЮБЫМИ двумя постами в Binance Square,
# независимо от формата - поверх индивидуальных таймеров каждого
# формата (MIN_POST_INTERVAL_HOURS у сигналов, OPINION_INTERVAL_HOURS и
# т.д.). У каждого формата свой таймер, но они друг про друга не знают -
# без этой проверки два разных формата (например, сигнал и Treasury
# Index) могут технически выйти в Square с разницей в пару минут просто
# по случайному совпадению джиттеров, и такие посты буквально отъедают
# охват друг у друга (тот же пул подписчиков видит их почти одновременно,
# внимание/показы делятся). Проверяется через
# queue_manager.seconds_since_last_post("square_global") - см. main.py,
# _square_slot_available() и каждую try_publish_*, которая постит в
# Square. Binance не публикует точный порог для этого - оценка на основе
# общих паттернов (диминишинг ретёрнс, самоконкуренция за один и тот же
# пул подписчиков при кластеризации постов), настраивается по факту
# реальных данных просмотров.
MIN_SQUARE_POST_SPACING_MINUTES = float(os.environ.get("MIN_SQUARE_POST_SPACING_MINUTES", "45"))
# Режим "меньше, но лучше": суточный потолок постов в Square и дневное окно (UTC).
# Ночью и сверх потолка публикуются только срочные форматы (URGENT_SQUARE_FORMATS не проверяют это).
SQUARE_MAX_POSTS_PER_DAY = int(os.environ.get("SQUARE_MAX_POSTS_PER_DAY", "8"))
SQUARE_ACTIVE_HOUR_START_UTC = int(os.environ.get("SQUARE_ACTIVE_HOUR_START_UTC", "6"))
SQUARE_ACTIVE_HOUR_END_UTC = int(os.environ.get("SQUARE_ACTIVE_HOUR_END_UTC", "21"))
# Публикуем (и кладём в очередь сканера - см. scanner.py) только сигналы
# со score СТРОГО БОЛЬШЕ этого значения. Если в очереди нет ни одного
# такого - просто не публикуем в это окно и ждём следующего тика. На
# посты типа "image" (без числового score) порог не действует.
# 70 = нижняя граница качества "Moderate" в scanner._score_and_quality -
# раньше было 90 ("Conservative"), при текущей формуле почти недостижимо.
MIN_SIGNAL_SCORE_TO_PUBLISH = int(os.environ.get("MIN_SIGNAL_SCORE_TO_PUBLISH", "70"))

# Минимальное соотношение прибыль/риск (см. signal_parser.calc_risk_reward_ratio),
# ниже которого сигнал СТРУКТУРНО отбраковывается - независимо от score
# и от того, насколько "уверенно" выглядит сама стратегия. Базовое
# правило риск-менеджмента любого профессионального трейдера: сделка с
# R:R хуже этого порога математически убыточна в среднем даже при
# честном 50% win-rate, и никакая "уверенность" в сигнале это не
# компенсирует. По факту накопленной статистики (см. .env.example/
# config.py комментарий про BINANCE_FUTURES_MIN_SIGNAL_SCORE) именно
# MACD Crossover, у которой стоп и тейк оба привязаны к одному и тому
# же 20-свечному диапазону без учёта ТЕКУЩЕГО положения цены внутри
# него, регулярно давала сделки с R:R заметно хуже 1:1 - что и
# объясняет её отрицательный средний результат при неплохом win-rate
# (много мелких выигрышей, которые не перекрывают редкие крупные
# проигрыши). 1.2, а не ровно 1.0 - небольшой запас на комиссии/
# проскальзывание (см. D1, futures_executor._calc_slippage_pct),
# которые сами по себе слегка снижают реальный R:R относительно
# теоретического.
MIN_RISK_REWARD_RATIO = float(os.environ.get("MIN_RISK_REWARD_RATIO", "1.2"))

# Cooldown (в часах) на конкретный символ после закрытия реальной позиции
# по стопу (см. futures_position_monitor._determine_close_reason_and_cleanup,
# futures_signal_bridge.execute_signal) - если сигнал по этому же символу
# приходит раньше, чем прошло это время с последнего стоп-аута, он
# пропускается для РЕАЛЬНОГО исполнения (посты в Telegram/Binance Square
# не затрагиваются - см. queue_manager.mark_stopped_out). Идея: сразу
# после стоп-аута повышен статистический шанс, что цена продолжает
# "пилить" в районе того же уровня, а не даёт чистый новый сетап - см.
# роадмап фазы 2, пункт P1.1.
# Демо-фьючерсы: не торговать мелкие/тонкие монеты (ложные пробои и выбивания за минуты).
# Порог - суточный оборот в млн USDT из сигнала; 0 выключает фильтр.
FUTURES_MIN_QUOTE_VOLUME_M = float(os.environ.get("FUTURES_MIN_QUOTE_VOLUME_M", "40"))
FUTURES_SYMBOL_COOLDOWN_HOURS = float(os.environ.get("FUTURES_SYMBOL_COOLDOWN_HOURS", "4"))

# Сколько часов реальная futures-позиция может простоять открытой без
# срабатывания ни стопа, ни тейка, прежде чем futures_position_monitor
# принудительно закроет её по рынку (см. _close_timed_out_position,
# futures_executor.emergency_close_all) с close_reason "таймаут". Аналог
# OUTCOME_MAX_TRACK_HOURS выше, но для РЕАЛЬНЫХ денег, а не для трекинга
# статистики: без верхней границы позиция может зависнуть на недели в
# затяжном боковике далеко от обоих уровней, замораживая маржу и держа
# риск открытым куда дольше, чем предполагал исходный сетап сигнала.
# Значение по умолчанию совпадает с OUTCOME_MAX_TRACK_HOURS намеренно -
# тот же горизонт "сетап уже не тот же самый", что и для симуляций.
BINANCE_FUTURES_MAX_POSITION_AGE_HOURS = float(os.environ.get("BINANCE_FUTURES_MAX_POSITION_AGE_HOURS", "48"))

# Ручной денай-лист тикеров (без USDT, через запятую, например "PHB,FLOKI") -
# для монет, которые формально проходят фильтр по объёму (scanner.
# MIN_QUOTE_VOLUME_24H), но по своей природе слишком тонкие/волатильные и
# из-за этого непропорционально часто залетают в экстремальный RSI,
# вытесняя более качественные сетапы. Полностью убираются из сканирования
# в scanner._fetch_universe - сигналов по ним не будет вообще, а не
# просто с более низким приоритетом.
EXCLUDED_TICKERS = {
    t.strip().upper() for t in os.environ.get("EXCLUDED_TICKERS", "").split(",") if t.strip()
}

# За сколько минут до открытия окна публикации "валюта" (и пока оно уже
# открыто) бот переходит в "активный" режим: на каждом тике дёргает
# сканер и проверяет канал. До этого момента - тик почти ничего не
# делает (без сетевых запросов к Binance/Telegram), чтобы не плодить
# в очереди сигналы, которые устареют до публикации, и не жечь лимиты
# впустую. Сам тик всё равно вызывается с частотой из cron (workflow) -
# здесь регулируется не частота запуска job'ы, а то, сколько РАБОТЫ она
# делает внутри.
ACTIVE_WINDOW_LOOKAHEAD_MINUTES = float(os.environ.get("ACTIVE_WINDOW_LOOKAHEAD_MINUTES", "30"))
OPINION_INTERVAL_HOURS = float(os.environ.get("OPINION_INTERVAL_HOURS", "48"))
# Формат "Хот-тейк" - ТОЛЬКО Bluesky (см. hot_take_generator.py), поэтому
# интервал сознательно смещён от OPINION_INTERVAL_HOURS (48ч), чтобы эти
# два формата не выходили в одно и то же окно каждый раз.
HOT_TAKE_INTERVAL_HOURS = float(os.environ.get("HOT_TAKE_INTERVAL_HOURS", "60"))
# Формат "Мини-урок" - тоже ТОЛЬКО Bluesky, своё расписание, смещённое
# от HOT_TAKE_INTERVAL_HOURS (60ч) и OPINION_INTERVAL_HOURS (48ч).
MINI_LESSON_INTERVAL_HOURS = float(os.environ.get("MINI_LESSON_INTERVAL_HOURS", "84"))
# Формат "Вопрос аудитории" - тоже только Bluesky, раз в неделю
# Язык ТОЛЬКО для трёх шаблонных форматов Square (срез рынка, вопрос, горячая
# монета): "en" или "ru". Интерфейс Square у большинства читателей английский
# (русские посты им показываются машинным переводом) - "en" это эксперимент,
# вернуть русский можно секретом SQUARE_TEMPLATE_LANG=ru, без правок кода.
SQUARE_TEMPLATE_LANG = "ru" if (os.environ.get("SQUARE_TEMPLATE_LANG") or "en").strip().lower() == "ru" else "en"
# Формат "Срез рынка" - ТОЛЬКО Binance Square (см. market_digest.py): пост
# со списком лидеров роста/падения среди узнаваемых монет, в заданные часы
# по UTC (по умолчанию 06:00 и 17:00 UTC - утро и вечер в Европе).
MARKET_DIGEST_ENABLED = (os.environ.get("MARKET_DIGEST_ENABLED") or "true").strip().lower() in ("1", "true", "yes")
MARKET_DIGEST_HOURS_UTC = sorted({
    int(h) for h in (os.environ.get("MARKET_DIGEST_HOURS_UTC") or "7,13").split(",")
    if h.strip().isdigit() and 0 <= int(h) <= 23
}) or [6, 17]
# Строка "подпишись, чтобы получать срезы" в части постов-срезов (про собственный контент, не реклама).
SQUARE_FOLLOW_LINE_PROBABILITY = float(os.environ.get("SQUARE_FOLLOW_LINE_PROBABILITY") or "0.3")
# "Горячая монета" (market_digest.pick_hot_mover): пост при сильном движении.
HOT_MOVER_ENABLED = (os.environ.get("HOT_MOVER_ENABLED") or "true").strip().lower() in ("1", "true", "yes")
HOT_MOVER_MAX_PER_DAY = int(os.environ.get("HOT_MOVER_MAX_PER_DAY") or "4")
# Карточка-разбор ("Market story") монеты с самым аномальным объёмом: заменяет обычный горячий пост, когда есть подходящая монета.
# Стиль графиков идей: "" - прежний (золото/красный, рукописные пометки), "plain" - спокойный (зелёный/красный, без пометок).
CHART_STYLE = (os.environ.get("CHART_STYLE") or "").strip().lower()
STORY_CARD_ENABLED = (os.environ.get("STORY_CARD_ENABLED") or "true").strip().lower() in ("1", "true", "yes")
STORY_CARD_PROBE_MINUTES = float(os.environ.get("STORY_CARD_PROBE_MINUTES") or "30")
# Порог движения за 24ч для "горячей монеты" и сетапа (вход/стоп/цель).
HOT_MOVER_MIN_PCT = float(os.environ.get("HOT_MOVER_MIN_PCT") or "6")
# "Быстрое" движение: |изменение за ~час| >= этого порога -> пост, даже если за сутки ещё меньше HOT_MOVER_MIN_PCT.
HOT_FAST_PCT = float(os.environ.get("HOT_FAST_PCT") or "3")
# Срочный пост про скачок не должен ждать общего интервала между постами (MIN_SQUARE_POST_SPACING_MINUTES).
TELEGRAM_MOVER_POLL_MIN_GAP_HOURS = float(os.environ.get("TELEGRAM_MOVER_POLL_MIN_GAP_HOURS") or "24")
# Видео "Рынок за 15 секунд" (video_post.py): раз в сутки в окне VIDEO_HOUR_UTC .. +5 часов. Эксперимент: сравниваем просмотры с картинками.
VIDEO_ENABLED = (os.environ.get("VIDEO_ENABLED") or "true").strip().lower() in ("1", "true", "yes")
VIDEO_MIN_GAP_HOURS = float(os.environ.get("VIDEO_MIN_GAP_HOURS") or 44)   # одно видео (любого вида) раз в ~2 суток
VIDEO_HOUR_UTC = int(os.environ.get("VIDEO_HOUR_UTC") or "15")
VIDEO_MAP_HOUR_UTC = int(os.environ.get("VIDEO_MAP_HOUR_UTC") or "19")      # чётные сутки
VIDEO_REPLAY_HOUR_UTC = int(os.environ.get("VIDEO_REPLAY_HOUR_UTC") or "19")  # нечётные сутки
BRAND_ENABLED = (os.environ.get("BRAND_ENABLED") or "true").strip().lower() in ("1", "true", "yes")
FUNDING_RADAR_ENABLED = (os.environ.get("FUNDING_RADAR_ENABLED") or "true").strip().lower() in ("1", "true", "yes")
FUNDING_HOUR_UTC = int(os.environ.get("FUNDING_HOUR_UTC") or "9")
ANCHORS_ENABLED = (os.environ.get("ANCHORS_ENABLED") or "true").strip().lower() in ("1", "true", "yes")
TELEGRAM_BOT_ENABLED = (os.environ.get("TELEGRAM_BOT_ENABLED") or "true").strip().lower() in ("1", "true", "yes")
TELEGRAM_BOT_PROMO_PROBABILITY = float(os.environ.get("TELEGRAM_BOT_PROMO_PROBABILITY") or 0.3)
# Формат "Trade idea" (trade_idea.py): вход/стоп/цель с разным тоном. Доля горячих монет, оформляемых как идея (иначе - пост с уровнями),
# и вероятность, что RSI-алерт сопровождается идеей против движения.
TRADE_IDEA_SHARE = float(os.environ.get("TRADE_IDEA_SHARE") or 0.65)
RSI_IDEA_PROBABILITY = float(os.environ.get("RSI_IDEA_PROBABILITY") or 0.75)
RSI_ALERT_ENABLED = (os.environ.get("RSI_ALERT_ENABLED") or "true").strip().lower() in ("1", "true", "yes")
RSI_ALERT_MAX_PER_DAY = int(os.environ.get("RSI_ALERT_MAX_PER_DAY") or 3)
RSI_MIN_MOVE_PCT = float(os.environ.get("RSI_MIN_MOVE_PCT") or 3.0)     # кандидаты: |изменение за 24ч| не меньше
RSI_SCAN_MIN_GAP_SECONDS = float(os.environ.get("RSI_SCAN_MIN_GAP_SECONDS") or 240)

# Мгновенный RSI-алерт в Telegram (rsi_telegram.py): без случайной задержки кросспоста и вне слотов Square.
RSI_TG_ENABLED = (os.environ.get("RSI_TG_ENABLED") or "true").strip().lower() in ("1", "true", "yes")
RSI_TG_HIGH = float(os.environ.get("RSI_TG_HIGH") or 80)               # RSI(14) на 1ч не ниже: перекупленность
RSI_TG_LOW = float(os.environ.get("RSI_TG_LOW") or 20)                 # RSI(14) на 1ч не выше: перепроданность
RSI_TG_SIDES = {x.strip() for x in (os.environ.get("RSI_TG_SIDES") or "high").split(",") if x.strip()}   # "high", "low" или "high,low"
RSI_TG_MIN_MOVE_PCT = float(os.environ.get("RSI_TG_MIN_MOVE_PCT") or 3.0)        # кандидаты: |изменение за 24ч| не меньше
RSI_TG_MIN_VOLUME_USD = float(os.environ.get("RSI_TG_MIN_VOLUME_USD") or 30_000_000)
RSI_TG_MAX_PER_DAY = int(os.environ.get("RSI_TG_MAX_PER_DAY") or 20)
RSI_TG_COOLDOWN_HOURS = float(os.environ.get("RSI_TG_COOLDOWN_HOURS") or 6)     # одна монета не чаще, чем раз в N часов
RSI_TG_SCAN_GAP_SECONDS = float(os.environ.get("RSI_TG_SCAN_GAP_SECONDS") or 45)
RSI_TG_CANDIDATES = int(os.environ.get("RSI_TG_CANDIDATES") or 15)             # сколько монет проверять свечами за один проход
LEVEL_CHECK_ENABLED = (os.environ.get("LEVEL_CHECK_ENABLED") or "true").strip().lower() in ("1", "true", "yes")
LEVEL_CHECK_HOUR_UTC = int(os.environ.get("LEVEL_CHECK_HOUR_UTC") or "11")
HOT_MOVER_SPACING_MINUTES = float(os.environ.get("HOT_MOVER_SPACING_MINUTES") or "20")
MOVER_SETUPS_ENABLED = (os.environ.get("MOVER_SETUPS_ENABLED") or "true").strip().lower() in ("1", "true", "yes")
# Сигналы по корзине индекса (index_signal_scanner) и "Забрали профит!" строятся на тех
# же стратегиях, что и старый сканер (отрицательное ожидание) - по умолчанию выключены.
INDEX_SIGNALS_ENABLED = (os.environ.get("INDEX_SIGNALS_ENABLED") or "false").strip().lower() in ("1", "true", "yes")
WIN_CELEBRATIONS_ENABLED = (os.environ.get("WIN_CELEBRATIONS_ENABLED") or "false").strip().lower() in ("1", "true", "yes")
# Шуточный формат "А что если?" (русский, генерируется LLM) - выключен: профиль Square
# ведётся на одном языке (SQUARE_TEMPLATE_LANG, по умолчанию английский).
HYPOTHETICAL_ENABLED = (os.environ.get("HYPOTHETICAL_ENABLED") or "false").strip().lower() in ("1", "true", "yes")
# Старый сканер сигналов (15м: RSI/Bollinger, MACD, Donchian). Research sweep
# (3 периода, комиссия 0.2%) показал отрицательное ожидание у всех его
# стратегий, живая статистика бота то же самое - по умолчанию выключен.
# Вместе со сканером выключены ВСЕ форматы, построенные на его сигналах: публикация очереди
# сигналов, отчёт точности, разбор неудач и недельная статья (русские, про старые сигналы).
# Вернуть: секрет LEGACY_SCANNER_ENABLED=true.
LEGACY_SCANNER_ENABLED = (os.environ.get("LEGACY_SCANNER_ENABLED") or "false").strip().lower() in ("1", "true", "yes")
# "Пробой 20 дней" (trend_breakout.py): стратегия из research_v2, посты о входах
# и о ВСЕХ закрытых сделках (и плюсовых, и минусовых) с живым счётом.
TREND_BREAKOUT_ENABLED = (os.environ.get("TREND_BREAKOUT_ENABLED") or "true").strip().lower() in ("1", "true", "yes")
TREND_BREAKOUT_MAX_OPEN = int(os.environ.get("TREND_BREAKOUT_MAX_OPEN") or "8")
# Сводка "открытые идеи" (где стоп, подтянулся ли): не чаще раза в N часов после последнего поста про идеи.
TREND_BREAKOUT_UPDATE_HOURS = float(os.environ.get("TREND_BREAKOUT_UPDATE_HOURS") or "24")
# "Индекс страха и жадности" (event_posts.py): раз в сутки в этот час UTC.
FNG_ENABLED = (os.environ.get("FNG_ENABLED") or "true").strip().lower() in ("1", "true", "yes")
FNG_HOUR_UTC = int(os.environ.get("FNG_HOUR_UTC") or "9")
# "Анонсы Binance" (новые листинги): не чаще раза в N часов.
ANNOUNCEMENTS_ENABLED = (os.environ.get("ANNOUNCEMENTS_ENABLED") or "true").strip().lower() in ("1", "true", "yes")
ANNOUNCEMENTS_MIN_INTERVAL_HOURS = float(os.environ.get("ANNOUNCEMENTS_MIN_INTERVAL_HOURS") or "2")
# Быстрая полоса (main.fast_lane): сколько секунд держать запуск после тика и как часто опрашивать срочное.
FAST_LANE_SECONDS = float(os.environ.get("FAST_LANE_SECONDS") or "420")
FAST_LANE_INTERVAL_SECONDS = float(os.environ.get("FAST_LANE_INTERVAL_SECONDS") or "45")
# Вопрос аудитории на Square (см. square_question.py), раз в N часов.
SQUARE_QUESTION_ENABLED = (os.environ.get("SQUARE_QUESTION_ENABLED") or "true").strip().lower() in ("1", "true", "yes")
SQUARE_QUESTION_INTERVAL_HOURS = float(os.environ.get("SQUARE_QUESTION_INTERVAL_HOURS") or "30")
# Если бот "проспал" слот дольше этого числа часов - пропускаем его.
MARKET_DIGEST_MAX_LATE_HOURS = float(os.environ.get("MARKET_DIGEST_MAX_LATE_HOURS") or "4")
AUDIENCE_QUESTION_INTERVAL_HOURS = float(os.environ.get("AUDIENCE_QUESTION_INTERVAL_HOURS", "168"))
ARTICLE_INTERVAL_HOURS = float(os.environ.get("ARTICLE_INTERVAL_HOURS", "168"))
# --- Новостной формат "мнение по новости" (см. news_opinion_generator.py) ---
# Публичный Telegram-канал, чей t.me/s/<канал> превью-страница читается
# без какого-либо аккаунта. @forklog - независимое крипто-медиа.
NEWS_SOURCE_CHANNEL = os.environ.get("NEWS_SOURCE_CHANNEL", "forklog")
NEWS_TAKE_ENABLED = os.environ.get("NEWS_TAKE_ENABLED", "false").lower() == "true"

POLL_INTERVAL_SECONDS = int(os.environ.get("POLL_INTERVAL_SECONDS", "60"))

# --- Treasury Index (собственный инфраструктурный индекс, см. treasury_index.py) ---
# TREASURY_INTERVAL_HOURS - как часто публикуем пост.
# TREASURY_PERIOD_HOURS - теперь только ЗАПАСНОЕ значение окна расчёта
# (если истории замеров ещё нет). Реальное окно каждого поста - время с
# прошлого замера (см. treasury_generator.resolve_period_hours): иначе
# кумулятивное "с запуска" не покрывало бы время между постами (раньше
# окно было 12ч при постах раз в 24ч - половина времени терялась).
TREASURY_PERIOD_HOURS = float(os.environ.get("TREASURY_PERIOD_HOURS", "72"))
# Было 12 (дважды в день) - слишком часто для "среза" индекса, снижает
# ценность каждого отдельного поста. Раз в сутки.
TREASURY_INTERVAL_HOURS = float(os.environ.get("TREASURY_INTERVAL_HOURS", "72"))
TREASURY_JITTER_HOURS = float(os.environ.get("TREASURY_JITTER_HOURS", "1"))

# Сколько часов сигнал/картинка может пролежать в очереди публикации,
# прежде чем считается устаревшим и удаляется без публикации - RSI
# сигнал часовой давности уже мог выйти из зоны перекупленности/
# перепроданности, публиковать его как "свежий" было бы нечестно.
SIGNAL_MAX_AGE_HOURS = float(os.environ.get("SIGNAL_MAX_AGE_HOURS", "1"))

# --- Трекинг результатов опубликованных сигналов (outcome_tracker.py) ---
# Сколько часов после публикации мы ждём, пока цена дойдёт до тейка или
# стопа, прежде чем закрыть сигнал как "timeout" (ни то ни другое не
# случилось) и всё равно засчитать его в статистику по факту цены на
# момент таймаута. Без верхней границы часть сигналов зависала бы в
# open_outcomes навечно и никогда не попадала бы в win-rate.
OUTCOME_MAX_TRACK_HOURS = float(os.environ.get("OUTCOME_MAX_TRACK_HOURS", "48"))

# --- Алертинг владельцу в личку Telegram (alerting.py) ---
# Если currency-формат не публиковался дольше этого числа часов - это,
# скорее всего, не "просто нет хороших сигналов" (такое штатно бывает
# часами), а признак реальной поломки (протух API-ключ, упал источник
# сигналов, перестал запускаться workflow) - шлём алерт. Одно и то же
# предупреждение не дублируется чаще, чем раз в DEAD_MANS_SWITCH_HOURS
# (см. alerting.send_owner_alert).
DEAD_MANS_SWITCH_HOURS = float(os.environ.get("DEAD_MANS_SWITCH_HOURS", "24"))
# Ежедневный дайджест владельцу (см. ops_digest.py) - привязан к
# КОНКРЕТНОМУ часу UTC (см. OPS_DIGEST_HOUR_UTC ниже), не к плавающему
# интервалу от последнего запуска - раньше был именно троттлинг-порог
# "не чаще раза в ЭТО число часов" без привязки к времени суток, из-за
# чего момент отправки постепенно "дрейфовал" на произвольное время
# дня. Теперь OPS_DIGEST_HOUR_UTC решает, В КАКОЙ час отправлять
# (под конец дня), а это число часов - подстраховка от дубля: воркфлоу
# гоняется каждые ~10 минут (см. .github/workflows/bot.yml), значит
# внутри целевого часа UTC этот шаг попытается сработать до 6 раз -
# троттлинг гарантирует, что реально уйдёт только первая попытка.
OPS_DIGEST_MIN_REPEAT_HOURS = float(os.environ.get("OPS_DIGEST_MIN_REPEAT_HOURS", "20"))
# Час UTC, начиная с которого дайджест считается "под конец дня" (см.
# ops_digest._is_end_of_day_window) - используется как ">= этого часа",
# а не "== этому часу ровно", чтобы задержка запуска воркфлоу (GitHub
# Actions не гарантирует cron минута-в-минуту) не пропустила окно
# целиком. 23 = последний час UTC-суток.
OPS_DIGEST_HOUR_UTC = int(os.environ.get("OPS_DIGEST_HOUR_UTC", "23"))

# --- Еженедельный отчёт точности сигналов (accuracy_report_generator.py) ---
# Отдельный формат от currency/opinion/treasury/article - публикует
# статистику из outcome_tracker (win-rate, средний % результата) раз в
# ACCURACY_REPORT_INTERVAL_HOURS. Числа считаются кодом (см. treasury -
# та же идея), LLM только пишет хук поверх готовых цифр.
ACCURACY_REPORT_INTERVAL_HOURS = float(os.environ.get("ACCURACY_REPORT_INTERVAL_HOURS", "168"))
ACCURACY_REPORT_JITTER_HOURS = float(os.environ.get("ACCURACY_REPORT_JITTER_HOURS", "6"))
# Если за период закрылось меньше сигналов - пропускаем публикацию (не
# позориться отчётом "n=1, win-rate 0% или 100%" - статистически бессмысленно).
ACCURACY_REPORT_MIN_CLOSED_SIGNALS = int(os.environ.get("ACCURACY_REPORT_MIN_CLOSED_SIGNALS", "5"))

# --- Разбор неудачных сигналов (loss_review_generator.py, Фаза 4) ---
# Интервал и окно поиска специально близки друг к другу (4 дня / 4.5
# дня), чтобы соседние отчёты почти не пересекались одними и теми же
# сделками. MIN_LOSSES=1 - публикуем, если провал был хоть один: теперь
# у каждого случая есть реальные цифры для анализа (MFE - насколько
# цена всё-таки прошла в сторону тейка, и время до срабатывания стопа -
# см. outcome_tracker._mfe_pct), так что даже один случай даёт
# содержательный пост, а не просто "статистика по 1 сделке".
LOSS_REVIEW_INTERVAL_HOURS = float(os.environ.get("LOSS_REVIEW_INTERVAL_HOURS", "96"))
LOSS_REVIEW_JITTER_HOURS = float(os.environ.get("LOSS_REVIEW_JITTER_HOURS", "6"))
LOSS_REVIEW_LOOKBACK_DAYS = float(os.environ.get("LOSS_REVIEW_LOOKBACK_DAYS", "4.5"))
LOSS_REVIEW_MIN_LOSSES = int(os.environ.get("LOSS_REVIEW_MIN_LOSSES", "1"))

# Случайный разброс окна публикации (+/-), чтобы интервалы не были
# идеально механическими. Не меняет МИНИМАЛЬНЫЙ интервал в среднем -
# просто сдвигает конкретное окно туда-сюда на случайную величину.
CURRENCY_JITTER_MINUTES = float(os.environ.get("CURRENCY_JITTER_MINUTES", "20"))
OPINION_JITTER_HOURS = float(os.environ.get("OPINION_JITTER_HOURS", "4"))
HOT_TAKE_JITTER_HOURS = float(os.environ.get("HOT_TAKE_JITTER_HOURS", "6"))
MINI_LESSON_JITTER_HOURS = float(os.environ.get("MINI_LESSON_JITTER_HOURS", "8"))
AUDIENCE_QUESTION_JITTER_HOURS = float(os.environ.get("AUDIENCE_QUESTION_JITTER_HOURS", "12"))

# --- Формат "Экстренный" (Bluesky) - см. volatility_alert.py ---
# Порог движения $BTC за окно ниже, при превышении которого считаем это
# "рыночным скачком волатильности", достойным отдельного поста.
VOLATILITY_ALERT_THRESHOLD_PCT = float(os.environ.get("VOLATILITY_ALERT_THRESHOLD_PCT", "4.0"))
VOLATILITY_ALERT_WINDOW_HOURS = int(os.environ.get("VOLATILITY_ALERT_WINDOW_HOURS", "3"))
# Проверяется КАЖДЫЙ тик (не по расписанию, как остальные форматы) -
# кулдаун нужен, чтобы не постить про одно и то же движение рынка
# повторно, пока оно ещё не улеглось ниже порога.
EMERGENCY_COOLDOWN_HOURS = float(os.environ.get("EMERGENCY_COOLDOWN_HOURS", "6"))

# --- Формат "Глоссарий" (Telegram, Этап 2) - см. telegram_glossary.py ---
# Публикуется ТОЛЬКО в Telegram, последовательно (не случайно) - раз в
# несколько дней, чтобы серия ощущалась как регулярная рубрика, а не
# спам и не раз в месяц (когда прогресс забывается).
TELEGRAM_GLOSSARY_INTERVAL_HOURS = float(os.environ.get("TELEGRAM_GLOSSARY_INTERVAL_HOURS", "96"))
TELEGRAM_GLOSSARY_JITTER_HOURS = float(os.environ.get("TELEGRAM_GLOSSARY_JITTER_HOURS", "8"))

# --- Формат "Опросы/AMA" (Telegram, Этап 3) - см. telegram_engagement.py ---
TELEGRAM_POLL_INTERVAL_HOURS = float(os.environ.get("TELEGRAM_POLL_INTERVAL_HOURS", "120"))
TELEGRAM_POLL_JITTER_HOURS = float(os.environ.get("TELEGRAM_POLL_JITTER_HOURS", "10"))
# Было 240 (раз в 10 дней) - слишком редко для формата, который держит
# вовлечённость аудитории. Раз в 2 дня.
TELEGRAM_AMA_INTERVAL_HOURS = float(os.environ.get("TELEGRAM_AMA_INTERVAL_HOURS", "48"))
TELEGRAM_AMA_JITTER_HOURS = float(os.environ.get("TELEGRAM_AMA_JITTER_HOURS", "12"))

# --- Формат "Предложения по ребалансировке" (Telegram, Этап 4, A) ---
# Раз в ~месяц - редкий, глубокий разбор, не ежедневная рубрика. Бот
# только предлагает кандидатов на пересмотр (см. rebalance_advisor.py),
# решение о фактическом изменении BASKET в treasury_index.py принимает
# человек.
REBALANCE_REVIEW_INTERVAL_HOURS = float(os.environ.get("REBALANCE_REVIEW_INTERVAL_HOURS", "720"))
REBALANCE_REVIEW_JITTER_HOURS = float(os.environ.get("REBALANCE_REVIEW_JITTER_HOURS", "24"))

# Диаграмма состава корзины (treasury_composition_chart.py) - появляется
# не на каждый пост Treasury Index, а раз в N постов (14 постов при
# цикле в 12ч ~= раз в неделю) - состав статичен между ребалансировками,
# показывать его каждый раз избыточно.
TREASURY_COMPOSITION_INTERVAL_POSTS = int(os.environ.get("TREASURY_COMPOSITION_INTERVAL_POSTS", "14"))
ARTICLE_JITTER_HOURS = float(os.environ.get("ARTICLE_JITTER_HOURS", "12"))

# Профиль аккаунта: "" - основной (Vektor Daily), "b" - второй (свой файл состояния, своя тема, не повторяет монеты основного).
PROFILE = (os.environ.get("BOT_PROFILE") or "").strip().lower()
DB_PATH = BASE_DIR / ("bot_state_b.db" if PROFILE == "b" else "bot_state.db")
PEER_DB_PATH = BASE_DIR / ("bot_state.db" if PROFILE == "b" else "bot_state_b.db")
THEME = (os.environ.get("BOT_THEME") or ("forest" if PROFILE == "b" else "")).strip().lower()
PEER_SPACING_MINUTES = float(os.environ.get("PEER_SPACING_MINUTES") or 25)      # пауза между постами двух аккаунтов
LOG_PATH = BASE_DIR / "bot.log"

# --- Сигналы по монетам Treasury Index (index_signal_scanner.py) ---
# Тот же RSI/Bollinger сканер, что и scanner.py, но вселенная - только
# 15 монет индекса, не весь рынок. Идея: подписчикам, которые следят
# именно за этой корзиной, ценнее знать "SOL сейчас перепродан, удобная
# точка для докупки в рамках индекса", чем узнавать об этом только
# постфактум в еженедельной сводке Treasury Index.
INDEX_SIGNAL_INTERVAL_HOURS = float(os.environ.get("INDEX_SIGNAL_INTERVAL_HOURS", "8"))
INDEX_SIGNAL_JITTER_HOURS = float(os.environ.get("INDEX_SIGNAL_JITTER_HOURS", "2"))
# Порог публикации ниже, чем MIN_SIGNAL_SCORE_TO_PUBLISH у общего сканера -
# вселенная маленькая (15 монет), сигналов и так немного, задирать порог
# как для рынка в 150 пар означало бы почти никогда не публиковать.
MIN_INDEX_SIGNAL_SCORE_TO_PUBLISH = int(os.environ.get("MIN_INDEX_SIGNAL_SCORE_TO_PUBLISH", "55"))
INDEX_SIGNAL_ALERT_COOLDOWN_HOURS = float(os.environ.get("INDEX_SIGNAL_ALERT_COOLDOWN_HOURS", "12"))
INDEX_SIGNAL_MAX_AGE_HOURS = float(os.environ.get("INDEX_SIGNAL_MAX_AGE_HOURS", "2"))

# --- Futures-исполнение (testnet-первым делом, см. futures_client.py/
# futures_executor.py) - ЭТО НЕ ГЕНЕРАЦИЯ ПОСТОВ, а реальное управление
# позициями (пусть пока и на учебном счёте). Ключи ОБЯЗАНЫ иметь права
# ТОЛЬКО на торговлю (никогда не вывод средств) и никогда не должны
# попадать в git/логи - только через переменные окружения/GitHub Secrets.
#
# BINANCE_FUTURES_USE_TESTNET по умолчанию True - ОСОЗНАННЫЙ выбор:
# переключение на реальные деньги требует явно выставить
# BINANCE_FUTURES_USE_TESTNET=false, а не происходит само по себе из-за
# забытой/дефолтной переменной окружения.
BINANCE_FUTURES_API_KEY = os.environ.get("BINANCE_FUTURES_API_KEY", "")
BINANCE_FUTURES_API_SECRET = os.environ.get("BINANCE_FUTURES_API_SECRET", "")
BINANCE_FUTURES_USE_TESTNET = os.environ.get("BINANCE_FUTURES_USE_TESTNET", "true").strip().lower() != "false"
BINANCE_FUTURES_RECV_WINDOW_MS = int(os.environ.get("BINANCE_FUTURES_RECV_WINDOW_MS", "5000"))

# Риск-менеджмент по умолчанию - консервативные значения, которые
# ПОЛЬЗОВАТЕЛЬ должен осознанно увеличивать, а не наоборот.
BINANCE_FUTURES_DEFAULT_LEVERAGE = int(os.environ.get("BINANCE_FUTURES_DEFAULT_LEVERAGE", "3"))
# % от баланса, которым рискуем на ОДНУ сделку (не размер позиции целиком,
# а именно риск = сколько потеряем, если сработает стоп) - см.
# futures_executor.calc_position_size.
BINANCE_FUTURES_RISK_PCT_PER_TRADE = float(os.environ.get("BINANCE_FUTURES_RISK_PCT_PER_TRADE", "1.0"))

# --- Предохранители риска ПОВЕРХ отдельной сделки (см. risk_guard.py) ---
# BINANCE_FUTURES_RISK_PCT_PER_TRADE выше ограничивает риск ОДНОЙ
# сделки - но ничто не мешает открыть сколько угодно таких (по
# отдельности правильно посчитанных) позиций подряд. Эти три лимита -
# про СУММАРНУЮ картину. risk_guard.check_new_position_allowed
# вызывается futures_executor.open_protected_position ПЕРВЫМ делом, до
# единого API-вызова на биржу - именно это делает автоматический вход
# по сигналу (без ручного подтверждения на каждую сделку) безопасным.
#
# Максимум ОДНОВРЕМЕННО открытых позиций (across всех символов) - сверх
# него новая позиция не откроется, пока одна из текущих не закроется
# (это НЕ взводит kill switch ниже - самоустраняется само).
BINANCE_FUTURES_MAX_OPEN_POSITIONS = int(os.environ.get("BINANCE_FUTURES_MAX_OPEN_POSITIONS", "3"))
# Дневной лимит убытка в % от баланса на начало UTC-дня (фиксируется
# при первой проверке за день - см. risk_guard._daily_loss_pct). При
# достижении risk_guard ВЗВОДИТ kill switch - блокирует ВСЕ новые
# позиции, пока кто-то осознанно не снимет его (risk_guard_cli.py
# reset). Специально НЕ снимается сам по себе на следующий день.
BINANCE_FUTURES_MAX_DAILY_LOSS_PCT = float(os.environ.get("BINANCE_FUTURES_MAX_DAILY_LOSS_PCT", "5.0"))
# Сколько убыточных сделок ПОДРЯД (по факту закрытия на бирже - см.
# risk_guard._consecutive_losses) взводят kill switch так же, как
# дневной лимит выше.
BINANCE_FUTURES_MAX_CONSECUTIVE_LOSSES = int(os.environ.get("BINANCE_FUTURES_MAX_CONSECUTIVE_LOSSES", "3"))
# Мягкая ступень ПЕРЕД жёстким kill switch (см. risk_guard.py) - начиная
# с этого числа убытков подряд (но ДО достижения MAX_CONSECUTIVE_LOSSES,
# когда торговля просто остановится целиком) размер новых позиций
# домножается на BINANCE_FUTURES_SOFT_DERISK_MULTIPLIER. По умолчанию
# 2 и 0.5 - т.е. после 2 убытков подряд следующая сделка рискует не 1%,
# а 0.5% от баланса. Это снижает урон ДО того, как сработает жёсткий
# стоп, вместо того чтобы идти на полном риске до самого последнего
# момента. Должно быть < MAX_CONSECUTIVE_LOSSES, иначе бессмысленно
# (see risk_guard.get_risk_multiplier).
BINANCE_FUTURES_SOFT_DERISK_AFTER_LOSSES = int(os.environ.get("BINANCE_FUTURES_SOFT_DERISK_AFTER_LOSSES", "2"))
BINANCE_FUTURES_SOFT_DERISK_MULTIPLIER = float(os.environ.get("BINANCE_FUTURES_SOFT_DERISK_MULTIPLIER", "0.5"))

# Порог НЕВЫГОДНОЙ ставки фандинга (см. futures_signal_bridge.py) -
# доля, а не проценты (0.001 = 0.1% за 8ч интервал). Обычная ставка на
# Binance Futures обычно в пределах ±0.01%, выше 0.1% - уже признак
# сильного перекоса рынка в одну сторону. Если фандинг движется ПРОТИВ
# направления сигнала (лонг при высоком положительном фандинге, шорт
# при сильно отрицательном) сильнее этого порога - сигнал пропускается:
# стоимость удержания позиции может съесть значимую часть ожидаемой
# прибыли ещё до того, как сработает тейк/стоп. Проверка не блокирует
# сделки ПО направлению фандинга (лонг при отрицательном, шорт при
# положительном) - там фандинг наоборот платит нам.
BINANCE_FUTURES_MAX_UNFAVORABLE_FUNDING_RATE = float(
    os.environ.get("BINANCE_FUTURES_MAX_UNFAVORABLE_FUNDING_RATE", "0.001")
)

# Через сколько часов после срабатывания kill switch (дневной лимит
# убытка или серия убытков подряд, см. risk_guard.py) бот САМ его
# снимает - без участия человека. 0 (по умолчанию) = автосброс ВЫКЛЮЧЕН,
# нужен осознанный python3 risk_guard_cli.py reset, как и раньше - это
# сознательно КОНСЕРВАТИВНЫЙ дефолт (см. docstring risk_guard.py) - если
# включаете, выбирайте значение, при котором вы действительно готовы
# доверить боту решение "продолжать торговать" без вашего участия.
# При срабатывании автосброса старая серия убытков перестаёт
# учитываться (см. queue_manager.clear_kill_switch) - отсчёт начинается
# заново, а не "снял флаг, но тут же взвёл обратно на той же причине".
BINANCE_FUTURES_KILL_SWITCH_AUTO_RESET_HOURS = float(
    os.environ.get("BINANCE_FUTURES_KILL_SWITCH_AUTO_RESET_HOURS", "0")
)

# --- Частичный профит + перевод в безубыток + трейлинг-стоп (см.
# futures_position_monitor.py, докстринг про "A1" в плане развития) ---
# Сейчас: фиксированные SL/TP из уровней сигнала, ничего не меняется
# после входа до самого закрытия. Здесь - управление сделкой ПОСЛЕ
# входа: когда цена проходит BINANCE_FUTURES_PARTIAL_TP_TRIGGER_FRACTION
# пути от входа до тейка сигнала, часть позиции фиксируется по рынку, а
# стоп на остаток переводится в безубыток и дальше ведётся уже не
# фиксированным тейком, а трейлинг-стопом - чтобы поймать более крупное
# движение, если оно продолжится, вместо того чтобы просто ждать, дойдёт
# ли цена до исходного тейка целиком или развернётся обратно к стопу.
BINANCE_FUTURES_PARTIAL_TP_ENABLED = os.environ.get("BINANCE_FUTURES_PARTIAL_TP_ENABLED", "true").strip().lower() != "false"
# Доля пути от входа до тейка (0..1), при прохождении которой срабатывает
# частичный профит - 0.5 по умолчанию = ровно половина пути.
BINANCE_FUTURES_PARTIAL_TP_TRIGGER_FRACTION = float(os.environ.get("BINANCE_FUTURES_PARTIAL_TP_TRIGGER_FRACTION", "0.5"))
# Какая доля ПОЗИЦИИ (0..1) закрывается по рынку при срабатывании
# триггера выше - остаток ведётся трейлинг-стопом (см.
# BINANCE_FUTURES_TRAILING_CALLBACK_PCT ниже).
BINANCE_FUTURES_PARTIAL_TP_CLOSE_FRACTION = float(os.environ.get("BINANCE_FUTURES_PARTIAL_TP_CLOSE_FRACTION", "0.5"))
# Callback rate (в %) трейлинг-стопа, который ведёт остаток позиции
# после частичного профита - см. FuturesClient.place_trailing_stop_market.
# Binance допускает диапазон 0.1-5.0 для USD-M фьючерсов.
BINANCE_FUTURES_TRAILING_CALLBACK_PCT = float(os.environ.get("BINANCE_FUTURES_TRAILING_CALLBACK_PCT", "1.0"))

# --- A4: лимит на позиции в ОДНУ СТОРОНУ одновременно (см. risk_guard.py,
# докстринг модуля пункт 2) - защита от того, что max_open_positions сам
# по себе не мешает набрать, например, лонг по BTC+ETH+SOL одновременно:
# формально 3 разных слота, а по факту одна большая ставка на рынок
# вверх, а не независимая диверсификация. None = проверка выключена.
# Дефолт 2 при max_open_positions=3 - можно 2 лонга + 1 шорт (или
# наоборот), но не 3 в одну сторону.
_max_same_dir_env = os.environ.get("BINANCE_FUTURES_MAX_SAME_DIRECTION_POSITIONS", "2").strip()
BINANCE_FUTURES_MAX_SAME_DIRECTION_POSITIONS = int(_max_same_dir_env) if _max_same_dir_env else None

# --- P3.7: лимит экспозиции по КОРРЕЛЯЦИИ/БЕТА к BTC (см. risk_guard.
# _beta_weighted_exposure), не по простому счёту позиций из A4 выше -
# A4 сам по себе не различает "2 лонга по низко-коррелированным
# монетам" и "2 лонга по монетам, которые почти всегда двигаются как
# BTC" - во втором случае это статистически куда ближе к ОДНОЙ большой
# ставке, чем ко второму независимому лонгу, даже если формально это
# два разных слота из A4. Здесь вместо счёта позиций суммируется их
# БЕТА к BTC (см. risk_guard._calc_beta) - высоко-бетовая монета
# "весит" в лимите больше, чем низко-бетовая.
#
# None = проверка выключена (как и у A4 - opt-in, не ломает старое
# поведение по умолчанию). НЕ включено по умолчанию (в отличие от A4) -
# это НОВЫЙ, менее обкатанный механизм, отдельная сознательная
# настройка, а не автоматическая замена A4 (оба лимита могут работать
# одновременно - они проверяют разные вещи и не исключают друг друга).
BINANCE_FUTURES_MAX_BETA_EXPOSURE = (
    float(os.environ["BINANCE_FUTURES_MAX_BETA_EXPOSURE"])
    if os.environ.get("BINANCE_FUTURES_MAX_BETA_EXPOSURE", "").strip()
    else None
)
# Сколько дней дневных свечей использовать для расчёта беты (ковариация
# дневных лог-доходностей монеты и BTC, делённая на дисперсию доходностей
# BTC - тот же класс расчёта, что в любом финансовом учебнике для беты
# акции к индексу, только индекс здесь один - BTCUSDT).
SYMBOL_BETA_LOOKBACK_DAYS = int(os.environ.get("SYMBOL_BETA_LOOKBACK_DAYS", "30"))
# Бета не пересчитывается на КАЖДУЮ попытку открыть позицию (лишний
# сетевой запрос на каждый вызов check_new_position_allowed, а бета
# монеты не меняется от часа к часу) - кэшируется персистентно (см.
# queue_manager.get/set_cached_symbol_beta) на это число часов.
SYMBOL_BETA_CACHE_TTL_HOURS = float(os.environ.get("SYMBOL_BETA_CACHE_TTL_HOURS", "24"))

# --- A5: вето по funding rate перед входом в перпетуалку (см.
# futures_signal_bridge._funding_rate_veto) - если funding rate сильно
# ПРОТИВ направления сделки (лонг платит при высоком положительном
# funding, шорт платит при сильно отрицательном), вход обходится
# заметно дороже, чем показывает score сигнала. Приоритет ниже A1-A3
# (см. роадмап) - эффект на масштабе этого бота, скорее всего, небольшой,
# поэтому порог намеренно консервативный (ветирует только ЗАМЕТНЫЙ
# встречный funding, не любое ненулевое значение - funding почти всегда
# хоть немного ненулевой).
BINANCE_FUTURES_FUNDING_RATE_VETO_ENABLED = os.environ.get("BINANCE_FUTURES_FUNDING_RATE_VETO_ENABLED", "true").strip().lower() != "false"
# 0.0005 = 0.05% за 8ч (типичный "нормальный" funding редко превышает
# ~0.01-0.02% за 8ч - 0.05% уже заметно повышенный, характерный для
# перегретого рынка в одну сторону).
BINANCE_FUTURES_FUNDING_RATE_VETO_THRESHOLD = float(os.environ.get("BINANCE_FUTURES_FUNDING_RATE_VETO_THRESHOLD", "0.0005"))

# --- A2: ATR вместо фиксированного % отступа для стопа (см. роадмап) ---
# Сейчас (по умолчанию, USE_ATR_STOPS=false): invalidation (стоп) в
# scanner._build_signal/strategies.build_macd_signal/build_breakout_signal
# считается как "ближайший локальный экстремум (recent_high/recent_low
# за 20 свечей, либо уровень пробитого канала) + ОДИН И ТОТ ЖЕ фиксированный
# % буфер на все монеты сразу (0.3-0.5%)". Проблема: одна из самых частых
# причин, по которой стопы бьются "на шуме" - фиксированный % не
# учитывает, что у BTC и у мелкой альты совершенно разная нормальная
# внутридневная волатильность.
#
# Когда USE_ATR_STOPS=true: тот же локальный экстремум/уровень + буфер
# = ATR_STOP_MULTIPLIER * ATR(ATR_PERIOD) (см. strategies.calc_atr) -
# стоп становится шире на волатильных монетах и уже на спокойных, вместо
# одного процента на всех. Если ATR посчитать не удалось (свечей мало,
# см. calc_atr) - тихо используется СТАРАЯ формула с фиксированным % как
# запасной вариант, а не ошибка/пропуск сигнала.
#
# ПО УМОЛЧАНИЮ ВЫКЛЮЧЕНО (в отличие от A4/A5) - в отличие от них, это
# изменение самой формулы стопа для уже работающих стратегий, а не
# дополнительный независимый слой поверх. Роадмап явно требует бэктеста
# до/после, прежде чем включать на реальных деньгах (см. backtest.py
# --use-atr-stops) - не переключайте на true, не сравнив хотя бы
# aggregate_report до и после на одних и тех же исторических данных.
USE_ATR_STOPS = os.environ.get("USE_ATR_STOPS", "false").strip().lower() == "true"
ATR_PERIOD = int(os.environ.get("ATR_PERIOD", "14"))
ATR_STOP_MULTIPLIER = float(os.environ.get("ATR_STOP_MULTIPLIER", "1.5"))

# --- P3.8: ATR вместо фиксированного "измеренного движения" для цели
# (target) в strategies.build_macd_signal/build_breakout_signal ---
# Сейчас (по умолчанию, USE_ATR_TARGETS=false): target считается по
# СТРУКТУРЕ - для MACD Crossover это ближайший локальный экстремум
# последних 20 свечей (recent_high/recent_low), для Donchian Breakout -
# классическое "измеренное движение" (высота пробитого канала,
# отложенная от уровня пробоя). Проблема та же, что была у фиксированного
# % для стопа (см. A2 выше): структура канала/экстремума формировалась
# в КАКОМ-ТО прошлом режиме волатильности, который может уже не иметь
# отношения к текущему - на резко успокоившемся рынке измеренное
# движение может оказаться нереалистично широким относительно того, что
# цена пройдёт за разумное время, а на резко разогнавшемся - наоборот,
# заниженным относительно текущего потенциала хода.
#
# Когда USE_ATR_TARGETS=true: target = entry ± ATR_TARGET_MULTIPLIER *
# ATR(ATR_PERIOD) (см. strategies._atr_target, calc_atr) - от ТЕКУЩЕЙ
# цены входа, а не от структурного уровня. Если ATR посчитать не
# удалось (свечей мало) - тихо используется СТАРАЯ формула (экстремум/
# измеренное движение) как запасной вариант, тот же принцип отката, что
# и у A2. НЕ проверяет R:R сама - это по-прежнему делает downstream-
# фильтр scanner.MIN_RISK_REWARD_RATIO, который отсеет сигнал, если
# получившийся target даёт R:R хуже порога, независимо от того, как
# именно target был посчитан.
#
# ATR_TARGET_MULTIPLIER=3.0 при дефолтном ATR_STOP_MULTIPLIER=1.5 (A2
# выше) даёт R:R около 1:2.0 даже когда ОБА флага включены одновременно -
# с запасом выше MIN_RISK_REWARD_RATIO=1.2 по умолчанию. Множители
# независимы (можно включить только один из двух флагов) - это
# сознательный выбор дефолта на случай, если включены оба сразу, а не
# жёсткая связь между ними.
#
# ПО УМОЛЧАНИЮ ВЫКЛЮЧЕНО, как и A2 - меняет саму формулу цели для уже
# работающих стратегий. Роадмап требует бэктеста до/после, прежде чем
# включать на реальных деньгах (см. backtest.py --use-atr-targets) - не
# переключайте на true, не сравнив хотя бы aggregate_report до и после
# на одних и тех же исторических данных.
USE_ATR_TARGETS = os.environ.get("USE_ATR_TARGETS", "false").strip().lower() == "true"
ATR_TARGET_MULTIPLIER = float(os.environ.get("ATR_TARGET_MULTIPLIER", "3.0"))

# --- P2.5: фильтр по перцентилю ATR (strategies.calc_atr_series,
# scanner._atr_percentile_exceeded) ---
# Если текущий ATR монеты (волатильность) находится выше этого
# перцентиля относительно её собственных ДНЕВНЫХ ATR за последние
# ATR_PERCENTILE_LOOKBACK_DAYS дней - сигнал по ней отсеивается ДО
# постановки в очередь: аномально высокая для КОНКРЕТНОЙ монеты
# волатильность (в моменте) делает и стопы, и тейки менее
# предсказуемыми - слиппедж и вероятность "стоп-охоты" выше, чем
# предполагает обычная логика сигнала, рассчитанная на её же обычный
# режим волатильности. Перцентиль СВОЙ для каждой монеты (не общий
# порог по всем парам сразу) - у BTC и у мелкой альты совершенно разный
# нормальный уровень ATR, единая абсолютная планка не имела бы смысла.
#
# Именно ДНЕВНЫЕ свечи, а не те же 15m, на которых строятся сами
# сигналы: чтобы получить 30-дневную историю на 15m, пришлось бы тянуть
# ~2900 дополнительных свечей на КАЖДУЮ монету при каждом тике сканера -
# непропорционально дорого по API-лимитам ради, по сути, макро-фильтра
# волатильности. Дневных данных для этой цели достаточно.
ATR_PERCENTILE_LOOKBACK_DAYS = int(os.environ.get("ATR_PERCENTILE_LOOKBACK_DAYS", "30"))
ATR_PERCENTILE_THRESHOLD = float(os.environ.get("ATR_PERCENTILE_THRESHOLD", "95"))

# --- P2.6: бонус к score за конфлюенцию НЕСКОЛЬКИХ СТРАТЕГИЙ (scanner.
# _apply_strategy_confluence_bonus) ---
# Намеренно НЕ "confluence" без уточнения - это слово уже занято
# multi_timeframe.evaluate_confluence, где речь о согласии СТАРШИХ
# ТАЙМФРЕЙМОВ ОДНОЙ и той же стратегии. Здесь другая ось: согласие
# НЕСКОЛЬКИХ РАЗНЫХ стратегий (RSI/Bollinger, MACD Crossover, Donchian
# Breakout и т.п. - см. strategies.ADDITIONAL_STRATEGIES) на ОДНОМ и
# том же таймфрейме и тике сканера по одному и тому же символу и
# направлению. Два независимых сигнала о том же самом статистически
# надёжнее одного - отсюда и бонус к score.
STRATEGY_CONFLUENCE_BONUS = int(os.environ.get("STRATEGY_CONFLUENCE_BONUS", "10"))

# --- P3.9: теневой (shadow) прогон будущих фильтров (shadow_filters.py) ---
# Параметры для КОНКРЕТНЫХ теневых проверок, зарегистрированных в
# shadow_filters.SHADOW_FILTERS. Сами проверки НИЧЕГО не блокируют
# (см. docstring shadow_filters.py) - эти константы просто задают
# ПОРОГ, при котором каждая проверка сочла бы сигнал подозрительным,
# если/когда фильтр когда-нибудь станет боевым.
#
# P1.3 (в тени): часы UTC с исторически тонкой ликвидностью на крипто-
# рынке - примерно 00:00-06:00 UTC, когда закрыты и азиатская дневная
# сессия, и американская/европейская. Не точная наука, отправная точка
# для сбора статистики, а не окончательное утверждение - именно для
# этого и нужен теневой прогон, а не сразу боевой порог.
THIN_HOURS_UTC = frozenset(
    int(h) for h in os.environ.get("THIN_HOURS_UTC", "0,1,2,3,4,5").split(",") if h.strip()
)
# Выходные (суббота/воскресенье) - оборот на споте и деривативах Binance
# заметно ниже будних дней, что статистически может означать более
# рваные движения и менее надёжные пробои/развороты.
THIN_LIQUIDITY_WEEKEND_ENABLED = os.environ.get("THIN_LIQUIDITY_WEEKEND_ENABLED", "true").strip().lower() == "true"

# --- Автоматическое исполнение сигналов (см. futures_signal_bridge.py/
# futures_auto_trade.py) ---
# ОТДЕЛЬНЫЙ (и по умолчанию СТРОЖЕ) порог score от MIN_SIGNAL_SCORE_TO_PUBLISH
# (70) выше - "достаточно хорош, чтобы о нём написать пост" и "достаточно
# хорош, чтобы рискнуть на него реальными (пусть пока testnet) деньгами
# без подтверждения человека" - разные по цене ошибки решения, порог для
# второго должен быть заведомо не мягче первого.
#
# 90, а не 80 (как было изначально) - по факту накопленной статистики
# (см. outcome_tracker.get_accuracy_stats, срез "по качеству" в
# check_state.py): сигналы с score 70-89 ("Moderate", см.
# strategies._quality_from_score/scanner._score_and_quality) в среднем
# УБЫТОЧНЫ (win-rate ~33%, средний результат ~-0.4%) на выборке в
# несколько десятков закрытых сигналов - недостаточно данных, чтобы
# утверждать это математически строго, но достаточно, чтобы не рисковать
# реальными деньгами на этом диапазоне по умолчанию. 90+ ("Conservative") -
# единственный диапазон с явно положительным средним результатом
# (~+0.5%). Публикация постов (MIN_SIGNAL_SCORE_TO_PUBLISH=70) НЕ
# поднята вместе с этим порогом сознательно - ошибка в посте стоит
# дешевле ошибки в реальной сделке, у аудитории и так есть win-rate по
# качеству в каждом посте, чтобы самим решать, доверять ли Moderate-сигналу.
BINANCE_FUTURES_MIN_SIGNAL_SCORE = int(os.environ.get("BINANCE_FUTURES_MIN_SIGNAL_SCORE", "90"))

# --- Ребалансировка портфеля спотом к целевым весам Treasury Index
# (см. portfolio_rebalancer.py) - БЕЗ плеча, без ликвидации, ниже
# приоритет и ниже риск, чем автотрейдинг фьючерсов выше. Отдельные
# ключи от BINANCE_FUTURES_* - testnet.binance.vision (спот) и
# testnet.binancefuture.com (фьючерсы) две РАЗНЫЕ тестовые сети,
# ключи между ними не взаимозаменяемы.
BINANCE_SPOT_API_KEY = os.environ.get("BINANCE_SPOT_API_KEY", "")
BINANCE_SPOT_API_SECRET = os.environ.get("BINANCE_SPOT_API_SECRET", "")
BINANCE_SPOT_USE_TESTNET = os.environ.get("BINANCE_SPOT_USE_TESTNET", "true").strip().lower() != "false"
BINANCE_SPOT_RECV_WINDOW_MS = int(os.environ.get("BINANCE_SPOT_RECV_WINDOW_MS", "5000"))
# "По надобности", а не по расписанию (см. решение в обсуждении с
# пользователем) - portfolio_rebalancer.py проверяет отклонение от
# целевых весов на КАЖДОМ тике (дёшево - только баланс+цены, без
# ордеров), но реально торгует только если максимальное отклонение по
# какой-либо монете корзины превышает этот порог (в процентных пунктах
# от общей стоимости управляемого портфеля). Слишком низкий порог -
# комиссии съедают выгоду от частой мелкой ребалансировки, слишком
# высокий - портфель подолгу остаётся заметно перекошен относительно
# целевых весов.
PORTFOLIO_REBALANCE_DRIFT_THRESHOLD_PCT = float(os.environ.get("PORTFOLIO_REBALANCE_DRIFT_THRESHOLD_PCT", "5.0"))


def validate_config() -> list[str]:
    """Возвращает список незаполненных обязательных переменных."""
    required = {
        "BINANCE_SQUARE_API_KEY": BINANCE_SQUARE_API_KEY,
        "GROQ_API_KEY": GROQ_API_KEY,
    }
    if PROFILE != "b":      # второй аккаунт работает без Telegram
        required = {"FOLLOWUP_CHANNEL_USERNAME": FOLLOWUP_CHANNEL_USERNAME, "TELEGRAM_BOT_TOKEN": TELEGRAM_BOT_TOKEN, **required}
    return [name for name, value in required.items() if not value]
# Новости + события Binance (news_radar.py): сводка объявлений и заголовок с ценой за 24ч.
PRIORITY_ENABLED = (os.environ.get("PRIORITY_ENABLED") or "true").strip().lower() in ("1", "true", "yes")
PRIORITY_TIER1_QUOTA = int(os.environ.get("PRIORITY_TIER1_QUOTA") or 2)
PRIORITY_TIER2_QUOTA = int(os.environ.get("PRIORITY_TIER2_QUOTA") or 1)
TRADE_REVIEW_ENABLED = (os.environ.get("TRADE_REVIEW_ENABLED") or "true").strip().lower() in ("1", "true", "yes")
NEWS_EXPLAINER_ENABLED = (os.environ.get("NEWS_EXPLAINER_ENABLED") or "true").strip().lower() in ("1", "true", "yes")
NEWS_EXPLAINER_MAX_PER_DAY = int(os.environ.get("NEWS_EXPLAINER_MAX_PER_DAY") or 2)
NEWS_EXPLAINER_MIN_INTERVAL_HOURS = float(os.environ.get("NEWS_EXPLAINER_MIN_INTERVAL_HOURS") or 4)
NEWS_RADAR_ENABLED = (os.environ.get("NEWS_RADAR_ENABLED") or "true").strip().lower() in ("1", "true", "yes")
MARKET_NEWS_ENABLED = (os.environ.get("MARKET_NEWS_ENABLED") or "true").strip().lower() in ("1", "true", "yes")
NEWS_MOVE_MAX_PER_DAY = int(os.environ.get("NEWS_MOVE_MAX_PER_DAY") or 3)
NEWS_COIN_COOLDOWN_HOURS = float(os.environ.get("NEWS_COIN_COOLDOWN_HOURS") or 14)
NEWS_MOVE_MIN_PCT = float(os.environ.get("NEWS_MOVE_MIN_PCT") or 1.0)
NEWS_MOVE_MIN_INTERVAL_HOURS = float(os.environ.get("NEWS_MOVE_MIN_INTERVAL_HOURS") or 5)
NEWS_RADAR_MIN_INTERVAL_HOURS = float(os.environ.get("NEWS_RADAR_MIN_INTERVAL_HOURS") or 20)

# Market Shock (market_shock.py): резкий обвал/рывок всего рынка, вне расписания и вне дневного окна.
MARKET_SHOCK_ENABLED = (os.environ.get("MARKET_SHOCK_ENABLED") or "true").strip().lower() in ("1", "true", "yes")
SHOCK_BTC_FAST_PCT = float(os.environ.get("SHOCK_BTC_FAST_PCT") or 2.0)   # BTC за ~час
SHOCK_BTC_DAY_PCT = float(os.environ.get("SHOCK_BTC_DAY_PCT") or 4.0)     # BTC за сутки
SHOCK_MEDIAN_PCT = float(os.environ.get("SHOCK_MEDIAN_PCT") or 4.0)       # медиана по ликвидным монетам
MARKET_SHOCK_MAX_PER_DAY = int(os.environ.get("MARKET_SHOCK_MAX_PER_DAY") or 2)
MARKET_SHOCK_SAME_KIND_COOLDOWN_HOURS = float(os.environ.get("MARKET_SHOCK_SAME_KIND_COOLDOWN_HOURS") or 10)
MARKET_SHOCK_SPACING_MINUTES = float(os.environ.get("MARKET_SHOCK_SPACING_MINUTES") or 15)

BINANCE_BREAKING_ENABLED = (os.environ.get("BINANCE_BREAKING_ENABLED") or "true").strip().lower() in ("1", "true", "yes")
# Эмодзи-акцент (emoji_accent.py) и сухой юмор (wry.py): редко и по реальному поводу.
EMOJI_ACCENT_ENABLED = (os.environ.get("EMOJI_ACCENT_ENABLED") or "true").strip().lower() in ("1", "true", "yes")
WRY_ENABLED = (os.environ.get("WRY_ENABLED") or "true").strip().lower() in ("1", "true", "yes")
WRY_MIN_GAP_HOURS = float(os.environ.get("WRY_MIN_GAP_HOURS") or 44)
WRY_MAX_PER_WEEK = int(os.environ.get("WRY_MAX_PER_WEEK") or 3)
# Видео-новость (news_video.py): значимый сюжет, подтверждённый >=2 изданиями, ~30 с с голосом, графиком и субтитрами.
# Volume alert (volume_alert.py): всплеск объёма (мем-коины в приоритете) или затишье у крупных монет.
# Quick setup (quick_setup.py): частый мини-формат "вход/стоп/цель" на любом заметном движении (комиссии).
SMART_MONEY_WATCH_ENABLED = (os.environ.get("SMART_MONEY_WATCH_ENABLED") or "true").strip().lower() in ("1", "true", "yes")   # наблюдение за позициями топ-трейдеров (без постов)
QUICK_SETUP_ENABLED = (os.environ.get("QUICK_SETUP_ENABLED") or "true").strip().lower() in ("1", "true", "yes")
QUICK_SETUP_MIN_VOLUME_USD = float(os.environ.get("QUICK_SETUP_MIN_VOLUME_USD") or 15_000_000)
QUICK_SETUP_MAX_PER_DAY = int(os.environ.get("QUICK_SETUP_MAX_PER_DAY") or 6)
QUICK_SETUP_GLOBAL_SPACING_MINUTES = float(os.environ.get("QUICK_SETUP_GLOBAL_SPACING_MINUTES") or 40)
QUICK_SETUP_MIN_GAP_HOURS = float(os.environ.get("QUICK_SETUP_MIN_GAP_HOURS") or 1.5)
VOLUME_ALERT_ENABLED = (os.environ.get("VOLUME_ALERT_ENABLED") or "false").strip().lower() in ("1", "true", "yes")
VOLUME_ALERT_MAX_PER_DAY = int(os.environ.get("VOLUME_ALERT_MAX_PER_DAY") or 3)
VOLUME_ALERT_COIN_COOLDOWN_HOURS = float(os.environ.get("VOLUME_ALERT_COIN_COOLDOWN_HOURS") or 12)
VOLUME_ALERT_MEME_MIN_VOLUME_USD = float(os.environ.get("VOLUME_ALERT_MEME_MIN_VOLUME_USD") or 30_000_000)
VIDEO_CROSSPOST_ENABLED = (os.environ.get("VIDEO_CROSSPOST_ENABLED") or "true").strip().lower() in ("1", "true", "yes")   # видео также в Telegram и Bluesky
VIDEO_VOICE_ENABLED = (os.environ.get("VIDEO_VOICE_ENABLED") or "true").strip().lower() in ("1", "true", "yes")   # голос+музыка в обычных видео
STORY_VIDEO_ENABLED = (os.environ.get("STORY_VIDEO_ENABLED") or "true").strip().lower() in ("1", "true", "yes")   # видео-разбор новости со сценами
VIDEO_NEWS_ENABLED = (os.environ.get("VIDEO_NEWS_ENABLED") or "true").strip().lower() in ("1", "true", "yes")
VIDEO_NEWS_MIN_GAP_HOURS = float(os.environ.get("VIDEO_NEWS_MIN_GAP_HOURS") or 20)
VIDEO_NEWS_MAX_PER_WEEK = int(os.environ.get("VIDEO_NEWS_MAX_PER_WEEK") or 4)
BREAKING_NEWS_ENABLED = (os.environ.get("BREAKING_NEWS_ENABLED") or "false").strip().lower() in ("1", "true", "yes")
BREAKING_NEWS_MAX_PER_DAY = int(os.environ.get("BREAKING_NEWS_MAX_PER_DAY") or 2)
BINANCE_BREAKING_MAX_PER_DAY = int(os.environ.get("BINANCE_BREAKING_MAX_PER_DAY") or 2)

# Дублирование новых форматов Square в Telegram и Bluesky (английский, как и Square).
CROSSPOST_FORMATS = {x.strip() for x in (os.environ.get("CROSSPOST_FORMATS") or
                     "digest,fear_greed,breakout,hot_mover,mover_result,mover_followup,level_check,funding,anchor,rsi_extreme,market_shock,binance_breaking,breaking_news,wry,volume_alert,quick_setup,momentum,binance_radar,news_move,news_explainer,listing,listing_report,weekly_brief").split(",") if x.strip()}
# Старые русскоязычные форматы Telegram/Bluesky (глоссарий, ребаланс, мини-урок, hot take, вопрос аудитории).
LEGACY_CHANNEL_FORMATS_ENABLED = (os.environ.get("LEGACY_CHANNEL_FORMATS_ENABLED") or "false").strip().lower() in ("1", "true", "yes")

# Listing Tracker (listing_tracker.py): отчёты через 24ч и 7 дней после листинга.
LISTING_TRACKER_ENABLED = (os.environ.get("LISTING_TRACKER_ENABLED") or "true").strip().lower() in ("1", "true", "yes")

# Мгновенные оповещения Telegram о делистингах и работах с сетями Binance (binance_alerts.py).
BINANCE_ALERTS_ENABLED = (os.environ.get("BINANCE_ALERTS_ENABLED") or "true").strip().lower() in ("1", "true", "yes")

# Название проекта: на карточках, на публичной странице.
PROJECT_NAME = (os.environ.get("PROJECT_NAME") or ("MissTreasury" if PROFILE == "b" else "Vektor Daily")).strip()
# Недельный обзор (weekly_brief.py): воскресенье вечером UTC.
WEEKLY_BRIEF_ENABLED = (os.environ.get("WEEKLY_BRIEF_ENABLED") or "true").strip().lower() in ("1", "true", "yes")
WEEKLY_BRIEF_HOUR_UTC = int(os.environ.get("WEEKLY_BRIEF_HOUR_UTC") or 17)

# Куда вести читателей со страницы проекта (необязательно): профиль Binance Square.
SQUARE_PROFILE_URL = (os.environ.get("SQUARE_PROFILE_URL") or "").strip()
# Публичная страница проекта (GitHub Pages). Ссылка идёт ТОЛЬКО в Bluesky и Telegram; в Binance Square ссылки не ставим.
SITE_URL = (os.environ.get("SITE_URL") or "https://ifritian.github.io/Binance_Bot/").strip()
# Код счётчика посещений GoatCounter (бесплатно, без cookie): goatcounter.com -> создать сайт -> код. Пусто = без счётчика.
GOATCOUNTER_CODE = (os.environ.get("GOATCOUNTER_CODE") or "marketradar").strip()
# Доля кросспостов в Telegram, к которым добавляется строка со ссылкой на сайт.
TELEGRAM_SITE_LINE_PROBABILITY = float(os.environ.get("TELEGRAM_SITE_LINE_PROBABILITY") or "0.5")
# Доля Bluesky-кросспостов (и добавляемых ссылок в Telegram), где вместо ссылки на сайт стоит реферальная ссылка Binance:
# они чередуются. 0 - только сайт, 1 - только Binance.
REFERRAL_LINK_SHARE = float(os.environ.get("REFERRAL_LINK_SHARE") or "0.5")


# Защита от дублей в Square: тот же формат не чаще, чем раз в N часов
# (формат -> часы). Форматы, которых здесь нет (горячие монеты, новости,
# итоги идей), по этому правилу не ограничиваются.
SAME_FORMAT_MIN_GAP_HOURS = {
    "digest": 4, "fear_greed": 12, "altcoin_basket": 6, "binance_radar": 6,
    "weekly_brief": 48, "momentum": 72, "mover_followup": 4, "video": 20, "video_map": 40, "video_replay": 40, "level_check": 20, "funding": 20, "question": 3, "opinion": 6, "listing_report": 1,
}

# Недельный бумажный моментум (xs_momentum.py).
XSMOM_ENABLED = (os.environ.get("XSMOM_ENABLED") or "true").strip().lower() in ("1", "true", "yes")
# Торговля фьючерсного бота по сигналам сканера (Donchian/MACD/RSI). Бэктест (compare_strategies.py)
# показал отрицательное ожидание после комиссий, поэтому по умолчанию выключена.
FUTURES_SCANNER_TRADING_ENABLED = (os.environ.get("FUTURES_SCANNER_TRADING_ENABLED") or "false").strip().lower() in ("1", "true", "yes")
