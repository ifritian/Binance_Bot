"""
main.py - точка входа.

Три независимых формата поста, каждый со своим расписанием:

1. "currency" - пост про конкретную валюту из канала (дайджест или
   картинка), не чаще раза в MIN_POST_INTERVAL_HOURS (по умолчанию 4ч).
2. "opinion" - личное мнение о движении BTC за последние 2 дня,
   раз в OPINION_INTERVAL_HOURS (по умолчанию 48ч).
3. "article" - статья-сводка по дайджестам за неделю, раз в
   ARTICLE_INTERVAL_HOURS (по умолчанию 168ч).

Форматы независимы - могут опубликоваться в один день, если совпали
по времени. Проверка новых постов в канале (для currency) идёт на
каждом тике; для opinion/article новый контент генерируется "с нуля"
в момент публикации, без отдельной очереди.
"""
import story_card
import theme
import peer
import base64
import logging
from datetime import datetime, timezone
import mimetypes
import random
import re
import sys
import tempfile
import time
from dataclasses import asdict
from pathlib import Path

from apscheduler.schedulers.blocking import BlockingScheduler

import article_generator
import accuracy_report_generator
import alerting
import audience_question_generator
import binance_publisher
import bluesky_publisher
import chart_generator
import coin_whitelist
import event_posts
import market_digest
import micro_moments
import level_check
import numfmt
import rsi_alert
import rsi_telegram
import market_shock
import binance_breaking
import emoji_accent
import wry
import trade_idea
import volume_alert
import quick_setup
import smart_money
import news_video
import anchors
import funding_radar
import brand
import crowd
import mover_levels
import mover_setups
import xs_momentum
import square_question
import config
import image_analyzer
import groq_client
import hot_take_generator
import hypothetical_generator
import index_signal_generator
import index_signal_scanner
import loss_review_generator
import mini_lesson_generator
import news_opinion_generator
import opinion_generator
import outcome_tracker
import basket_tracker
import binance_alerts
import listing_tracker
import format_priority
import news_card
import trade_review
import news_explainer
import news_radar
import post_cards
import weekly_brief
import trend_breakout
import post_format
import queue_manager
import rebalance_advisor
import scanner
import signal_parser
import strategy_tuner
import telegram_listener
import telegram_extended
import telegram_engagement
import telegram_glossary
import telegram_publisher
import text_generator
import treasury_generator
import validator
import voice_memory
import volatility_alert
import win_celebration_generator

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.FileHandler(config.LOG_PATH, encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger("main")


# ============================================================
# Формат 1: "currency" - пост про конкретную валюту из канала
# ============================================================

def check_for_new_signals() -> None:
    posts = telegram_listener.fetch_new_channel_posts()

    for post in posts:
        if post.text:
            signals = signal_parser.parse_signals(post.text)
            if signals:
                # Отсеиваем тикеры, которых физически нет на Binance (сторонний
                # бот-источник иногда шлёт пары не с Binance, например акции с
                # похожим тикером) - лучше сразу пропустить весь такой сигнал,
                # чем потратить 3-4 попытки публикации впустую и заблокировать
                # им место в очереди перед реально валидными сигналами.
                valid_signals = [s for s in signals if chart_generator.symbol_exists(s.ticker)]
                skipped = [s.ticker for s in signals if s not in valid_signals]
                if skipped:
                    logger.warning("Отсеяны тикеры не с Binance (нет такой пары): %s", skipped)

                if not valid_signals:
                    continue

                # выбираем сигнал из пачки, избегая повтора недавних тикеров,
                # вместо того чтобы всегда брать первый (для разнообразия постов)
                recent = queue_manager.get_recent_tickers()
                chosen = signal_parser.pick_entry(valid_signals, recent)
                logger.info(
                    "Новый сигнал: %s %s, вход %s-%s, стоп %s, тейк %s, score %s "
                    "(недавние тикеры: %s)",
                    chosen.ticker, chosen.direction, chosen.entry_low, chosen.entry_high,
                    chosen.invalidation, chosen.target, chosen.score, recent,
                )
                queue_manager.push_pending_signal(chosen)
                continue  # текст распознан как сигнал - картинку (если есть) не трогаем

        if post.image_url:
            insight = image_analyzer.analyze_chart_image(post.image_url, post.photo_file_id)
            if insight is not None:
                logger.info("Новая картинка распознана: %s, направление %s", insight.ticker, insight.direction)
                queue_manager.push_pending_image(insight)


def _should_explain_signal() -> bool:
    """True, если пора выпустить сигнал в формате "Простыми словами" -
    раз в config.SIGNAL_EXPLAIN_INTERVAL_HOURS (0 - никогда). Остальные
    сигналы выходят в коротком формате: людям неинтересно читать много."""
    interval_hours = config.SIGNAL_EXPLAIN_INTERVAL_HOURS
    if interval_hours <= 0:
        return False
    return queue_manager.seconds_since_last_post("signal_explain") >= interval_hours * 3600


def _publish_signal(signal) -> bool:
    logger.info("Публикуем сигнал %s", signal.ticker)

    hook_mode = post_format.pick_hook_mode(queue_manager.get_last_hook_mode())
    explain = _should_explain_signal()

    try:
        post_text, hook = text_generator.generate_post_text(signal, hook_mode, explain=explain)
    except Exception as e:
        logger.error("Ошибка генерации текста: %s", e)
        return False

    # Короткий формат: RSI и score в тексте сознательно нет (читателю они
    # непонятны), поэтому обязательны только вход/стоп/тейк.
    ok, reason = validator.validate_post_text(post_text, signal, require_indicators=False)
    if not ok:
        logger.error("Пост не прошёл проверку чисел, публикация отменена: %s", reason)
        return False

    signal_annotation = None
    if random.random() < config.SIGNAL_ANNOTATION_PROBABILITY:
        # entry_low/entry_high - строки вида "2.205", как их отдал
        # signal_parser (см. signal_parser.RsiSignal) - тот же паттерн
        # запятая->точка, что и в signal_parser.pick_entry, здесь же по
        # месту, чтобы не тянуть приватный _to_float из другого модуля.
        def _num(raw):
            try:
                return float(str(raw).replace(",", "."))
            except (TypeError, ValueError):
                return None

        entry_low = _num(signal.entry_low)
        entry_high = _num(signal.entry_high)
        if entry_low and entry_high:
            entry_mid = (entry_low + entry_high) / 2
        else:
            entry_mid = entry_low or entry_high or float(signal.current_price)

        direction = "long" if signal_parser.is_long_direction(signal.direction) else "short"
        signal_annotation = {"entry_price": entry_mid, "direction": direction}

    try:
        chart_path = chart_generator.generate_chart_image(
            signal.ticker, days=2, expected_price=float(signal.current_price),
            signal_annotation=signal_annotation,
        )
    except Exception as e:
        logger.warning("Не удалось сгенерировать график для %s: %s", signal.ticker, e)
        chart_path = None

    if chart_path is None:
        logger.warning(
            "Нет графика для %s - публикация пропущена, пост остаётся в очереди "
            "до появления следующего подходящего поста.", signal.ticker
        )
        return False

    published, bluesky_ref = _do_publish(post_text, [chart_path], signal.ticker, hook=hook, signal=signal)
    if published:
        queue_manager.set_last_hook_mode(hook_mode)
        if explain:
            queue_manager.set_last_post_time("signal_explain")
        # Валютные сигналы не привязаны к "теме" в смысле voice_memory
        # (там это BTC/ETH/market для opinion/hot_take) - record_post
        # здесь только пополняет общий анти-повтор зачинов (без theme/pct,
        # continuity_block валютным сигналам не нужен - там уже есть
        # честная точная привязка к цифрам сетапа).
        voice_memory.record_post(post_text)
        # Ставим сигнал на трекинг результата ПОСЛЕ публикации - если
        # пост не вышел, аудитория его не видела, трекать нечего.
        try:
            outcome_tracker.record_signal_outcome(signal, bluesky_ref=bluesky_ref)
        except Exception:
            logger.exception("Не удалось поставить сигнал %s на трекинг результата", signal.ticker)
    return published


def _publish_image_insight(insight) -> bool:
    logger.info("Публикуем пост по картинке %s", insight.ticker)

    hook_mode = post_format.pick_hook_mode(queue_manager.get_last_hook_mode())

    try:
        post_text = text_generator.generate_post_text_from_image(insight, hook_mode)
    except Exception as e:
        logger.error("Ошибка генерации текста по картинке: %s", e)
        return False

    ok, reason = validator.validate_image_post_text(post_text)
    if not ok:
        logger.error("Пост по картинке не прошёл проверку, публикация отменена: %s", reason)
        return False

    image_path = None
    download_url = insight.image_url
    if insight.photo_file_id:
        # Ссылка из момента анализа (insight.image_url) могла протухнуть -
        # запрашиваем свежую прямо перед скачиванием.
        fresh_url = telegram_listener.get_file_url(insight.photo_file_id)
        if fresh_url:
            download_url = fresh_url
        else:
            logger.warning(
                "Не удалось получить свежую ссылку на файл %s, пробую старую (может быть протухшей)",
                insight.photo_file_id,
            )

    try:
        image_path = image_analyzer.download_to_tempfile(download_url)
    except Exception as e:
        logger.warning("Не удалось скачать оригинальную картинку %s: %s", download_url, e)

    if image_path is None:
        logger.warning(
            "Нет картинки для %s - публикация пропущена, пост остаётся в очереди "
            "до появления следующего подходящего поста.", insight.ticker
        )
        return False

    published, _bluesky_ref = _do_publish(post_text, [image_path], insight.ticker)
    if published:
        queue_manager.set_last_hook_mode(hook_mode)
        voice_memory.record_post(post_text)
    return published


def _do_publish(
    post_text: str, image_paths, ticker: str | None = None, hook: str | None = None, signal=None
) -> tuple:
    """Возвращает (published: bool, bluesky_ref: dict | None) -
    bluesky_ref ВСЕГДА None здесь: кросспост в Bluesky теперь отложен
    (см. _schedule_crossposts) и публикуется на одном из следующих
    тиков, а не синхронно внутри этого вызова. Когда отложенный кроспост
    реально состоится, ссылка на него дозаписывается в уже созданную
    запись трекинга результата через
    queue_manager.attach_bluesky_ref_to_outcome (см.
    _publish_scheduled_bluesky) - формат "До/После" по-прежнему работает,
    просто привязка происходит чуть позже, а не в момент этого вызова."""
    # $TICKER гарантируется кодом, а не только просьбой к LLM в промпте -
    # без него пост не привязан к токену и не попадает к его подписчикам.
    # Только для текста Square: Telegram/Bluesky получают post_text как есть.
    binance_text = post_format.ensure_cashtag(post_text, ticker)
    cta = post_format.maybe_binance_cta()
    if cta:
        binance_text = f"{binance_text}\n\n{cta}"

    topic = post_format.strategy_topic_tag(getattr(signal, "strategy", None)) if signal is not None else None
    hashtags = post_format.square_hashtags_line(ticker, topic=topic)
    if hashtags:
        binance_text = f"{binance_text}\n\n{hashtags}"

    try:
        result = binance_publisher.publish_post(binance_text, image_paths=image_paths)
    except binance_publisher.PublishError as e:
        logger.error("Ошибка публикации: %s", e)
        return False, None

    logger.info("Опубликовано (валюта): %s", result)
    image_path = image_paths[0] if image_paths else None
    telegram_text = _build_extended_telegram_text(post_text, signal, hook) if (signal is not None and hook) else post_text
    _schedule_crossposts(post_text, telegram_text, image_path, ticker, hook, signal)
    return True, None


def _build_extended_telegram_text(post_text: str, signal, hook: str) -> str:
    """Формат "Разбор без купюр" (Telegram) - расширяет обычный текст
    сигнала блоком "Контекст" (см. telegram_extended.py), ТОЛЬКО для
    кросспоста в канал. Square и Bluesky получают post_text как есть,
    без этого блока - это осознанное отличие контента по площадкам, а
    не сокращённая копия одного и того же текста.

    Если генерация/валидация блока не удалась - тихий fallback на
    обычный post_text, публикация в канал всё равно происходит, просто
    без дополнительного блока (бонус необязателен, а не условие)."""
    try:
        result = telegram_extended.generate_extended_context(signal, hook)
    except Exception as e:
        logger.warning("Не удалось сгенерировать блок 'Контекст' для Telegram (%s): %s", signal.ticker, e)
        return post_text

    if result is None:
        return post_text

    context, allowed_numbers = result
    ok, reason = telegram_extended.validate_extended_context(context, allowed_numbers)
    if not ok:
        logger.warning("Блок 'Контекст' для %s не прошёл проверку (%s) - публикую без него", signal.ticker, reason)
        return post_text

    if post_text.endswith(post_format.DISCLAIMER):
        body = post_text[: -len(post_format.DISCLAIMER)].rstrip()
        return f"{body}\n\n📚 Контекст:\n{context}\n\n{post_format.DISCLAIMER}"
    return f"{post_text}\n\n📚 Контекст:\n{context}"


def _crosspost_to_telegram(text: str, image_path=None) -> None:
    """Дублирует уже опубликованный (на Binance Square) пост в
    собственный Telegram-канал (config.TELEGRAM_PUBLISH_CHANNEL).

    Кросспостинг ОПЦИОНАЛЕН и НЕЗАВИСИМ от основной публикации - если
    канал не настроен (telegram_publisher.is_configured() == False)
    просто молча пропускаем, а если настроен, но запрос упал - логируем
    предупреждение и идём дальше: неудачный кросспост НЕ должен
    откатывать или блокировать уже состоявшуюся публикацию на Square."""
    if not telegram_publisher.is_configured():
        return
    site = post_format.site_line("tg")
    if site and random.random() < config.TELEGRAM_SITE_LINE_PROBABILITY:
        line = (post_format.REFERRAL_LINE if random.random() < config.REFERRAL_LINK_SHARE else site[0])
        if line.split(" ")[-1] not in text and len(text) + len(line) < 950:
            text = f"{text}\n\n📊 {line}" if line == site[0] else f"{text}\n\n{line}"
    if config.TELEGRAM_BOT_ENABLED and random.random() < config.TELEGRAM_BOT_PROMO_PROBABILITY and len(text) < 900 and "t.me/" not in text:
        import telegram_bot
        bot = telegram_bot.username()
        if bot:
            text = f"{text}\n\n🤖 Ask the bot: /levels BTC, /alert BTC 90000 → t.me/{bot}"
    try:
        telegram_publisher.publish_post(text, image_path)
    except telegram_publisher.TelegramPublishError as e:
        logger.warning("Кросспост в Telegram не удался: %s", e)


def _crosspost_to_bluesky(
    text: str,
    image_path=None,
    ticker: str | None = None,
    hook: str | None = None,
    signal=None,
) -> dict | None:
    """Дублирует уже опубликованный (на Binance Square) пост в Bluesky
    (config.BLUESKY_HANDLE / config.BLUESKY_APP_PASSWORD).

    Как и _crosspost_to_telegram выше - ОПЦИОНАЛЕН и НЕЗАВИСИМ от основной
    публикации: если Bluesky не настроен - молча пропускаем, если настроен,
    но запрос упал - логируем предупреждение и идём дальше.

    image_path - ЛОКАЛЬНЫЙ путь к уже сгенерированному/скачанному файлу
    (тот же, что был загружен на Binance Square) - AT Protocol грузит
    картинку как сырые байты через uploadBlob, а не по URL, поэтому здесь
    читаем файл с диска напрямую.

    Если signal передан, есть hook и сетап "сильный" (post_format.
    is_strong_setup - score >= BLUESKY_THREAD_MIN_SCORE) - публикуется
    формат "Тред-разбор" (3 поста цепочкой: интрига -> сетап -> вывод+
    ссылки, см. post_format.build_bluesky_thread_signal), а не обычный
    урезанный кросспост. Это редкий, "событийный" формат - для остальных
    сигналов работает обычная логика через build_bluesky_post.

    Возвращает {uri, cid} КОРНЕВОГО поста (обычного или первого поста
    треда), если публикация удалась, иначе None - используется для
    привязки будущего ответа "До/После" (см. outcome_tracker.
    record_signal_outcome / main._post_outcome_updates_to_bluesky)."""
    if not bluesky_publisher.is_configured():
        return None

    image_bytes = None
    content_type = "image/png"
    if image_path is not None:
        path = Path(image_path)
        content_type = mimetypes.guess_type(path.name)[0] or "image/png"
        image_bytes = path.read_bytes()

    if signal is not None and hook is not None and post_format.is_strong_setup(signal):
        try:
            posts = post_format.build_bluesky_thread_signal(hook, signal)
            results = bluesky_publisher.publish_thread(posts, image_bytes=image_bytes, image_content_type=content_type)
            logger.info(
                "Опубликован Bluesky-тред \"сильный сетап\" для %s (score=%s)",
                signal.ticker, signal.score,
            )
            return bluesky_publisher.thread_ref(results[0]) if results else None
        except bluesky_publisher.BlueskyPublishError as e:
            logger.warning("Тред в Bluesky для %s не удался: %s", signal.ticker, e)
            return None
        # Намеренно НЕ падаем дальше в обычный одиночный кросспост при
        # неудаче треда - если часть треда всё же опубликовалась (напр.
        # 1-2 поста, а на третьем упало), добавление ещё и отдельного
        # полного поста той же темой выглядело бы задвоенным контентом
        # в ленте. Лучше пропустить кросспост в этот раз, чем задвоить.

    try:
        # "Тизер-график" - только когда есть картинка (без неё тизер не
        # имеет смысла - показывать нечего) и не всегда, а с заданной
        # вероятностью (см. config.BLUESKY_TEASER_PROBABILITY).
        if image_bytes and random.random() < config.BLUESKY_TEASER_PROBABILITY:
            bluesky_text, link_facets = post_format.build_bluesky_teaser(ticker=ticker)
        else:
            bluesky_text, link_facets = post_format.build_bluesky_post(text, ticker=ticker)
        result = bluesky_publisher.publish_post(
            bluesky_text,
            image_bytes=image_bytes,
            image_content_type=content_type,
            link_facets=link_facets,
        )
        return bluesky_publisher.thread_ref(result)
    except bluesky_publisher.BlueskyPublishError as e:
        logger.warning("Кросспост в Bluesky не удался: %s", e)
        return None


# ============================================================
# Отложенный кроспостинг сигналов (разведение площадок по времени)
# ============================================================
#
# Раньше _do_publish кросспостил (через _crosspost_to_telegram и
# _crosspost_to_bluesky выше) СРАЗУ ЖЕ после публикации на Binance
# Square - все три площадки получали пост в одну и ту же минуту.
# Функции ниже вместо этого кладут кроспост в очередь bot_state.db с
# случайной задержкой (config.CROSSPOST_DELAY_MIN/MAX_MINUTES) и
# публикуют его на одном из следующих тиков, когда время наступит - см.
# _process_pending_crossposts, вызывается из tick().
#
# Другие форматы (мнение, treasury, статья, отчёты) по-прежнему
# кросспостятся синхронно через _crosspost_to_telegram/_crosspost_to_bluesky
# выше - они публикуются намного реже сигналов, разводить их по времени
# отдельная задача (можно сделать следующим шагом при необходимости).


def _b64_to_tempfile(image_b64: str, content_type: str | None) -> Path:
    """Обратная операция base64.b64encode в _schedule_crossposts -
    файл на диске от исходной публикации (chart_generator/image_analyzer)
    не переживает следующий запуск GitHub Actions (свежий checkout), а
    отложенный кроспост может публиковаться через несколько запусков -
    поэтому картинка хранится в очереди как base64 и восстанавливается
    во временный файл только непосредственно перед отправкой в Telegram
    (Bot API sendPhoto ожидает путь к файлу, в отличие от Bluesky, куда
    можно грузить сырые байты напрямую - см. _publish_scheduled_bluesky)."""
    ext = mimetypes.guess_extension(content_type or "image/png") or ".png"
    charts_dir = config.BASE_DIR / "charts"
    charts_dir.mkdir(exist_ok=True)
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=ext, dir=charts_dir)
    tmp.write(base64.b64decode(image_b64))
    tmp.close()
    return Path(tmp.name)


def _schedule_crossposts(
    post_text: str, telegram_text: str, image_path, ticker: str | None, hook: str | None, signal,
    no_teaser: bool = False, skip_telegram: bool = False,
) -> None:
    """Кладёт кроспост в Telegram и в Bluesky в очередь отложенной
    публикации - каждая площадка получает свою НЕЗАВИСИМУЮ случайную
    задержку в диапазоне config.CROSSPOST_DELAY_MIN_MINUTES..
    CROSSPOST_DELAY_MAX_MINUTES, так что порядок площадок между собой
    каждый раз разный (иногда раньше "созреет" Telegram, иногда Bluesky).

    Полностью опционально по каждой площадке, как и раньше - если
    площадка не настроена, запись просто не добавляется в очередь."""
    image_b64 = None
    content_type = "image/png"
    if image_path is not None:
        path = Path(image_path)
        content_type = mimetypes.guess_type(path.name)[0] or "image/png"
        image_b64 = base64.b64encode(path.read_bytes()).decode("ascii")

    now = time.time()

    if telegram_publisher.is_configured() and not skip_telegram:
        delay_seconds = random.uniform(config.CROSSPOST_DELAY_MIN_MINUTES, config.CROSSPOST_DELAY_MAX_MINUTES) * 60
        due_ts = now + delay_seconds
        queue_manager.push_pending_crosspost("telegram", due_ts, {
            "text": telegram_text,
            "image_b64": image_b64,
            "content_type": content_type,
            "ticker": ticker,
        })
        logger.info("Кросспост в Telegram (%s) отложен на ~%.0f мин", ticker, delay_seconds / 60)

    if bluesky_publisher.is_configured():
        delay_seconds = random.uniform(config.CROSSPOST_DELAY_MIN_MINUTES, config.CROSSPOST_DELAY_MAX_MINUTES) * 60
        due_ts = now + delay_seconds
        queue_manager.push_pending_crosspost("bluesky", due_ts, {
            "text": post_text,
            "image_b64": image_b64,
            "content_type": content_type,
            "ticker": ticker,
            "hook": hook,
            "signal": asdict(signal) if signal is not None else None,
            "no_teaser": no_teaser,
        })
        logger.info("Кросспост в Bluesky (%s) отложен на ~%.0f мин", ticker, delay_seconds / 60)


def _publish_scheduled_telegram(data: dict) -> None:
    if not telegram_publisher.is_configured():
        return

    image_path = None
    if data.get("image_b64"):
        image_path = _b64_to_tempfile(data["image_b64"], data.get("content_type"))

    telegram_publisher.publish_post(data["text"], image_path)
    logger.info("Отложенный кросспост в Telegram опубликован (%s)", data.get("ticker"))


def _publish_scheduled_bluesky(data: dict) -> None:
    if not bluesky_publisher.is_configured():
        return

    text = data["text"]
    ticker = data.get("ticker")
    hook = data.get("hook")
    signal = signal_parser.RsiSignal(**data["signal"]) if data.get("signal") else None

    image_bytes = base64.b64decode(data["image_b64"]) if data.get("image_b64") else None
    content_type = data.get("content_type") or "image/png"

    bluesky_ref = None
    if signal is not None and hook is not None and post_format.is_strong_setup(signal):
        posts = post_format.build_bluesky_thread_signal(hook, signal)
        results = bluesky_publisher.publish_thread(posts, image_bytes=image_bytes, image_content_type=content_type)
        logger.info(
            "Опубликован отложенный Bluesky-тред \"сильный сетап\" для %s (score=%s)",
            signal.ticker, signal.score,
        )
        bluesky_ref = bluesky_publisher.thread_ref(results[0]) if results else None
    else:
        if image_bytes and not data.get("no_teaser") and random.random() < config.BLUESKY_TEASER_PROBABILITY:
            bluesky_text, link_facets = post_format.build_bluesky_teaser(ticker=ticker)
        else:
            bluesky_text, link_facets = post_format.build_bluesky_post(text, ticker=ticker)
        result = bluesky_publisher.publish_post(
            bluesky_text, image_bytes=image_bytes, image_content_type=content_type, link_facets=link_facets,
        )
        bluesky_ref = bluesky_publisher.thread_ref(result)

    logger.info("Отложенный кросспост в Bluesky опубликован (%s)", ticker)

    # Привязываем ссылку к уже созданной записи трекинга результата
    # (см. _do_publish/outcome_tracker.record_signal_outcome) - только
    # для сигналов (image insight не трекается по результату).
    if bluesky_ref and ticker and signal is not None:
        queue_manager.attach_bluesky_ref_to_outcome(ticker, bluesky_ref)


def _process_pending_crossposts() -> None:
    """Вызывается каждый тик - публикует все отложенные кроспосты, чьё
    время уже наступило (см. queue_manager.get_due_crossposts). Ошибка
    на одной записи не должна ронять остальные - каждая обрабатывается
    в своём try/except, с ограниченным числом повторных попыток
    (register_failed_crosspost), как у основной очереди сигналов."""
    due = queue_manager.get_due_crossposts()
    for item in due:
        platform = item["platform"]
        data = item["data"]
        # Убираем запись из очереди ДО отправки: если запуск оборвётся после
        # отправки, но до сохранения состояния, повторной отправки (дубля) не будет.
        queue_manager.remove_crosspost(item["id"])
        try:
            if platform == "telegram":
                _publish_scheduled_telegram(data)
            elif platform == "bluesky":
                _publish_scheduled_bluesky(data)
            else:
                logger.warning("Неизвестная площадка в очереди отложенных кроспостов: %s", platform)
        except Exception as e:
            logger.warning("Отложенный кросспост (%s, %s) не удался: %s", platform, data.get("ticker"), e)
            # Сбой ДО отправки (например, нет сети) можно повторить, но сбой после неё даст дубль,
            # поэтому повторяем только явные сетевые отказы соединения.
            if isinstance(e, (ConnectionError, TimeoutError)) and item.get("attempts", 0) < 2:
                queue_manager.requeue_crosspost(item)

    queue_manager.prune_stale_crossposts(config.CROSSPOST_STALE_HOURS)


def _post_outcome_updates_to_bluesky(closed_records: list) -> None:
    """Форматы "До/После" и "Win-reveal" - вызывается из tick() сразу
    после outcome_tracker.check_open_outcomes() для каждой ТОЛЬКО ЧТО
    закрытой сделки.

    Для каждой записи:
    1. Если у сигнала был bluesky_ref (кросспост при входе удался) -
       отвечаем В ТОТ ЖЕ ТРЕД сухим итогом (build_bluesky_outcome_reply) -
       это формат "До/После", закрывающий открытую петлю для тех, кто
       видел входной пост. Публикуется на ЛЮБОЙ исход (win/loss/timeout).
    2. Если результат - "win", ДОПОЛНИТЕЛЬНО публикуется отдельный
       самостоятельный "победный" пост (build_bluesky_win_reveal) - формат
       "Win-reveal", рассчитанный на ленту в целом, а не только на тех,
       кто видел исходный вход (у него есть свои ссылки на Binance/TG).

    Как и остальные кросспосты - полностью опционально (тихо пропускаем,
    если Bluesky не настроен) и не должно ронять tick() при сетевой
    ошибке на отдельной записи - одна неудачная запись не должна
    блокировать остальные."""
    if not bluesky_publisher.is_configured() or not closed_records:
        return

    for record in closed_records:
        bluesky_ref = record.get("bluesky_ref")
        if bluesky_ref:
            try:
                reply_text, reply_facets = post_format.build_bluesky_outcome_reply(record)
                root_result = {"uri": bluesky_ref["uri"], "cid": bluesky_ref["cid"]}
                bluesky_publisher.publish_post(
                    reply_text,
                    link_facets=reply_facets,
                    reply_to=bluesky_publisher.reply_refs(root_result),
                )
            except bluesky_publisher.BlueskyPublishError as e:
                logger.warning("Ответ 'До/После' в Bluesky для %s не удался: %s", record["ticker"], e)
            except (KeyError, TypeError) as e:
                logger.warning("Некорректный bluesky_ref у %s, пропускаю 'До/После': %s", record["ticker"], e)

        if record.get("result") == "win":
            try:
                win_text, win_facets = post_format.build_bluesky_win_reveal(record)
                bluesky_publisher.publish_post(win_text, link_facets=win_facets)
            except bluesky_publisher.BlueskyPublishError as e:
                logger.warning("Win-reveal в Bluesky для %s не удался: %s", record["ticker"], e)


def _publish_win_celebrations(closed_records: list) -> None:
    """Формат "Забрали профит!" (см. win_celebration_generator.py) -
    ТОЛЬКО Binance Square, на КАЖДУЮ сделку, закрывшуюся в плюс в этом
    тике. Вызывается из tick() сразу после _post_outcome_updates_to_bluesky
    (тот же список closed_records, что и там - один и тот же источник
    "что только что закрылось", просто два независимых формата на двух
    площадках).

    Как и остальные "бонусные", не критичные для основной публикации
    форматы (Bluesky win-reveal/До-После, промо-посты) - ошибка на
    одной записи логируется и не должна ронять остальные/весь tick()."""
    for record in closed_records:
        if record.get("result") != "win":
            continue
        if not _square_slot_available(fmt="_publish_win_celebrations"):
            # Что-то в Square уже вышло совсем недавно (другой формат
            # или предыдущая победа из ЭТОГО ЖЕ цикла, если побед
            # несколько сразу) - останавливаемся, а не копим отставание:
            # лучше отпраздновать меньше побед за тик, чем выпустить их
            # подряд без паузы и отъесть охват у самих себя. Оставшиеся
            # в этом тике просто не отпразднуются - см. docstring выше
            # про error-tolerance этого формата, тот же принцип.
            logger.info(
                "Пропускаю 'Забрали профит!' для %s - другой пост в Square вышел слишком недавно (антидребезг)",
                record["ticker"],
            )
            break
        try:
            angle = win_celebration_generator.pick_angle(queue_manager.get_last_win_celebration_angle())
            hook = win_celebration_generator.generate_win_celebration_hook(angle)
            if hook is None:
                continue

            ok, reason = win_celebration_generator.validate_win_celebration_hook(hook)
            if not ok:
                logger.warning("Хук 'Забрали профит!' для %s не прошёл проверку (%s) - пропускаю", record["ticker"], reason)
                continue

            try:
                ctx = post_format.win_context_line(outcome_tracker.get_accuracy_stats(days=7))
            except Exception:
                ctx = ""
            post_text = post_format.assemble_win_celebration_post(hook, record, ctx)

            # Картинка (график с отметкой цены выхода) - тот же паттерн,
            # что и в _publish_signal: неудача генерации графика НЕ
            # должна блокировать сам пост, просто уходит без картинки.
            # Именно этот формат ("вот закрытая сделка, вот цифры") -
            # ровно то, для чего Binance советует добавлять картинку:
            # визуальное подтверждение делает пост убедительнее, чем
            # голые цифры в тексте.
            win_annotation = None
            if random.random() < config.WIN_ANNOTATION_PROBABILITY:
                win_annotation = {"entry_price": record["entry"], "entry_time": record["published_at"]}

            try:
                chart_path = chart_generator.generate_chart_image(
                    record["ticker"], days=2, expected_price=float(record["exit_price"]),
                    win_annotation=win_annotation,
                )
            except Exception as e:
                logger.warning("Не удалось сгенерировать график для 'Забрали профит!' %s: %s", record["ticker"], e)
                chart_path = None
            image_paths = [chart_path] if chart_path else None

            hashtags = post_format.square_hashtags_line(record["ticker"])
            # Тикер уже есть в блоке с цифрами ("🟢 $X (лонг, ...)") -
            # anywhere=True, чтобы не дублировать его в хуке без нужды.
            win_text = post_format.ensure_cashtag(post_text, record["ticker"], anywhere=True)
            binance_text = f"{win_text}\n\n{hashtags}" if hashtags else win_text

            binance_publisher.publish_post(binance_text, image_paths=image_paths)
            queue_manager.set_last_win_celebration_angle(angle)
            queue_manager.set_last_post_time("square_global")
            logger.info("Опубликован пост 'Забрали профит!' для %s (%+.2f%%)", record["ticker"], record["pnl_pct"])
        except binance_publisher.PublishError as e:
            logger.warning("Пост 'Забрали профит!' для %s не удался: %s", record["ticker"], e)
        except Exception:
            logger.exception("Неожиданная ошибка при публикации 'Забрали профит!' для %s", record.get("ticker"))


# Видео и статьи - отдельные "ленты" Square (свои просмотры в Creator Center): в лимит обычных постов не входят.
NON_POST_FORMATS = frozenset({"video", "video_map", "video_replay", "video_news", "article"})
VIDEO_ROTATION = ("video", "video_map", "video_replay")


def _video_allowed(fmt: str) -> bool:
    """Одно видео на все видео-форматы раз в VIDEO_MIN_GAP_HOURS; обычные форматы идут по очереди."""
    if queue_manager.seconds_since_last_post("video_any") < config.VIDEO_MIN_GAP_HOURS * 3600:
        return False
    if fmt in VIDEO_ROTATION:
        return VIDEO_ROTATION[int(queue_manager._get("video_rot") or 0) % len(VIDEO_ROTATION)] == fmt
    return True


def _video_published(fmt: str) -> None:
    queue_manager.set_last_post_time("video_any")
    if fmt in VIDEO_ROTATION:
        queue_manager._set("video_rot", int(queue_manager._get("video_rot") or 0) + 1)


def _square_slot_available(spacing_minutes: float | None = None, check_cap: bool = True, fmt: str | None = None) -> bool:
    """Общий "антидребезг" между ЛЮБЫМИ двумя постами в Binance Square -
    см. config.MIN_SQUARE_POST_SPACING_MINUTES. Вызывать в начале КАЖДОЙ
    try_publish_*, которая может опубликовать что-то в Square, сразу
    после проверки собственного (индивидуального для формата) окна, но
    ДО генерации текста/картинки - чтобы не тратить Groq-вызовы на
    контент, который всё равно не опубликуется в этом тике.

    НЕ считается сбоем (не двигает retry-backoff) - это ожидаемая,
    штатная причина подождать: просто что-то ДРУГОЕ было опубликовано
    в Square совсем недавно, а не то, что публикация именно ЭТОГО
    формата не удалась. Собственный таймер формата (last_post_time)
    тоже НЕ трогаем - иначе полноценное окно этого формата "сгорело" бы
    впустую только из-за неудачного совпадения по времени с другим
    форматом; на следующем тике try_publish_* просто попробует снова."""
    if queue_manager.seconds_since_last_post("square_global") < (config.MIN_SQUARE_POST_SPACING_MINUTES if spacing_minutes is None else spacing_minutes) * 60:
        return False
    hour = time.gmtime().tm_hour
    if not (config.SQUARE_ACTIVE_HOUR_START_UTC <= hour < config.SQUARE_ACTIVE_HOUR_END_UTC):
        return False
    if peer.seconds_since_last_post() < config.PEER_SPACING_MINUTES * 60:
        return False            # второй аккаунт только что опубликовал: не ставим посты в одну минуту
    if not check_cap:
        return True
    now = time.time()
    log = queue_manager._get("square_post_log") or []
    done = _posts_counted_today(log, now)
    if done >= config.SQUARE_MAX_POSTS_PER_DAY:
        return False
    if fmt and not format_priority.allowed(fmt, _posts_today_list(log, now), config.SQUARE_MAX_POSTS_PER_DAY - done, now):
        return False     # слот зарезервирован под формат важнее (format_priority.py)
    return True


def _posts_today_list(log: list, now: float) -> list:
    day_start = now - now % 86400
    start, end = config.SQUARE_ACTIVE_HOUR_START_UTC, config.SQUARE_ACTIVE_HOUR_END_UTC
    return [p for p in log if p.get("ts", 0) >= day_start and p.get("fmt") not in NON_POST_FORMATS
            and start <= time.gmtime(p.get("ts", 0)).tm_hour < end]


def _posts_counted_today(log: list, now: float) -> int:
    """Посты текущих суток UTC внутри активного окна. Скользящие 24 часа не годятся: при утреннем окне вчерашние утренние посты
    и ночные срочные новости (вне окна) съедали сегодняшние слоты, и бот молчал всё окно (30.11: два поста из четырёх)."""
    day_start = now - now % 86400
    start, end = config.SQUARE_ACTIVE_HOUR_START_UTC, config.SQUARE_ACTIVE_HOUR_END_UTC
    return sum(1 for p in log if p.get("ts", 0) >= day_start and p.get("fmt") not in NON_POST_FORMATS
               and start <= time.gmtime(p.get("ts", 0)).tm_hour < end)


def _record_publish_error(fmt: str, error) -> None:
    """Последние ошибки публикации в Square - в базу (до 30 штук), чтобы причину
    можно было прочитать из bot_state.db, не открывая логи GitHub Actions."""
    try:
        log = queue_manager._get("publish_errors", [])
        log.append({"ts": int(time.time()), "fmt": fmt, "error": str(error)[:300]})
        queue_manager._set("publish_errors", log[-30:])
    except Exception:
        logger.warning("Не удалось записать ошибку публикации", exc_info=True)


def _post(fmt: str, *args, **kwargs):
    """binance_publisher.publish_post + метка формата для журнала публикаций."""
    if config.PROFILE == "b":
        _t = args[0] if args and isinstance(args[0], str) else kwargs.get("text")
        if isinstance(_t, str) and peer.clashes(_t, 12):
            logger.info("Пост %s пропущен: основной аккаунт недавно писал о той же монете", fmt)
            return {"status": "duplicate_skipped"}
    binance_publisher.tag_format(fmt)
    if config.EMOJI_ACCENT_ENABLED:
        try:
            hist = list(queue_manager._get("accent_log") or [])
            txt = args[0] if args and isinstance(args[0], str) else kwargs.get("text")
            use = isinstance(txt, str) and emoji_accent.should_apply(fmt, hist)
            if use:
                new_txt = emoji_accent.apply(fmt, txt)
                if args and isinstance(args[0], str):
                    args = (new_txt,) + tuple(args[1:])
                else:
                    kwargs["text"] = new_txt
            if isinstance(txt, str) and fmt not in emoji_accent.NEVER:
                queue_manager._set("accent_log", (hist + [bool(use)])[-8:])
        except Exception:
            logger.exception("Эмодзи-акцент не применён")
    if args and isinstance(args[0], str):
        args = (numfmt.fix_minus(args[0]),) + tuple(args[1:])
    elif isinstance(kwargs.get("text"), str):
        kwargs["text"] = numfmt.fix_minus(kwargs["text"])
    if config.BRAND_ENABLED:
        if args and isinstance(args[0], str):
            args = (brand.tag_text(args[0]),) + tuple(args[1:])
        elif isinstance(kwargs.get("text"), str):
            kwargs["text"] = brand.tag_text(kwargs["text"])
        imgs = kwargs.get("image_paths")
        if imgs:
            kwargs["image_paths"] = [theme.recolor_file(brand.stamp(p, fmt)) for p in imgs]
    result = binance_publisher.publish_post(*args, **kwargs)
    if isinstance(result, dict) and result.get("status") == "duplicate_skipped":
        return result   # дубль не публикуем и не кросспостим
    _maybe_crosspost(fmt, args[0] if args else kwargs.get("text", ""), kwargs.get("image_paths"))
    return result


def _maybe_crosspost(fmt: str, text: str, image_paths) -> None:
    """Дублирует пост нового формата в Telegram и Bluesky (с обычной случайной
    задержкой). Любая ошибка здесь не должна ломать уже состоявшуюся публикацию."""
    if fmt not in config.CROSSPOST_FORMATS or not text:
        return
    try:
        image = image_paths[0] if image_paths else None
        tickers = re.findall(r"\$([A-Z0-9]{2,10})", text)
        # RSI-экстремумы в Telegram уходят мгновенно (try_send_rsi_telegram): отложенный дубль не нужен
        instant = fmt == "rsi_extreme" and config.RSI_TG_ENABLED
        _schedule_crossposts(text, text, image, tickers[0] if tickers else None, None, None, no_teaser=True, skip_telegram=instant)
    except Exception:
        logger.exception("Не удалось поставить кросспост формата %s в очередь", fmt)


def _coin_chart(ticker: str, days: int, expected_price: float | None = None):
    """График монеты для поста (Square любит картинки). None при любой
    проблеме: пост тогда уходит без картинки."""
    try:
        return chart_generator.generate_chart_image(ticker, days=days, expected_price=expected_price)
    except Exception:
        logger.exception("Не удалось построить график %s для поста", ticker)
        return None


def try_publish_market_digest() -> None:
    """Формат "Срез рынка" (Square): по слотам времени суток, а не по
    таймеру "каждые N часов" - утренний/вечерний обзор читают в привычное
    время. Слот публикуется один раз; при сбое повтор через backoff."""
    if not config.MARKET_DIGEST_ENABLED:
        return
    now = market_digest.now_utc()
    slot = market_digest.due_slot(
        now, config.MARKET_DIGEST_HOURS_UTC, queue_manager._get("market_digest_done"),
    )
    if slot is None:
        return
    if not queue_manager.should_retry_now("market_digest"):
        return
    if not _square_slot_available(fmt="market_digest"):
        return

    data = market_digest.fetch_movers()
    if data is None:
        _record_publish_error("market_digest", "нет данных для среза (fetch_movers вернул None)")
        queue_manager.set_retry_backoff("market_digest", 0.5)
        return
    result = None
    card = post_cards.digest_card(data, slot)
    for compact in (False, True):
        text = market_digest.build_digest_text(data, slot, compact=compact)
        try:
            result = _post("digest", text, image_paths=[card] if card else None)
            break
        except binance_publisher.PublishError as e:
            logger.error("Ошибка публикации 'Срез рынка' (%s): %s", "короткий" if compact else "полный", e)
            _record_publish_error("market_digest_compact" if compact else "market_digest", e)
    if result is None:
        queue_manager.set_retry_backoff("market_digest", 0.5)
        return

    logger.info("Опубликовано (Срез рынка, слот %02d UTC): %s", slot, result)
    queue_manager._set("market_digest_done", market_digest.slot_key(now, slot))
    queue_manager.set_last_post_time("market_digest")
    queue_manager.set_last_post_time("square_global")


def try_publish_square_question() -> None:
    """Вопрос аудитории в Square (без LLM): раз в SQUARE_QUESTION_INTERVAL_HOURS."""
    if not config.SQUARE_QUESTION_ENABLED:
        return
    if queue_manager.seconds_since_last_post("square_question") < config.SQUARE_QUESTION_INTERVAL_HOURS * 3600:
        return
    if not queue_manager.should_retry_now("square_question"):
        return
    if not _square_slot_available(fmt="square_question"):
        return
    text, ticker = square_question.pick_question(queue_manager._get("square_question_last"))
    text = square_question.enrich(text, ticker, mover_setups.fetch_klines(ticker, "1h", 24), mover_setups._px)
    chart = _coin_chart(ticker, 7)
    try:
        result = _post("question", text, image_paths=[chart] if chart else None)
    except binance_publisher.PublishError as e:
        logger.error("Ошибка публикации вопроса в Square: %s", e)
        _record_publish_error("square_question", e)
        queue_manager.set_retry_backoff("square_question", 1)
        return
    logger.info("Опубликован вопрос аудитории в Square: %s", result)
    queue_manager._set("square_question_last", text.split("\n\n")[0])
    queue_manager.set_last_post_time("square_question")
    queue_manager.set_last_post_time("square_global")


def try_publish_trend_breakout() -> None:
    """"Пробой 20 дней" (trend_breakout.py): обновляет позиции раз в 4 часа и
    публикует по одному событию (вход или итог сделки) за тик."""
    if not config.TREND_BREAKOUT_ENABLED:
        return
    try:
        trend_breakout.run_cycle()
    except Exception:
        logger.exception("Ошибка цикла 'Пробой 20 дней' - пропускаю до следующего тика")
        return
    try:
        trend_breakout.maybe_queue_update()
    except Exception:
        logger.exception("Не удалось поставить в очередь сводку по открытым идеям")
    evs = trend_breakout.pending_events()
    if not evs:
        return
    if not queue_manager.should_retry_now("trend_breakout") or not _square_slot_available(fmt="trend_breakout"):
        return
    charts = [c for c in (trend_breakout.build_chart(e) for e in evs) if c]
    try:
        result = _post("breakout", trend_breakout.build_group_text(evs), image_paths=charts or None)
    except binance_publisher.PublishError as e:
        logger.error("Ошибка публикации 'Пробой 20 дней': %s", e)
        _record_publish_error("trend_breakout", e)
        queue_manager.set_retry_backoff("trend_breakout", 1)
        return
    logger.info("Опубликовано (Пробой 20 дней, %s: %s): %s", evs[0]["kind"], ",".join(e["ticker"] for e in evs), result)
    trend_breakout.mark_posted(evs)
    queue_manager.set_last_post_time("square_global")


def _trade_idea_text(setup: dict, rsi: dict | None = None) -> str:
    """Текст идеи (вход/стоп/цель) в одном из тонов; тон подряд не повторяется."""
    last = queue_manager._get("trade_idea_last_tone")
    tone = trade_idea.pick_tone(setup["ticker"], last, rsi["kind"] if rsi else None)
    queue_manager._set("trade_idea_last_tone", tone)
    return trade_idea.build_text(setup, tone, rsi=rsi)


def _mover_setup_chart(setup: dict, title: str | None = None, palette: str | None = None):
    """График сетапа: часовые свечи + линии входа/стопа/цели. None при сбое."""
    try:
        bars = mover_setups.fetch_klines(setup["ticker"], "1h", 72)
        if len(bars) < 20:
            return None
        candles = [{"open_time": b[0], "open": b[1], "high": b[2], "low": b[3], "close": b[4],
                    "volume": b[5] if len(b) > 5 else 0.0} for b in bars]
        return chart_generator.generate_trade_chart(
            setup["ticker"], candles, entry=setup["entry"], stop=setup["stop"], target=setup["target"],
            title=title or f"{'Counter-trend' if setup.get('mode') == 'fade' else 'Momentum'} {setup['side']} idea", suffix="_mover", tf_label="1h",
            sketch_side=setup["side"], palette=palette)
    except Exception:
        logger.exception("Не удалось построить график сетапа %s", setup.get("ticker"))
        return None


def _mover_levels_chart(lv: dict):
    """График поста "уровни": 72 часовые свечи, суточные максимум/минимум, текущая цена, пометки от руки."""
    try:
        bars = mover_setups.fetch_klines(lv["ticker"], "1h", 72)
        if len(bars) < 30:
            return None
        candles = [{"open_time": b[0], "open": b[1], "high": b[2], "low": b[3], "close": b[4],
                    "volume": b[5] if len(b) > 5 else 0.0} for b in bars]
        return chart_generator.generate_trade_chart(
            lv["ticker"], candles, entry=lv["price"], title=(f"{lv['fast_pct']:+.1f}% in {lv['fast_min']}m" if lv.get("fast_pct") is not None else f"24h move {lv['pct24']:+.1f}%"), suffix="_levels",
            tf_label="1h", entry_label="Now",
            extra_levels=[(lv["hi"], "Breakout", "#FCD535"), (lv["lo"], "Breakdown", "#F6465D"),
                          (lv["up_ext"], "Up area", "#FFF1B8"), (lv["dn_ext"], "Down area", "#FF9AA8")],
            sketch_levels={"now": lv["price"]})
    except Exception:
        logger.exception("Не удалось построить график уровней %s", lv.get("ticker"))
        return None


def _mover_result_chart(c: dict):
    """График закрытой идеи: вход, стоп, цель и точка выхода. None при сбое."""
    try:
        bars = mover_setups.fetch_klines(c["ticker"], "1h", 72)
        if len(bars) < 20:
            return None
        candles = [{"open_time": b[0], "open": b[1], "high": b[2], "low": b[3], "close": b[4],
                    "volume": b[5] if len(b) > 5 else 0.0} for b in bars]
        entry_t = int(c["t0"] * 1000)
        exit_t = int(c.get("closed_t", time.time()) * 1000)
        word = {"target": "Target hit", "stop": "Stopped out", "time": "Closed after 24h"}.get(c["outcome"], "Closed")
        return chart_generator.generate_trade_chart(
            c["ticker"], candles, entry=c["entry"], stop=c["stop"], target=c["target"], exit_price=c["exit"],
            title=f"{word}: {c['net']:+.2f}% after fees", entry_t=entry_t, exit_t=exit_t,
            suffix="_mover_result", tf_label="1h")
    except Exception:
        logger.exception("Не удалось построить график итога идеи %s", c.get("ticker"))
        return None


MOVER_RESULT_MAX_PER_DAY = 3


def try_publish_mover_result() -> None:
    """Итог закрытой идеи (цель / стоп / 24ч) - публикуем и прибыльные, и убыточные.
    Заодно продвигаем открытые идеи."""
    if not config.MOVER_SETUPS_ENABLED:
        return
    try:
        mover_setups.advance()
    except Exception:
        logger.exception("Сетапы: ошибка проверки открытых идей")
        return
    c = mover_setups.pending_result()
    if c is None or not queue_manager.should_retry_now("mover_result"):
        return
    today = time.time() - time.time() % 86400
    if sum(1 for p in (queue_manager._get("square_post_log") or []) if p.get("fmt") == "mover_result" and p.get("ts", 0) >= today) >= MOVER_RESULT_MAX_PER_DAY:
        return
    # Итоги (и плюсовые, и минусовые) - основа доверия: не конкурируют с общим дневным лимитом, но окно и пауза между постами действуют.
    if not _square_slot_available(check_cap=False, fmt="mover_result"):
        return
    text = trade_review.build(c)
    chart = _mover_result_chart(c)
    try:
        result = _post("mover_result", text, image_paths=[chart] if chart else None)
    except binance_publisher.PublishError as e:
        logger.error("Ошибка публикации итога идеи: %s", e)
        _record_publish_error("mover_result", e)
        queue_manager.set_retry_backoff("mover_result", 1)
        return
    logger.info("Опубликовано (итог идеи %s %s): %s", c["ticker"], c["outcome"], result)
    mover_setups.mark_result_posted(c["closed_t"])
    queue_manager.set_last_post_time("square_global")


def _try_story_card(rows: list, log: dict, now: float) -> bool:
    """Карточка-разбор монеты с самым аномальным объёмом вместо обычного "горячего" поста. True - пост вышел (или сбой публикации
    обработан) и обычный путь не нужен. Проверка кандидатов не чаще раза в STORY_CARD_PROBE_MINUTES (лишние запросы свечей)."""
    if not config.STORY_CARD_ENABLED or config.SQUARE_TEMPLATE_LANG != "en":
        return False
    if now - (queue_manager._get("story_card_probe") or 0) < config.STORY_CARD_PROBE_MINUTES * 60:
        return False
    queue_manager._set("story_card_probe", now)
    recent = " ".join(p.get("head", "") for p in (queue_manager._get("square_post_log") or []) if now - p.get("ts", 0) < 24 * 3600)
    recent += " " + peer.recent_heads(24)
    btc = next((float(r["priceChangePercent"]) for r in rows if r.get("symbol") == "BTCUSDT"), None)
    story = None
    for ticker, row in story_card.shortlist(rows, recent, log, now):
        story = story_card.analyze(ticker, row, mover_setups.fetch_klines(ticker, "1h", 120), mover_setups.fetch_klines(ticker, "1d", 46), btc)
        if story:
            break
    if story is None:
        return False
    try:
        (config.BASE_DIR / "charts").mkdir(exist_ok=True)
        chart = story_card.render(story, config.BASE_DIR / "charts" / f"{story['ticker']}_story.png")
        result = _post("story_card", story_card.build_text(story), image_paths=[chart])
    except binance_publisher.PublishError as e:
        logger.error("Ошибка публикации 'Market story': %s", e)
        _record_publish_error("story_card", e)
        queue_manager.set_retry_backoff("hot_mover", 1)
        return True
    except Exception:
        logger.exception("Market story: сбой построения карточки, публикую обычный пост")
        return False
    logger.info("Опубликовано (Market story %s %+.1f%%, объём %.1fx): %s", story["ticker"], story["pct"], story["vol_x"], result)
    log[story["ticker"]] = now
    queue_manager._set("hot_mover_log", log)
    queue_manager.set_last_post_time("square_global")
    return True


def try_publish_hot_mover() -> None:
    """Событийный пост (Square): монета из белого списка резко двинулась - за сутки ИЛИ за
    последний ~час (быстрый детектор: снимки цен каждый тик). Не чаще HOT_MOVER_MAX_PER_DAY в
    сутки и не по одной монете чаще раза в сутки. Срочный пост не ждёт общего интервала между
    постами (только HOT_MOVER_SPACING_MINUTES)."""
    if not config.HOT_MOVER_ENABLED:
        return
    now = time.time()
    rows = market_digest.fetch_ticker_rows()
    if rows is None:
        return
    snaps = queue_manager._get("price_snaps") or []
    fast = market_digest.fast_changes(rows, snaps, now)
    queue_manager._set("price_snaps", market_digest.update_snapshots(rows, now, snaps))
    if not queue_manager.should_retry_now("hot_mover"):
        return
    if queue_manager.seconds_since_last_post("square_global") < config.HOT_MOVER_SPACING_MINUTES * 60:
        return
    log = {t: ts for t, ts in (queue_manager._get("hot_mover_log") or {}).items() if now - ts < 86400}
    if len(log) >= config.HOT_MOVER_MAX_PER_DAY:
        return
    if _try_story_card(rows, log, now):
        return
    ev = market_digest.pick_hot_event(rows, recent=log, now_ts=now, min_pct=config.HOT_MOVER_MIN_PCT,
                                      fast=fast, fast_pct=config.HOT_FAST_PCT)
    if ev is None:
        return
    ticker, price, pct = ev["ticker"], ev["price"], ev["pct24"]
    fp, fm = ev["fast_pct"], ev["fast_min"]
    setup = levels = None
    if config.SQUARE_TEMPLATE_LANG == "en":
        if config.MOVER_SETUPS_ENABLED and mover_setups.eligible("momentum", pct) and random.random() < config.TRADE_IDEA_SHARE:
            setup = mover_setups.build_setup(ticker, price, pct, mover_setups.fetch_klines(ticker, "1h", 60))
        if setup is None:
            levels = mover_levels.build_levels(ticker, price, pct, mover_setups.fetch_klines(ticker, "1h", 72),
                                               fast_pct=fp, fast_min=fm)
    if setup:
        text = _trade_idea_text(setup)
        chart = _mover_setup_chart(setup)
    elif levels:
        text = mover_levels.build_text(levels)
        chart = _mover_levels_chart(levels)
    else:
        text = market_digest.build_hot_text(ticker, price, pct, fast_pct=fp, fast_min=fm)
        chart = _coin_chart(ticker, 2, expected_price=price)
    try:
        result = _post("hot_mover", text, image_paths=[chart] if chart else None)
    except binance_publisher.PublishError as e:
        logger.error("Ошибка публикации 'Горячая монета': %s", e)
        _record_publish_error("hot_mover", e)
        queue_manager.set_retry_backoff("hot_mover", 1)
        return
    logger.info("Опубликовано (Горячая монета %s 24ч %+.1f%%, быстро %s): %s", ticker, pct, fp, result)
    if setup:
        bars_sh = mover_setups.fetch_klines(ticker, "1h", 60)
        mover_setups.register_with_shadows(setup, mover_setups.build_shadows(ticker, price, pct, bars_sh, None, "momentum"), now)
    if levels:
        fl = [f for f in (queue_manager._get("mover_followups") or []) if now - f["ts"] < 48 * 3600]
        fl.append(micro_moments.followup_record(ev, levels, now))
        queue_manager._set("mover_followups", fl[-10:])
    log[ticker] = now
    queue_manager._set("hot_mover_log", log)
    queue_manager.set_last_post_time("square_global")
    _telegram_mover_poll(ticker, fp if fp is not None else pct, fm, price)


def _telegram_mover_poll(ticker: str, pct: float, minutes: int | None, price: float | None = None) -> None:
    """Нативный опрос (кнопки) в Telegram про только что вышедшую монету - не чаще
    TELEGRAM_MOVER_POLL_MIN_GAP_HOURS. Square API опросы не поддерживает, поэтому только Telegram."""
    if not telegram_publisher.is_configured():
        return
    if queue_manager.seconds_since_last_post("telegram_mover_poll") < config.TELEGRAM_MOVER_POLL_MIN_GAP_HOURS * 3600:
        return
    window = "in the last hour" if minutes is None or 50 <= minutes <= 70 else f"in the last {minutes} min"
    if minutes is None:
        window = "in 24h"
    q = f"{ticker} is {pct:+.1f}% {window}. Where will it be in 24 hours?"
    options = ["Higher", "Lower", "About the same", "Just watching"]
    try:
        res = telegram_publisher.publish_poll(q, options)
    except telegram_publisher.TelegramPublishError as e:
        logger.warning("Опрос про монету в Telegram не удался: %s", e)
        return
    queue_manager.set_last_post_time("telegram_mover_poll")
    if price and isinstance(res, dict) and res.get("message_id"):
        polls = [p for p in (queue_manager._get(crowd.KEY_POLLS) or []) if time.time() - p["ts"] < 72 * 3600]
        polls.append({"mid": res["message_id"], "ticker": ticker, "price": price, "ts": time.time(), "done": False})
        queue_manager._set(crowd.KEY_POLLS, polls[-10:])


def _crosspost_video(caption: str, mp4, poster, duration: float) -> None:
    """Видео дублируется в Telegram и Bluesky сразу (без отложенной очереди: файл слишком большой для хранения в БД).
    Каждая площадка независима, любая ошибка только логируется."""
    if not config.VIDEO_CROSSPOST_ENABLED:
        return
    if telegram_publisher.is_configured():
        try:
            telegram_publisher.publish_video(caption, Path(mp4), Path(poster) if poster else None, duration)
        except Exception as e:
            logger.warning("Видео в Telegram не отправлено: %s", e)
    if bluesky_publisher.is_configured():
        try:
            bluesky_publisher.publish_video(caption, mp4)
        except Exception as e:
            logger.warning("Видео в Bluesky не отправлено: %s", e)


def try_publish_video() -> None:
    """Раз в сутки: 15-секундное видео с реальными данными рынка (эксперимент). Любая проблема (нет ffmpeg,
    ошибка API видео) просто откладывает попытку: текстовые посты это не затрагивает."""
    if not config.VIDEO_ENABLED:
        return
    now = event_posts.now_utc()
    today = now.strftime("%Y-%m-%d")
    if now.hour < config.VIDEO_HOUR_UTC or now.hour - config.VIDEO_HOUR_UTC > 5:
        return
    if queue_manager._get("video_done") == today or not _video_allowed("video"):
        return
    if not queue_manager.should_retry_now("video") or not _square_slot_available(40, check_cap=False, fmt="video"):
        return
    data = market_digest.fetch_movers()
    if data is None:
        queue_manager.set_retry_backoff("video", 0.5)
        return
    fng = event_posts.fetch_fng()
    import video_post
    out = Path("charts") / "market_video.mp4"
    dur = 15.0
    try:
        mp4 = poster = None
        if config.VIDEO_VOICE_ENABLED:
            try:
                import video_voice
                mp4, poster, dur, _voiced = video_voice.render_market(data, fng, out, ts=now)
            except Exception:
                logger.exception("Видео: озвучка не удалась, собираю тихую версию")
                mp4 = None
        if mp4 is None:
            dur = 15.0
            mp4, poster = video_post.render(data, fng, out, ts=now)
    except Exception as e:
        logger.error("Видео: не удалось собрать ролик: %s", e)
        queue_manager.set_retry_backoff("video", 3)
        return
    text = video_post.build_caption(data, fng)
    try:
        binance_publisher.tag_format("video")
        result = binance_publisher.publish_video(text, mp4, dur, poster)
    except binance_publisher.PublishError as e:
        logger.error("Ошибка публикации видео: %s", e)
        _record_publish_error("video", e)
        queue_manager.set_retry_backoff("video", 3)
        return
    logger.info("Опубликовано видео: %s", result)
    if isinstance(result, dict) and result.get("status") != "duplicate_skipped":
        _crosspost_video(text, mp4, poster, dur)
    _video_published("video")
    queue_manager._set("video_done", today)


def _publish_video_kind(fmt: str, hour: int, parity: int, build) -> None:
    """Общий каркас дополнительных видео: свой слот-час, чётные/нечётные сутки, откат при любой ошибке.
    build(now) -> (mp4, poster, caption) или None, если данных нет."""
    if not config.VIDEO_ENABLED:
        return
    now = event_posts.now_utc()
    today = now.strftime("%Y-%m-%d")
    if not (hour <= now.hour <= hour + 4) or not _video_allowed(fmt):
        return
    if queue_manager._get(f"{fmt}_done") == today or not queue_manager.should_retry_now(fmt) or not _square_slot_available(40, check_cap=False, fmt="_publish_video_kind"):
        return
    try:
        built = build(now)
    except Exception as e:
        logger.error("Видео %s: не удалось собрать: %s", fmt, e)
        queue_manager.set_retry_backoff(fmt, 3)
        return
    if built is None:
        queue_manager.set_retry_backoff(fmt, 0.5)
        return
    mp4, poster, caption = built[:3]
    dur = built[3] if len(built) > 3 else 12.0
    try:
        binance_publisher.tag_format(fmt)
        result = binance_publisher.publish_video(caption, mp4, dur, poster)
    except binance_publisher.PublishError as e:
        logger.error("Ошибка публикации видео %s: %s", fmt, e)
        _record_publish_error(fmt, e)
        queue_manager.set_retry_backoff(fmt, 3)
        return
    logger.info("Опубликовано видео %s: %s", fmt, result)
    if isinstance(result, dict) and result.get("status") != "duplicate_skipped":
        _crosspost_video(caption, mp4, poster, dur)
    _video_published(fmt)
    queue_manager._set(f"{fmt}_done", today)


def try_publish_video_map() -> None:
    def build(now):
        import video_post, site_heatmap
        rows = market_digest.fetch_ticker_rows()
        if not rows:
            return None
        tiles = [(r["sym"], r["pct"], r["vol"]) for r in site_heatmap.top_rows(rows, coin_whitelist.allowed_tickers(), 12)]
        if len(tiles) < 6:
            return None
        out = Path("charts") / "map_video.mp4"
        mp4, dur = None, 12.0
        if config.VIDEO_VOICE_ENABLED:
            try:
                import video_voice
                mp4, poster, dur, _v = video_voice.render_map(tiles, out, ts=now)
            except Exception:
                logger.exception("Видео-карта: озвучка не удалась, собираю тихую версию")
                mp4 = None
        if mp4 is None:
            dur = 12.0
            mp4, poster = video_post.render_map(tiles, out, ts=now)
        return mp4, poster, video_post.map_caption(tiles), dur
    _publish_video_kind("video_map", config.VIDEO_MAP_HOUR_UTC, 0, build)


def try_publish_video_replay() -> None:
    def build(now):
        import video_post
        data = market_digest.fetch_movers()
        if not data or not (data.get("gainers") or data.get("losers")):
            return None
        cands = (data.get("gainers") or [])[:1] + (data.get("losers") or [])[:1]
        ticker = max(cands, key=lambda c: abs(c[2]))[0]
        bars = mover_setups.fetch_klines(ticker, "1h", 24)
        if len(bars) < 20:
            return None
        out = Path("charts") / "replay_video.mp4"
        mp4, dur = None, 12.0
        if config.VIDEO_VOICE_ENABLED:
            try:
                import video_voice
                mp4, poster, dur, _v = video_voice.render_replay(ticker, bars, out, ts=now)
            except Exception:
                logger.exception("Видео-реплей: озвучка не удалась, собираю тихую версию")
                mp4 = None
        if mp4 is None:
            dur = 12.0
            mp4, poster = video_post.render_replay(ticker, bars, out, ts=now)
        return mp4, poster, video_post.replay_caption(ticker, bars), dur
    _publish_video_kind("video_replay", config.VIDEO_REPLAY_HOUR_UTC, 1, build)


def try_publish_mover_followup() -> None:
    """Через 6-30 часов возвращаемся к монете из поста про скачок: что стало с показанными уровнями.
    Публикуем итог независимо от того, сработала ли карта. Не чаще 2 раз в сутки."""
    if not config.HOT_MOVER_ENABLED or config.SQUARE_TEMPLATE_LANG != "en":
        return
    now = time.time()
    fl = queue_manager._get("mover_followups") or []
    if not fl or not queue_manager.should_retry_now("mover_followup") or not _square_slot_available(fmt="mover_followup"):
        return
    done_24h = [f for f in fl if f.get("done") and now - f.get("done_ts", 0) < 86400]
    if len(done_24h) >= 2:
        return
    rec = next((f for f in fl if micro_moments.followup_due(f, now)), None)
    if rec is None:
        return
    price = market_digest.fetch_price(rec["ticker"])
    if price is None:
        return
    text = micro_moments.followup_text(rec, price, mover_setups._px)
    chart = _coin_chart(rec["ticker"], 2, expected_price=price)
    try:
        result = _post("mover_followup", text, image_paths=[chart] if chart else None)
    except binance_publisher.PublishError as e:
        logger.error("Ошибка публикации итога по монете: %s", e)
        _record_publish_error("mover_followup", e)
        queue_manager.set_retry_backoff("mover_followup", 1)
        return
    logger.info("Опубликован итог по %s: %s", rec["ticker"], result)
    rec["done"], rec["done_ts"] = True, now
    queue_manager._set("mover_followups", fl)
    queue_manager.set_last_post_time("square_global")


def try_publish_fng_post() -> None:
    """"Индекс страха и жадности" - раз в сутки после FNG_HOUR_UTC."""
    if not config.FNG_ENABLED:
        return
    now = event_posts.now_utc()
    today = now.strftime("%Y-%m-%d")
    if now.hour < config.FNG_HOUR_UTC or now.hour - config.FNG_HOUR_UTC > 6:
        return
    if queue_manager._get("fng_done") == today:
        return
    if not queue_manager.should_retry_now("fng") or not _square_slot_available(fmt="fng_post"):
        return
    data = event_posts.fetch_fng()
    if data is None:
        queue_manager.set_retry_backoff("fng", 0.5)
        return
    text = event_posts.build_fng_text(data)
    card = post_cards.fng_card(data)
    try:
        result = _post("fear_greed", text, image_paths=[card] if card else None)
    except binance_publisher.PublishError as e:
        logger.error("Ошибка публикации 'Индекс страха и жадности': %s", e)
        _record_publish_error("fng", e)
        queue_manager.set_retry_backoff("fng", 1)
        return
    logger.info("Опубликовано (Индекс страха и жадности %s): %s", data["value"], result)
    queue_manager._set("fng_done", today)
    queue_manager.set_last_post_time("square_global")


def try_publish_news_radar() -> None:
    """Новости + события Binance: заголовок с ценой за 24ч или сводка объявлений."""
    if not config.NEWS_RADAR_ENABLED:
        return
    if not queue_manager.should_retry_now("news_radar") or not _square_slot_available(fmt="news_radar"):
        return
    now = time.time()
    state = queue_manager._get("news_radar_state") or {}
    seen_codes, seen_news = set(state.get("codes", [])), set(state.get("news", []))
    news_due = queue_manager.seconds_since_last_post("news_move") >= config.NEWS_MOVE_MIN_INTERVAL_HOURS * 3600
    radar_due = queue_manager.seconds_since_last_post("binance_radar") >= config.NEWS_RADAR_MIN_INTERVAL_HOURS * 3600
    if not (news_due or radar_due):
        return
    binance = news_radar.fetch_binance(now)
    queue_manager._set("news_radar_status", {"ts": int(now), "status": news_radar.LAST_STATUS})
    text = fmt = key = None
    images, mark_news, mark_codes = [], None, []
    log = [p for p in (queue_manager._get("square_post_log") or []) if now - p["ts"] < 36 * 3600]
    news_posts = [p for p in log if p.get("fmt") == "news_move"]
    if len([p for p in news_posts if now - p["ts"] < 86400]) >= config.NEWS_MOVE_MAX_PER_DAY:
        news_due = False
    recent_texts = [p.get("head", "") for p in news_posts] + peer.recent_post_heads(36, ("news_move", "breaking_news"))
    cooled = {t for p in news_posts if now - p["ts"] < config.NEWS_COIN_COOLDOWN_HOURS * 3600
              for t in re.findall(r"\$([A-Z0-9]{2,10})", p.get("head", ""))}
    if not (news_due or radar_due):
        return
    if news_due:
        news = [n for n in news_radar.fetch_news(now) if n["id"] not in seen_news and not news_radar.is_repeat(n["title"], recent_texts)]
        coins = [c for c in dict.fromkeys(filter(None, (news_radar.coin_in_headline(n["title"]) for n in news)))
                 if coin_whitelist.is_allowed(c) and c not in cooled]
        pick = news_radar.pick_news_move(news, news_radar.fetch_changes(coins), seen_news, config.NEWS_MOVE_MIN_PCT) if coins else None
        if pick:
            n, ticker, pct = pick
            related = next((b for b in binance if ticker in b["tickers"]), None)
            text, fmt, key, mark_news = news_radar.build_news_text(n, ticker, pct, related, recent_heads=recent_texts), "news_move", "news_move", n["id"]
            chart = _coin_chart(ticker, 7)
            images = [chart] if chart else []
        elif config.MARKET_NEWS_ENABLED:
            mn = news_radar.pick_market_news(news, seen_news)
            btc = news_radar.fetch_changes(["BTC"]).get("BTC") if mn else None
            if mn and btc is not None:
                text, fmt, key, mark_news = news_radar.build_market_news_text(mn, btc, recent_heads=recent_texts), "news_move", "news_move", mn["id"]
                chart = _coin_chart("BTC", 2)
                images = [chart] if chart else []
    if text is None and radar_due:
        picked = news_radar.pick_radar_items(binance, seen_codes)
        if news_radar.radar_worth_posting(picked):
            changes = news_radar.fetch_changes([t for i in picked for t in i["tickers"]][:6])
            text, fmt, key = news_radar.build_radar_text(picked, changes), "binance_radar", "binance_radar"
            mark_codes = [i["code"] for i in picked]
            card = post_cards.radar_card(picked)
            images = [card] if card else []
    if text is None:
        queue_manager.set_retry_backoff("news_radar", 1)
        return
    try:
        result = _post(fmt, text, image_paths=images or None)
    except binance_publisher.PublishError as e:
        logger.error("Ошибка публикации '%s': %s", fmt, e)
        _record_publish_error("news_radar", e)
        queue_manager.set_retry_backoff("news_radar", 1)
        return
    logger.info("Опубликовано (%s): %s", fmt, result)
    if mark_news:
        seen_news.add(mark_news)
    seen_codes.update(mark_codes)
    queue_manager._set("news_radar_state", {"codes": sorted(seen_codes)[-200:], "news": sorted(seen_news)[-200:]})
    queue_manager.set_last_post_time(key)
    queue_manager.set_last_post_time("square_global")


def try_publish_weekly_brief() -> None:
    """Недельный обзор: воскресенье вечером (UTC), раз в неделю."""
    if not config.WEEKLY_BRIEF_ENABLED:
        return
    now = event_posts.now_utc()
    if now.weekday() != 6 or now.hour < config.WEEKLY_BRIEF_HOUR_UTC:
        return
    week = now.strftime("%G-W%V")
    if queue_manager._get("weekly_brief_done") == week:
        return
    if not queue_manager.should_retry_now("weekly_brief") or not _square_slot_available(fmt="weekly_brief"):
        return
    d = weekly_brief.collect(time.time())
    if not weekly_brief.enough_data(d):
        queue_manager.set_retry_backoff("weekly_brief", 1)
        return
    text = weekly_brief.build_text(d)
    card = post_cards.weekly_card(d)
    try:
        result = _post("weekly_brief", text, image_paths=[card] if card else None)
    except binance_publisher.PublishError as e:
        logger.error("Ошибка публикации недельного обзора: %s", e)
        _record_publish_error("weekly_brief", e)
        queue_manager.set_retry_backoff("weekly_brief", 1)
        return
    logger.info("Опубликовано (недельный обзор %s): %s", week, result)
    queue_manager._set("weekly_brief_done", week)
    queue_manager.set_last_post_time("square_global")


def try_publish_momentum() -> None:
    """Недельный бумажный моментум: раз в 7 дней закрывает прошлую корзину и открывает новую,
    итог и новая доска - в Square (честно, с минусами). Если пост не вышел, текст ждёт в состоянии."""
    if not config.XSMOM_ENABLED:
        return
    pending = queue_manager._get("xsmom_pending")
    if pending is None:
        try:
            event = xs_momentum.tick(time.time())
        except Exception:
            logger.exception("Моментум: ошибка расчёта")
            return
        if not event or not event.get("opened"):
            return
        pending = {"text": xs_momentum.build_text(event), "event": event, "ts": time.time()}
        queue_manager._set("xsmom_pending", pending)
    if time.time() - pending.get("ts", 0) > 36 * 3600:
        queue_manager._set("xsmom_pending", None)     # устарело - не публикуем вчерашнюю доску
        return
    if not queue_manager.should_retry_now("momentum") or not _square_slot_available(fmt="momentum"):
        return
    card = post_cards.momentum_card(pending["event"])
    try:
        result = _post("momentum", pending["text"], image_paths=[card] if card else None)
    except binance_publisher.PublishError as e:
        logger.error("Ошибка публикации моментума: %s", e)
        _record_publish_error("momentum", e)
        queue_manager.set_retry_backoff("momentum", 1)
        return
    logger.info("Опубликовано (моментум): %s", result)
    queue_manager._set("xsmom_pending", None)
    queue_manager.set_last_post_time("square_global")


def try_track_basket() -> None:
    """Раз в 6 часов дописывает точку в ряд "корзина против BTC/ETH" для страницы и обзора."""
    try:
        basket_tracker.tick(time.time())
    except Exception:
        logger.exception("Не удалось обновить ряд корзины")


def try_publish_binance_alerts() -> None:
    """Мгновенные оповещения в Telegram: делистинги и работы с сетями Binance."""
    if not config.BINANCE_ALERTS_ENABLED or not telegram_publisher.is_configured():
        return
    if not queue_manager.should_retry_now("binance_alerts"):
        return
    for code, text in binance_alerts.run_once(time.time()):
        try:
            telegram_publisher.publish_post(text)
        except telegram_publisher.TelegramPublishError as e:
            logger.warning("Оповещение Binance в Telegram не отправлено: %s", e)
            queue_manager.set_retry_backoff("binance_alerts", 0.25)
            return
        binance_alerts.mark_sent(code)
        logger.info("Оповещение Binance отправлено в Telegram: %s", code)


def try_publish_listing_report() -> None:
    """Listing Tracker: отчёт через 24ч и 7 дней после начала торгов новой монетой."""
    if not config.LISTING_TRACKER_ENABLED:
        return
    now = time.time()
    if queue_manager.seconds_since_last_post("listing_scan") >= 1800:
        listing_tracker.register(event_posts.fetch_listing_announcements(now, max_age_hours=72), now)
        queue_manager.set_last_post_time("listing_scan")
    listing_tracker.advance(now)
    ev = listing_tracker.pending_event(now)
    if ev is None or not queue_manager.should_retry_now("listing_report") or not _square_slot_available(fmt="listing_report"):
        return
    text = listing_tracker.build_text(ev, listing_tracker.summary(ev["kind"]))
    card = post_cards.listing_card(ev)
    try:
        result = _post("listing_report", text, image_paths=[card] if card else None)
    except binance_publisher.PublishError as e:
        logger.error("Ошибка публикации отчёта по листингу: %s", e)
        _record_publish_error("listing_report", e)
        queue_manager.set_retry_backoff("listing_report", 1)
        return
    logger.info("Опубликовано (отчёт по листингу %s %s): %s", ev["ticker"], ev["kind"], result)
    listing_tracker.mark_posted(ev["id"])
    queue_manager.set_last_post_time("square_global")


def try_publish_listing_announcement() -> None:
    """"Анонс Binance": свежий листинг монеты -> пост в течение нескольких часов."""
    if not config.ANNOUNCEMENTS_ENABLED:
        return
    if queue_manager.seconds_since_last_post("announcement") < config.ANNOUNCEMENTS_MIN_INTERVAL_HOURS * 3600:
        return
    if not queue_manager.should_retry_now("announcement") or not _square_slot_available(fmt="listing_announcement"):
        return
    seen = set(queue_manager._get("announcements_seen") or [])
    fresh = [a for a in event_posts.fetch_listing_announcements(time.time()) if a["code"] not in seen]
    queue_manager._set("announcements_status", {"ts": int(time.time()), "status": event_posts.LAST_STATUS})
    if not fresh:
        return
    item = fresh[0]
    try:
        result = _post("listing", event_posts.build_announcement_text(item))
    except binance_publisher.PublishError as e:
        logger.error("Ошибка публикации 'Анонс Binance': %s", e)
        _record_publish_error("announcement", e)
        queue_manager.set_retry_backoff("announcement", 1)
        return
    logger.info("Опубликовано (Анонс Binance %s): %s", item["ticker"], result)
    seen.update(a["code"] for a in fresh)  # остальные свежие считаем "прочитанными", чтобы не спамить
    queue_manager._set("announcements_seen", sorted(seen)[-100:])
    queue_manager.set_last_post_time("announcement")
    queue_manager.set_last_post_time("square_global")


def run_telegram_bot() -> None:
    """Команды и ценовые оповещения Telegram-бота (личные чаты)."""
    if not config.TELEGRAM_BOT_ENABLED or not config.TELEGRAM_BOT_TOKEN:
        return
    import telegram_bot
    fetch = {
        "klines": lambda t: mover_setups.fetch_klines(t, "1h", 30),
        "price": market_digest.fetch_price,
        "funding": lambda: funding_radar.pick(funding_radar.fetch(), {}),
        "fng": event_posts.fetch_fng,
    }
    telegram_bot.poll(fetch)
    telegram_bot.check_alerts(market_digest.fetch_price)


def fast_lane(seconds: float | None = None, interval: float | None = None) -> None:
    """После обычного тика держим запуск ещё несколько минут и опрашиваем только самое срочное (объявления
    Binance, быстрые скачки цены, срочные алерты) раз в ~45 секунд: задержка вместо 10 минут - около минуты.
    Любая ошибка внутри не прерывает цикл."""
    seconds = config.FAST_LANE_SECONDS if seconds is None else seconds
    interval = config.FAST_LANE_INTERVAL_SECONDS if interval is None else interval
    if seconds <= 0:
        return
    deadline = time.time() + seconds
    while time.time() + interval < deadline:
        time.sleep(interval)
        for fn in (try_publish_listing_announcement, try_publish_market_shock, try_publish_binance_breaking, try_publish_breaking_news, try_publish_volume_alert, try_publish_hot_mover, try_publish_rsi_alert, try_send_rsi_telegram, try_publish_binance_alerts, run_telegram_bot):
            try:
                fn()
            except Exception:
                logger.exception("Быстрая полоса: ошибка в %s", getattr(fn, "__name__", fn))


def try_publish_currency_post() -> None:
    seconds_elapsed = queue_manager.seconds_since_last_post("currency")
    min_seconds = config.MIN_POST_INTERVAL_HOURS * 3600 + queue_manager.get_jitter_seconds("currency")

    if seconds_elapsed < min_seconds:
        return  # окно публикации ещё не открылось
    if not _square_slot_available(fmt="currency_post"):
        return  # что-то другое недавно вышло в Square - подождём, окно не сгорает

    # Только "узнаваемые" монеты (coin_whitelist) - по остальным посты
    # остаются в очереди нетронутыми и не публикуются.
    pending = queue_manager.get_pending_post(
        min_score=config.MIN_SIGNAL_SCORE_TO_PUBLISH, allowed_fn=coin_whitelist.is_allowed,
    )
    if pending is None:
        logger.info(
            "Окно публикации (валюта) открыто, но в очереди нет сигнала со score > %d по монетам из белого "
            "списка - жду следующего тика.",
            config.MIN_SIGNAL_SCORE_TO_PUBLISH,
        )
        return  # нет сигнала, проходящего порог качества - публиковать нечего

    queue_index, kind, payload = pending
    logger.info("Окно публикации (валюта) открыто, тип отложенного поста: %s", kind)

    if kind == "signal":
        published = _publish_signal(payload)
    elif kind == "image":
        published = _publish_image_insight(payload)
    else:
        logger.error("Неизвестный тип отложенного поста: %s", kind)
        return

    if published:
        ticker = payload.ticker
        if kind == "signal":
            queue_manager.log_signal_history(payload)  # для еженедельной статьи - только реально опубликованное
        queue_manager.log_posted_ticker(ticker)
        queue_manager.set_last_post_time("currency")
        queue_manager.set_last_post_time("square_global")
        queue_manager.roll_new_jitter("currency", config.CURRENCY_JITTER_MINUTES * 60)
        queue_manager.clear_pending_post(queue_index)
    else:
        dropped = queue_manager.register_failed_attempt(queue_index)
        if dropped:
            logger.warning(
                "Пост (%s, %s) не опубликовался %d раза подряд - выброшен из очереди, "
                "чтобы не блокировать остальное.",
                kind, payload.ticker, queue_manager.MAX_PUBLISH_ATTEMPTS,
            )
        # иначе пост остаётся в очереди, попробуем снова на следующем тике


# ============================================================
# Формат "Экстренный" - ТОЛЬКО Bluesky (см. volatility_alert.py)
# ============================================================

def try_publish_emergency_post() -> None:
    """В отличие от остальных Bluesky-форматов - проверяется на КАЖДОМ
    тике, а не по фиксированному расписанию: у скачка волатильности нет
    предсказуемого времени, реагировать нужно как можно быстрее.
    Повторные срабатывания ограничены кулдауном
    (config.EMERGENCY_COOLDOWN_HOURS), а не джиттером."""
    if not bluesky_publisher.is_configured():
        return

    seconds_elapsed = queue_manager.seconds_since_last_post("emergency")
    if seconds_elapsed < config.EMERGENCY_COOLDOWN_HOURS * 3600:
        return
    if not queue_manager.should_retry_now("emergency"):
        return

    try:
        spike = volatility_alert.detect_market_volatility_spike()
    except Exception as e:
        logger.error("Ошибка проверки рыночной волатильности: %s", e)
        return

    if spike is None:
        return

    logger.info(
        "Обнаружен скачок волатильности рынка (%.2f%% за %dч) - генерирую экстренный пост",
        spike["pct"], spike["window_hours"],
    )

    try:
        post_text = volatility_alert.generate_emergency_post(spike)
    except groq_client.GroqRateLimited as e:
        backoff_hours = max(e.retry_after_seconds / 3600, 5 / 60)
        logger.warning("Groq rate limit на экстренном посте - жду %.1fч", backoff_hours)
        queue_manager.set_retry_backoff("emergency", backoff_hours)
        return
    except Exception as e:
        logger.error("Ошибка генерации экстренного поста: %s", e)
        queue_manager.set_retry_backoff("emergency", 1)
        return

    if post_text is None:
        queue_manager.set_retry_backoff("emergency", 1)
        return

    ok, reason = volatility_alert.validate_emergency_post(post_text, spike)
    if not ok:
        logger.error("Экстренный пост не прошёл проверку, публикация отменена: %s", reason)
        queue_manager.set_retry_backoff("emergency", 1)
        return

    try:
        bluesky_publisher.publish_post(post_text)
    except bluesky_publisher.BlueskyPublishError as e:
        logger.warning("Публикация экстренного поста в Bluesky не удалась: %s", e)
        queue_manager.set_retry_backoff("emergency", 1)
        return

    logger.info("Опубликован экстренный пост о волатильности рынка в Bluesky")
    queue_manager.set_last_post_time("emergency")


# ============================================================
# Формат 2: "opinion" - личное мнение по движению BTC
# ============================================================

def try_publish_opinion_post() -> None:
    seconds_elapsed = queue_manager.seconds_since_last_post("opinion")
    min_seconds = config.OPINION_INTERVAL_HOURS * 3600 + queue_manager.get_jitter_seconds("opinion")

    if seconds_elapsed < min_seconds:
        return
    if not queue_manager.should_retry_now("opinion"):
        return  # недавно был сбой - ждём отступ, не долбим API на каждом тике
    if not _square_slot_available(fmt="opinion_post"):
        return  # что-то другое недавно вышло в Square - подождём, окно не сгорает

    logger.info("Окно публикации (мнение) открыто - генерирую пост")

    hook_mode = post_format.pick_hook_mode(queue_manager.get_last_hook_mode())
    theme = None
    result = None
    tried: list = []
    last_theme = queue_manager.get_last_opinion_theme()
    try:
        # до 4 разных тем: берём первую, где движение достаточно заметное
        for _ in range(4):
            cand = opinion_generator.pick_theme(last_theme)
            if cand in tried:
                continue
            tried.append(cand)
            result = opinion_generator.generate_opinion_post(cand, hook_mode=hook_mode)
            if result is not None:
                theme = cand
                break
    except groq_client.GroqRateLimited as e:
        backoff_hours = max(e.retry_after_seconds / 3600, 5 / 60)
        logger.warning("Groq rate limit на посте-мнении - жду %.1fч перед следующей попыткой", backoff_hours)
        queue_manager.set_retry_backoff("opinion", backoff_hours)
        return
    except Exception as e:
        logger.error("Ошибка генерации поста-мнения: %s", e)
        queue_manager.set_retry_backoff("opinion", 1)
        return

    if result is None:
        logger.warning("Нет темы с заметным движением (пробовал %s) - пропускаю до следующего окна", tried)
        queue_manager.set_retry_backoff("opinion", 2)
        return

    post_text, allowed_numbers, headline_pct = result
    ok, reason = opinion_generator.validate_opinion_post_text(post_text, allowed_numbers)
    if not ok:
        logger.error("Пост-мнение не прошёл проверку, публикация отменена: %s", reason)
        queue_manager.set_retry_backoff("opinion", 1)
        return

    # theme - ключ opinion_generator.THEMES. Тем с ОДНИМ тикером много
    # (BTC, ETH, SOL, BNB, XRP, ADA, DOGE, AVAX, LINK, DOT) - для них тикер
    # берётся из THEMES (раньше проверялось только BTC/ETH, и посты про
    # остальные монеты уходили без $CASHTAG и #тега). "market" - корзина
    # из нескольких активов, одного тикера нет - берём общий тег.
    theme_tickers = opinion_generator.THEMES[theme]["tickers"]
    opinion_ticker = theme_tickers[0] if len(theme_tickers) == 1 else None
    square_text = post_text  # post_text без изменений уходит в Telegram/Bluesky
    if opinion_ticker:
        square_text = post_format.ensure_cashtag(post_text, opinion_ticker)
        hashtags = post_format.square_hashtags_line(opinion_ticker)
    else:
        hashtags = post_format.square_general_hashtag_line()
    binance_text = f"{square_text}\n\n{hashtags}"

    opinion_chart = _coin_chart(opinion_ticker, 3) if opinion_ticker else None
    try:
        published_result = _post("opinion", binance_text, image_paths=[opinion_chart] if opinion_chart else None)
    except binance_publisher.PublishError as e:
        logger.error("Ошибка публикации поста-мнения: %s", e)
        queue_manager.set_retry_backoff("opinion", 1)
        return

    voice_memory.record_post(post_text, theme=theme, pct=headline_pct)
    queue_manager.set_last_opinion_theme(theme)
    queue_manager.set_last_hook_mode(hook_mode)

    logger.info("Опубликовано (мнение): %s", published_result)
    _crosspost_to_telegram(post_text)
    _crosspost_to_bluesky(post_text)
    queue_manager.set_last_post_time("opinion")
    queue_manager.set_last_post_time("square_global")
    queue_manager.roll_new_jitter("opinion", config.OPINION_JITTER_HOURS * 3600)


def try_publish_news_take() -> None:
    """Формат "мнение по новости" (см. news_opinion_generator.py) -
    читает публичный новостной канал (config.NEWS_SOURCE_CHANNEL) и
    публикует авторскую реакцию, АВТОМАТИЧЕСКИ, как и остальные
    Binance Square форматы (в отличие от OKX Orbit/Bybit ByX - там нет
    API, только черновик). Выключено по умолчанию
    (config.NEWS_TAKE_ENABLED)."""
    if not config.NEWS_TAKE_ENABLED:
        return

    seconds_elapsed = queue_manager.seconds_since_last_post("news_take")
    min_seconds = news_opinion_generator.MIN_DAYS_BETWEEN_NEWS_POSTS * 86400

    if seconds_elapsed < min_seconds:
        return
    if not queue_manager.should_retry_now("news_take"):
        return  # недавно был сбой - ждём отступ, не долбим сеть на каждом тике
    if not news_opinion_generator.is_news_window_open():
        return
    if not _square_slot_available(fmt="news_take"):
        return  # что-то другое недавно вышло в Square - подождём, окно не сгорает

    logger.info("Окно новостного поста открыто - проверяю канал %s", config.NEWS_SOURCE_CHANNEL)

    try:
        result = news_opinion_generator.generate_news_take()
    except groq_client.GroqRateLimited as e:
        backoff_hours = max(e.retry_after_seconds / 3600, 5 / 60)
        logger.warning("Groq rate limit на новостном посте - жду %.1fч перед следующей попыткой", backoff_hours)
        queue_manager.set_retry_backoff("news_take", backoff_hours)
        return
    except Exception as e:
        logger.error("Ошибка генерации новостного поста: %s", e)
        queue_manager.set_retry_backoff("news_take", 1)
        return

    if result is None:
        # Нет свежей непрочитанной новости, или пост не прошёл проверку.
        # Короткий отступ (не час, как у остальных форматов) - проверка
        # канала дешёвая (просто чтение статичной страницы), а быстрее
        # заметить свежую новость - прямая рекомендация из официальных
        # материалов Binance ("rapid coverage of...macro events attracts
        # wider engagement"). Это не увеличивает ЧАСТОТУ публикаций
        # (интервал между постами не изменился), только задержку до
        # момента, когда бот заметит новую новость и сможет отреагировать.
        queue_manager.set_retry_backoff("news_take", 0.25)
        return

    post_text, source_post_id, image_path = result
    news_tickers = news_opinion_generator.detect_tickers(post_text)
    hashtags = (post_format.square_hashtags_line(news_tickers[0]) if news_tickers else None) \
        or post_format.square_general_hashtag_line()
    binance_text = f"{post_text}\n\n{hashtags}"

    try:
        published_result = _post(
            "news_take", binance_text, image_paths=[image_path] if image_path else None,
        )
    except binance_publisher.PublishError as e:
        logger.error("Ошибка публикации новостного поста: %s", e)
        queue_manager.set_retry_backoff("news_take", 1)
        return

    voice_memory.record_post(post_text)
    news_opinion_generator.mark_news_post_used(source_post_id)

    logger.info("Опубликовано (новость): %s", published_result)
    _crosspost_to_telegram(post_text)
    _crosspost_to_bluesky(post_text)
    queue_manager.set_last_post_time("news_take")
    queue_manager.set_last_post_time("square_global")


# ============================================================
# Формат "Хот-тейк" - ТОЛЬКО Bluesky (см. hot_take_generator.py)
# ============================================================

# ============================================================
# Формат "А что если?" - ТОЛЬКО Binance Square
# (см. hypothetical_generator.py)
# ============================================================

def try_publish_hypothetical_post() -> None:
    """Шуточный/развлекательный формат по запросу пользователя (см.
    hypothetical_generator.py) - как и binance_promo, публикует ТОЛЬКО
    на Binance Square, без кросспоста. Гейтинг - как у новостного
    формата (редко, раз в несколько дней), а не как у promo/opinion
    (часто, по интервалу+джиттеру) - см. hypothetical_generator.
    MIN_DAYS_BETWEEN_HYPOTHETICAL_POSTS."""
    if not config.HYPOTHETICAL_ENABLED:
        return
    seconds_elapsed = queue_manager.seconds_since_last_post("hypothetical")
    min_seconds = hypothetical_generator.MIN_DAYS_BETWEEN_HYPOTHETICAL_POSTS * 86400

    if seconds_elapsed < min_seconds:
        return
    if not queue_manager.should_retry_now("hypothetical"):
        return  # недавно был сбой - ждём отступ, не долбим API на каждом тике
    if not _square_slot_available(fmt="hypothetical_post"):
        return  # что-то другое недавно вышло в Square - подождём, окно не сгорает

    logger.info("Окно публикации ('а что если?', Binance Square) открыто - генерирую пост")

    ticker = hypothetical_generator.pick_ticker(queue_manager.get_last_hypothetical_ticker())
    hook_mode = post_format.pick_hook_mode(queue_manager.get_last_hook_mode())

    try:
        text = hypothetical_generator.generate_hypothetical_post(ticker, hook_mode=hook_mode)
    except groq_client.GroqRateLimited as e:
        backoff_hours = max(e.retry_after_seconds / 3600, 5 / 60)
        logger.warning("Groq rate limit на посте 'а что если?' - жду %.1fч перед следующей попыткой", backoff_hours)
        queue_manager.set_retry_backoff("hypothetical", backoff_hours)
        return
    except Exception as e:
        logger.error("Ошибка генерации поста 'а что если?': %s", e)
        queue_manager.set_retry_backoff("hypothetical", 1)
        return

    if text is None:
        logger.warning("Не удалось сгенерировать пост 'а что если?' (тикер %s) - пропускаю до следующего окна", ticker)
        queue_manager.set_retry_backoff("hypothetical", 1)
        return

    ok, reason = hypothetical_generator.validate_hypothetical_post(text)
    if not ok:
        logger.error("Пост 'а что если?' не прошёл проверку, публикация отменена: %s", reason)
        queue_manager.set_retry_backoff("hypothetical", 1)
        return

    # Картинка - обычный график тикера, БЕЗ annotation (это не про
    # конкретную сделку) - тот же паттерн устойчивости, что и везде:
    # неудача генерации графика не блокирует сам пост, просто уходит
    # без картинки.
    try:
        chart_path = chart_generator.generate_chart_image(ticker, days=2)
    except Exception as e:
        logger.warning("Не удалось сгенерировать график для поста 'а что если?' (%s): %s", ticker, e)
        chart_path = None
    image_paths = [chart_path] if chart_path else None

    hashtags = post_format.square_hashtags_line(ticker)
    square_text = post_format.ensure_cashtag(text, ticker)  # text для памяти зачинов остаётся как есть
    binance_text = f"{square_text}\n\n{hashtags}" if hashtags else square_text

    try:
        binance_publisher.publish_post(binance_text, image_paths=image_paths)
    except binance_publisher.PublishError as e:
        logger.warning("Публикация поста 'а что если?' на Binance Square не удалась: %s", e)
        queue_manager.set_retry_backoff("hypothetical", 1)
        return

    logger.info("Опубликован пост 'а что если?' (тикер %s) на Binance Square", ticker)
    voice_memory.record_post(text)
    queue_manager.set_last_hypothetical_ticker(ticker)
    queue_manager.set_last_hook_mode(hook_mode)
    queue_manager.set_last_post_time("hypothetical")
    queue_manager.set_last_post_time("square_global")


def try_publish_hot_take() -> None:
    """В отличие от остальных try_publish_* - публикует ТОЛЬКО в
    Bluesky, минуя Binance Square/Telegram целиком (это формат,
    заточенный под механику конкретно этой площадки - см. docstring
    hot_take_generator.py). Если Bluesky не настроен - даже не пытаемся
    генерировать текст, незачем тратить вызов LLM впустую."""
    if not config.LEGACY_CHANNEL_FORMATS_ENABLED:
        return
    if not bluesky_publisher.is_configured():
        return

    seconds_elapsed = queue_manager.seconds_since_last_post("hot_take")
    min_seconds = config.HOT_TAKE_INTERVAL_HOURS * 3600 + queue_manager.get_jitter_seconds("hot_take")

    if seconds_elapsed < min_seconds:
        return
    if not queue_manager.should_retry_now("hot_take"):
        return  # недавно был сбой - ждём отступ, не долбим API на каждом тике

    logger.info("Окно публикации (хот-тейк, Bluesky) открыто - генерирую пост")

    theme = hot_take_generator.pick_theme(queue_manager.get_last_hot_take_theme())
    hook_mode = post_format.pick_hook_mode(queue_manager.get_last_hook_mode())

    try:
        result = hot_take_generator.generate_hot_take(theme, hook_mode=hook_mode)
    except groq_client.GroqRateLimited as e:
        backoff_hours = max(e.retry_after_seconds / 3600, 5 / 60)
        logger.warning("Groq rate limit на хот-тейке - жду %.1fч перед следующей попыткой", backoff_hours)
        queue_manager.set_retry_backoff("hot_take", backoff_hours)
        return
    except Exception as e:
        logger.error("Ошибка генерации хот-тейка: %s", e)
        queue_manager.set_retry_backoff("hot_take", 1)
        return

    if result is None:
        logger.warning("Не удалось получить данные для темы %s - пропускаю до следующего окна хот-тейка", theme)
        queue_manager.set_retry_backoff("hot_take", 1)
        return

    post_text, allowed_numbers, headline_pct = result
    ok, reason = hot_take_generator.validate_hot_take(post_text, allowed_numbers)
    if not ok:
        logger.error("Хот-тейк не прошёл проверку, публикация отменена: %s", reason)
        queue_manager.set_retry_backoff("hot_take", 1)
        return

    try:
        bluesky_publisher.publish_post(post_text)
    except bluesky_publisher.BlueskyPublishError as e:
        logger.warning("Публикация хот-тейка в Bluesky не удалась: %s", e)
        queue_manager.set_retry_backoff("hot_take", 1)
        return

    logger.info("Опубликован хот-тейк (тема %s) в Bluesky", theme)
    voice_memory.record_post(post_text, theme=theme, pct=headline_pct)
    queue_manager.set_last_hot_take_theme(theme)
    queue_manager.set_last_hook_mode(hook_mode)
    queue_manager.set_last_post_time("hot_take")
    queue_manager.roll_new_jitter("hot_take", config.HOT_TAKE_JITTER_HOURS * 3600)


# ============================================================
# Формат "Мини-урок" - ТОЛЬКО Bluesky (см. mini_lesson_generator.py)
# ============================================================

def try_publish_mini_lesson() -> None:
    """Как и try_publish_hot_take - публикует ТОЛЬКО в Bluesky, минуя
    Square/Telegram. Без реальных рыночных чисел (это концептуальный
    образовательный пост, не про конкретный актив сейчас), поэтому нет
    проверки allowed_numbers - только validate_mini_lesson (дисклеймер/
    длина/отсутствие заявлений о конкретной цене)."""
    if not config.LEGACY_CHANNEL_FORMATS_ENABLED:
        return
    if not bluesky_publisher.is_configured():
        return

    seconds_elapsed = queue_manager.seconds_since_last_post("mini_lesson")
    min_seconds = config.MINI_LESSON_INTERVAL_HOURS * 3600 + queue_manager.get_jitter_seconds("mini_lesson")

    if seconds_elapsed < min_seconds:
        return
    if not queue_manager.should_retry_now("mini_lesson"):
        return  # недавно был сбой - ждём отступ, не долбим API на каждом тике

    logger.info("Окно публикации (мини-урок, Bluesky) открыто - генерирую пост")

    topic = mini_lesson_generator.pick_topic(queue_manager.get_last_mini_lesson_topic())

    try:
        post_text = mini_lesson_generator.generate_mini_lesson(topic)
    except groq_client.GroqRateLimited as e:
        backoff_hours = max(e.retry_after_seconds / 3600, 5 / 60)
        logger.warning("Groq rate limit на мини-уроке - жду %.1fч перед следующей попыткой", backoff_hours)
        queue_manager.set_retry_backoff("mini_lesson", backoff_hours)
        return
    except Exception as e:
        logger.error("Ошибка генерации мини-урока: %s", e)
        queue_manager.set_retry_backoff("mini_lesson", 1)
        return

    if post_text is None:
        logger.warning("Не удалось сгенерировать мини-урок по теме %s - пропускаю до следующего окна", topic)
        queue_manager.set_retry_backoff("mini_lesson", 1)
        return

    ok, reason = mini_lesson_generator.validate_mini_lesson(post_text)
    if not ok:
        logger.error("Мини-урок не прошёл проверку, публикация отменена: %s", reason)
        queue_manager.set_retry_backoff("mini_lesson", 1)
        return

    try:
        bluesky_publisher.publish_post(post_text)
    except bluesky_publisher.BlueskyPublishError as e:
        logger.warning("Публикация мини-урока в Bluesky не удалась: %s", e)
        queue_manager.set_retry_backoff("mini_lesson", 1)
        return

    logger.info("Опубликован мини-урок (тема %s) в Bluesky", topic)
    queue_manager.set_last_mini_lesson_topic(topic)
    queue_manager.set_last_post_time("mini_lesson")
    queue_manager.roll_new_jitter("mini_lesson", config.MINI_LESSON_JITTER_HOURS * 3600)


# ============================================================
# Формат "Вопрос аудитории" - ТОЛЬКО Bluesky
# (см. audience_question_generator.py)
# ============================================================

def try_publish_audience_question() -> None:
    """Как и остальные Bluesky-эксклюзивные форматы - публикует ТОЛЬКО
    в Bluesky. Без обращения к LLM (см. docstring
    audience_question_generator.py) - вопрос это статический,
    заранее написанный текст, генерировать и валидировать нечего."""
    if not config.LEGACY_CHANNEL_FORMATS_ENABLED:
        return
    if not bluesky_publisher.is_configured():
        return

    seconds_elapsed = queue_manager.seconds_since_last_post("audience_question")
    min_seconds = (
        config.AUDIENCE_QUESTION_INTERVAL_HOURS * 3600 + queue_manager.get_jitter_seconds("audience_question")
    )

    if seconds_elapsed < min_seconds:
        return
    if not queue_manager.should_retry_now("audience_question"):
        return

    question = audience_question_generator.pick_question(queue_manager.get_last_audience_question())

    try:
        bluesky_publisher.publish_post(question)
    except bluesky_publisher.BlueskyPublishError as e:
        logger.warning("Публикация вопроса аудитории в Bluesky не удалась: %s", e)
        queue_manager.set_retry_backoff("audience_question", 1)
        return

    logger.info("Опубликован вопрос аудитории в Bluesky: %s", question)
    queue_manager.set_last_audience_question(question)
    queue_manager.set_last_post_time("audience_question")
    queue_manager.roll_new_jitter("audience_question", config.AUDIENCE_QUESTION_JITTER_HOURS * 3600)


# ============================================================
# Формат "Глоссарий" - ТОЛЬКО Telegram (см. telegram_glossary.py)
# ============================================================

def try_publish_telegram_glossary() -> None:
    """Публикует ТОЛЬКО в Telegram (в отличие от Bluesky-эксклюзивных
    форматов выше) - минуя Binance Square/Bluesky целиком. Темы идут
    строго последовательно (queue_manager.get_glossary_index), а не
    случайно - см. docstring telegram_glossary.py."""
    if not config.LEGACY_CHANNEL_FORMATS_ENABLED:
        return
    if not telegram_publisher.is_configured():
        return

    seconds_elapsed = queue_manager.seconds_since_last_post("telegram_glossary")
    min_seconds = (
        config.TELEGRAM_GLOSSARY_INTERVAL_HOURS * 3600 + queue_manager.get_jitter_seconds("telegram_glossary")
    )

    if seconds_elapsed < min_seconds:
        return
    if not queue_manager.should_retry_now("telegram_glossary"):
        return

    index = queue_manager.get_glossary_index()
    topic = telegram_glossary.get_topic(index)

    try:
        post_text = telegram_glossary.generate_glossary_post(topic)
    except groq_client.GroqRateLimited as e:
        backoff_hours = max(e.retry_after_seconds / 3600, 5 / 60)
        logger.warning("Groq rate limit на посте глоссария - жду %.1fч", backoff_hours)
        queue_manager.set_retry_backoff("telegram_glossary", backoff_hours)
        return
    except Exception as e:
        logger.error("Ошибка генерации поста глоссария (%s): %s", topic["key"], e)
        queue_manager.set_retry_backoff("telegram_glossary", 1)
        return

    if post_text is None:
        queue_manager.set_retry_backoff("telegram_glossary", 1)
        return

    ok, reason = telegram_glossary.validate_glossary_post(post_text, topic)
    if not ok:
        logger.error("Пост глоссария (%s) не прошёл проверку, публикация отменена: %s", topic["key"], reason)
        queue_manager.set_retry_backoff("telegram_glossary", 1)
        return

    try:
        telegram_publisher.publish_post(post_text)
    except telegram_publisher.TelegramPublishError as e:
        logger.warning("Публикация поста глоссария в Telegram не удалась: %s", e)
        queue_manager.set_retry_backoff("telegram_glossary", 1)
        return

    logger.info("Опубликован пост глоссария (%s) в Telegram", topic["key"])
    queue_manager.set_glossary_index(index + 1)
    queue_manager.set_last_post_time("telegram_glossary")
    queue_manager.roll_new_jitter("telegram_glossary", config.TELEGRAM_GLOSSARY_JITTER_HOURS * 3600)


# ============================================================
# Форматы "Опрос" и "AMA" - ТОЛЬКО Telegram (см. telegram_engagement.py)
# ============================================================

def try_publish_crowd_result() -> None:
    """Через 24ч закрываем Telegram-опрос про монету (stopPoll) и сверяем выбор толпы с рынком."""
    if not telegram_publisher.is_configured():
        return
    polls = queue_manager._get(crowd.KEY_POLLS) or []
    now = time.time()
    rec = next((p for p in polls if not p["done"] and 24 * 3600 <= now - p["ts"] <= 72 * 3600), None)
    if rec is None or not queue_manager.should_retry_now("crowd_result"):
        return
    price = market_digest.fetch_price(rec["ticker"])
    if price is None:
        return
    try:
        poll = telegram_publisher._post("stopPoll", data={"chat_id": config.TELEGRAM_PUBLISH_CHANNEL, "message_id": rec["mid"]})
    except telegram_publisher.TelegramPublishError as e:
        logger.warning("stopPoll не удался: %s", e)
        queue_manager.set_retry_backoff("crowd_result", 1)
        return
    votes = crowd.tally(poll)
    pick, n = crowd.crowd_pick(votes)
    rec["done"] = True
    queue_manager._set(crowd.KEY_POLLS, polls)
    if n < crowd.MIN_VOTES:
        logger.info("Опрос %s: мало голосов (%d), итог не публикуем", rec["ticker"], n)
        return
    r = queue_manager._get(crowd.KEY_RECORD) or {"right": 0, "total": 0}
    if pick is not None:
        r["total"] += 1
        r["right"] += int(pick == crowd.outcome((price / rec["price"] - 1) * 100))
        queue_manager._set(crowd.KEY_RECORD, r)
    text = crowd.build_text(rec["ticker"], rec["price"], price, votes, r, mover_setups._px)
    try:
        telegram_publisher.publish_post(text)
    except telegram_publisher.TelegramPublishError as e:
        logger.warning("Итог опроса не опубликован: %s", e)


def try_publish_level_check() -> None:
    """Серия Level Check #N раз в сутки: границы за 24ч + итог вчерашнего диапазона."""
    if not config.LEVEL_CHECK_ENABLED or config.SQUARE_TEMPLATE_LANG != "en":
        return
    now = event_posts.now_utc()
    today = now.strftime("%Y-%m-%d")
    if not (config.LEVEL_CHECK_HOUR_UTC <= now.hour <= config.LEVEL_CHECK_HOUR_UTC + 11):
        return
    st = queue_manager._get(level_check.KEY) or {"n": 0, "hist": [], "open": None, "done": ""}
    if st["done"] == today or not queue_manager.should_retry_now("level_check") or not _square_slot_available(fmt="level_check"):
        return
    n = st["n"] + 1
    ticker = level_check.pick_ticker(n)
    bars = mover_setups.fetch_klines(ticker, "1h", 30)
    lv = level_check.compute(bars)
    if lv is None:
        queue_manager.set_retry_backoff("level_check", 0.5)
        return
    prev = None
    hist = st["hist"]
    if st["open"]:
        pb = mover_setups.fetch_klines(st["open"]["ticker"], "1h", 40)
        if pb:
            prev = dict(st["open"], res=level_check.evaluate(st["open"], pb))
    text = level_check.build_text(n, ticker, lv, mover_setups._px, prev, hist + ([prev] if prev else []))
    chart = _coin_chart(ticker, 2, expected_price=lv["price"])
    try:
        res = _post("level_check", text, image_paths=[chart] if chart else None)
        if isinstance(res, dict) and res.get("status") == "duplicate_skipped":
            queue_manager.set_retry_backoff("level_check", 3)
            return
    except binance_publisher.PublishError as e:
        logger.error("Ошибка публикации Level Check: %s", e)
        _record_publish_error("level_check", e)
        queue_manager.set_retry_backoff("level_check", 1)
        return
    if prev:
        hist = (hist + [prev])[-60:]
    queue_manager._set(level_check.KEY, {"n": n, "hist": hist, "done": today,
                                         "open": {"ticker": ticker, "hi": lv["hi"], "lo": lv["lo"], "ts": time.time()}})
    queue_manager.set_last_post_time("square_global")


def try_publish_funding_radar() -> None:
    """Радар перегретых позиций (Square): раз в сутки, только если ставки финансирования реально экстремальны."""
    if not config.FUNDING_RADAR_ENABLED or config.SQUARE_TEMPLATE_LANG != "en":
        return
    now = event_posts.now_utc()
    today = now.strftime("%Y-%m-%d")
    if not (config.FUNDING_HOUR_UTC <= now.hour <= config.FUNDING_HOUR_UTC + 10):
        return
    st = queue_manager._get(funding_radar.KEY) or {}
    if st.get("done") == today or not queue_manager.should_retry_now("funding") or not _square_slot_available(fmt="funding_radar"):
        return
    rates = funding_radar.fetch()
    st["status"] = funding_radar.LAST_STATUS
    if not rates:
        queue_manager._set(funding_radar.KEY, st)
        queue_manager.set_retry_backoff("funding", 2)
        return
    rows = market_digest.fetch_ticker_rows() or []
    pct24 = {r["symbol"][:-4]: float(r["priceChangePercent"]) for r in rows if r.get("symbol", "").endswith("USDT")
             and r["symbol"][:-4] in rates}
    sel = funding_radar.pick(rates, pct24)
    if sel is None:
        st["done"] = today          # перегрева нет - молчим, это нормально
        queue_manager._set(funding_radar.KEY, st)
        return
    prev = st.get("prev")
    price_prev = market_digest.fetch_price(prev["ticker"]) if prev else None
    text = funding_radar.build_text(sel, funding_radar.previous_line(prev, price_prev))
    card = funding_radar.card(sel, Path("charts") / "funding_card.png")
    try:
        _post("funding", text, image_paths=[card] if card else None)
    except binance_publisher.PublishError as e:
        logger.error("Ошибка публикации Funding radar: %s", e)
        _record_publish_error("funding", e)
        queue_manager.set_retry_backoff("funding", 1)
        return
    top = max(sel["longs"] + sel["shorts"], key=lambda x: abs(x[1]))
    px = market_digest.fetch_price(top[0])
    st.update({"done": today, "prev": {"ticker": top[0], "funding": top[1], "price": px, "ts": time.time()} if px else None})
    queue_manager._set(funding_radar.KEY, st)
    queue_manager.set_last_post_time("square_global")


def try_publish_anchor() -> None:
    """Якорные дни: пост за сутки до события (ФРС, CPI, занятость, экспирация) и итог через 2-8 часов."""
    if not config.ANCHORS_ENABLED or config.SQUARE_TEMPLATE_LANG != "en":
        return
    now = event_posts.now_utc()
    done = queue_manager._get("anchor_done") or []
    hit = anchors.due(now, done)
    if hit is None or not queue_manager.should_retry_now("anchor") or not _square_slot_available(fmt="anchor"):
        return
    phase, e = hit
    fk = mover_setups.fetch_klines

    def react(t):
        return anchors.reaction(fk("BTC", "15m", 8, start_ms=int(t.timestamp() * 1000)))
    px = mover_setups._px
    if phase == "pre":
        hist = anchors.history_summary([react(t) for t in anchors.PAST_FOMC]) if e["kind"] == "fomc" else None
        text = anchors.pre_text(e, market_digest.fetch_price("BTC"), hist, px)
    else:
        r = react(e["t"])
        if r is None:
            queue_manager.set_retry_backoff("anchor", 0.5)
            return
        hist = anchors.history_summary([react(t) for t in anchors.PAST_FOMC]) if e["kind"] == "fomc" else None
        first = fk("BTC", "15m", 1, start_ms=int(e["t"].timestamp() * 1000))
        now_p = market_digest.fetch_price("BTC")
        now_move = (now_p / first[0][1] - 1) * 100 if first and now_p else None
        text = anchors.post_text(e, r, now_move, hist)
    chart = _coin_chart("BTC", 2)
    try:
        _post("anchor", text, image_paths=[chart] if chart else None)
    except binance_publisher.PublishError as ex:
        logger.error("Ошибка публикации якорного поста: %s", ex)
        _record_publish_error("anchor", ex)
        queue_manager.set_retry_backoff("anchor", 1)
        return
    queue_manager._set("anchor_done", (done + [f"{phase}:{e['id']}"])[-40:])
    queue_manager.set_last_post_time("square_global")


def try_publish_rsi_alert() -> None:
    """Экстремальный RSI(14) на часовом графике у ликвидной монеты: пост с графиком (свечи + RSI)."""
    if not config.RSI_ALERT_ENABLED or config.SQUARE_TEMPLATE_LANG != "en":
        return
    if queue_manager.seconds_since_last_post("rsi_scan") < config.RSI_SCAN_MIN_GAP_SECONDS:
        return
    if not queue_manager.should_retry_now("rsi_alert") or not _square_slot_available(fmt="rsi_alert"):
        return
    now = time.time()
    log = {t: ts for t, ts in (queue_manager._get(rsi_alert.KEY) or {}).items() if now - ts < 86400}
    if len([1 for ts in log.values() if now - ts < 86400]) >= config.RSI_ALERT_MAX_PER_DAY:
        return
    queue_manager.set_last_post_time("rsi_scan")
    rows = market_digest.fetch_ticker_rows()
    if not rows:
        return
    allowed = coin_whitelist.allowed_tickers()
    cands = []
    for r in rows:
        s = r.get("symbol", "")
        try:
            vol, pct, px_ = float(r["quoteVolume"]), float(r["priceChangePercent"]), float(r["lastPrice"])
        except (KeyError, ValueError, TypeError):
            continue
        t = s[:-4]
        if s.endswith("USDT") and t in allowed and vol >= market_digest.HOT_MIN_VOLUME_USD and t not in log and abs(pct) >= config.RSI_MIN_MOVE_PCT:
            cands.append((abs(pct), t, pct, px_))
    cands.sort(reverse=True)
    hit = None
    for _a, t, pct, price in cands[:12]:
        bars = mover_setups.fetch_klines(t, "1h", 150)
        d = rsi_alert.detect(bars) if len(bars) >= 60 else None
        if d:
            hit = (t, pct, price, bars, d)
            break
    if hit is None:
        return
    t, pct, price, bars, d = hit
    setup = None
    if config.MOVER_SETUPS_ENABLED and mover_setups.eligible("fade", pct) and random.random() < config.RSI_IDEA_PROBABILITY:
        setup = mover_setups.build_setup(t, price, pct, bars[-60:], side="short" if d["kind"] == "high" else "long", mode="fade")
    text = _trade_idea_text(setup, d) if setup else rsi_alert.build_text(t, d, price, pct, mover_setups._px)
    img = rsi_alert.chart(t, bars, d, Path("charts") / f"{t}_rsi.png")
    imgs = [img] if img else []
    if setup:
        sc = _mover_setup_chart(setup)
        if sc:
            imgs.append(sc)
    try:
        _post("rsi_extreme", text, image_paths=imgs or None)
    except binance_publisher.PublishError as e:
        logger.error("Ошибка публикации RSI-алерта: %s", e)
        _record_publish_error("rsi_extreme", e)
        queue_manager.set_retry_backoff("rsi_alert", 1)
        return
    logger.info("Опубликован RSI-алерт %s (RSI %.0f%s)", t, d["rsi"], ", с идеей" if setup else "")
    if setup:
        mover_setups.register_with_shadows(setup, mover_setups.build_shadows(t, price, pct, bars[-60:], setup["side"], "fade"), now)
    log[t] = now
    queue_manager._set(rsi_alert.KEY, log)
    fl = [f for f in (queue_manager._get("mover_followups") or []) if now - f["ts"] < 48 * 3600]
    fl.append(micro_moments.followup_record({"ticker": t, "price": price}, None, now))
    queue_manager._set("mover_followups", fl[-10:])
    queue_manager.set_last_post_time("square_global")


def try_send_rsi_telegram() -> None:
    """Мгновенный алерт в Telegram: часовой RSI(14) на пределе у ликвидной монеты. Без слотов Square и без отложенного кросспоста."""
    if not config.RSI_TG_ENABLED or config.SQUARE_TEMPLATE_LANG != "en" or not telegram_publisher.is_configured():
        if queue_manager.seconds_since_last_post("rsi_tg_hb") >= 1800:
            queue_manager.set_last_post_time("rsi_tg_hb")
            logger.info("RSI-скан Telegram выключен: enabled=%s lang=%s telegram=%s", config.RSI_TG_ENABLED,
                        config.SQUARE_TEMPLATE_LANG, telegram_publisher.is_configured())
        return
    if queue_manager.seconds_since_last_post("rsi_tg_scan") < config.RSI_TG_SCAN_GAP_SECONDS:
        return
    queue_manager.set_last_post_time("rsi_tg_scan")
    now = time.time()
    log = {t: ts for t, ts in (queue_manager._get(rsi_telegram.KEY) or {}).items() if now - ts < 86400}
    if len(log) >= config.RSI_TG_MAX_PER_DAY:
        return
    rows = market_digest.fetch_ticker_rows()
    if not rows:
        return
    cands = rsi_telegram.pick_candidates(
        rows, coin_whitelist.allowed_tickers(), log, now, min_volume=config.RSI_TG_MIN_VOLUME_USD,
        min_move=config.RSI_TG_MIN_MOVE_PCT, cooldown_s=config.RSI_TG_COOLDOWN_HOURS * 3600,
        sides=config.RSI_TG_SIDES, limit=config.RSI_TG_CANDIDATES)
    if queue_manager.seconds_since_last_post("rsi_tg_hb") >= 1800:   # «пульс»: видно, что сканер жив, даже без сигналов
        queue_manager.set_last_post_time("rsi_tg_hb")
        logger.info("RSI-скан Telegram: монет %d, кандидатов %d (порог RSI %s, рост ≥%s%%, оборот ≥$%sM)", len(rows),
                    len(cands), config.RSI_TG_HIGH, config.RSI_TG_MIN_MOVE_PCT, config.RSI_TG_MIN_VOLUME_USD / 1e6)
    for _a, t, pct, price, vol in cands:
        bars = mover_setups.fetch_klines(t, "1h", 150)
        d = rsi_telegram.detect(bars, config.RSI_TG_HIGH, config.RSI_TG_LOW, config.RSI_TG_SIDES) if len(bars) >= 60 else None
        if not d:
            continue
        bars15 = mover_setups.fetch_klines(t, "15m", 60)
        rsi15 = (rsi_alert.rsi_series([b[4] for b in bars15]) or [None])[-1] if len(bars15) >= 30 else None
        text = numfmt.fix_minus(rsi_telegram.build_text(t, d, price, pct, vol, rsi15, mover_setups._px))
        img = rsi_alert.chart(t, bars, d, Path("charts") / f"{t}_rsi_tg.png")
        try:
            telegram_publisher.publish_post(text, img)
        except Exception as e:  # noqa: BLE001 - сбой Telegram не должен ломать тик
            logger.error("RSI-алерт в Telegram не отправлен (%s): %s", t, e)
            return
        logger.info("RSI-алерт в Telegram: %s (RSI %.0f)", t, d["rsi"])
        log[t] = now
        queue_manager._set(rsi_telegram.KEY, log)
        return   # одно сообщение за проход, следующая монета на следующем проходе (~45 с)


def try_publish_market_shock() -> None:
    """Резкий обвал/рывок всего рынка: пост сразу, вне расписания и вне дневного окна/суточного потолка
    обычных форматов (свои лимиты: MARKET_SHOCK_*)."""
    if not config.MARKET_SHOCK_ENABLED or config.SQUARE_TEMPLATE_LANG != "en":
        return
    if not queue_manager.should_retry_now("market_shock"):
        return
    if queue_manager.seconds_since_last_post("square_global") < config.MARKET_SHOCK_SPACING_MINUTES * 60:
        return
    now = time.time()
    log = [x for x in (queue_manager._get(market_shock.KEY) or []) if now - x["ts"] < 86400]
    if len(log) >= config.MARKET_SHOCK_MAX_PER_DAY:
        return
    rows = market_digest.fetch_ticker_rows()
    if not rows:
        return
    coins = market_shock.collect(rows, coin_whitelist.allowed_tickers(), market_digest.HOT_MIN_VOLUME_USD)
    fast = market_digest.fast_changes(rows, queue_manager._get("price_snaps") or [], now).get("BTC")
    ev = market_shock.detect(coins, fast[0] if fast else None)
    if ev is None:
        return
    if any(x["kind"] == ev["kind"] and now - x["ts"] < config.MARKET_SHOCK_SAME_KIND_COOLDOWN_HOURS * 3600 for x in log):
        return
    fng = event_posts.fetch_fng()
    ctx = market_shock.context_line(mover_setups.fetch_klines("BTC", "1d", 120), ev)
    text = market_shock.build_text(ev, mover_setups._px, fng=fng, context=ctx)
    img = market_shock.chart(ev, coins, Path("charts") / "market_shock.png")
    try:
        _post("market_shock", text, image_paths=[img] if img else None)
    except binance_publisher.PublishError as e:
        logger.error("Ошибка публикации Market Shock: %s", e)
        _record_publish_error("market_shock", e)
        queue_manager.set_retry_backoff("market_shock", 1)
        return
    logger.info("Опубликован Market Shock (%s, BTC 24ч %+.1f%%)", ev["kind"], ev["btc24"])
    log.append({"ts": now, "kind": ev["kind"]})
    queue_manager._set(market_shock.KEY, log)
    fl = [f for f in (queue_manager._get("mover_followups") or []) if now - f["ts"] < 48 * 3600]
    fl.append(micro_moments.followup_record({"ticker": "BTC", "price": ev["btc_price"]}, None, now))
    queue_manager._set("mover_followups", fl[-10:])
    queue_manager.set_last_post_time("square_global")


def try_publish_binance_breaking() -> None:
    """Срочный пост про значимое официальное объявление Binance (делистинг ликвидной монеты, экстренные новости)."""
    if not config.BINANCE_BREAKING_ENABLED or config.SQUARE_TEMPLATE_LANG != "en":
        return
    if not queue_manager.should_retry_now("binance_breaking"):
        return
    if queue_manager.seconds_since_last_post("binance_breaking_scan") < 240:
        return
    queue_manager.set_last_post_time("binance_breaking_scan")
    now = time.time()
    if binance_breaking.posts_last_day(now) >= config.BINANCE_BREAKING_MAX_PER_DAY:
        return
    if queue_manager.seconds_since_last_post("square_global") < config.MARKET_SHOCK_SPACING_MINUTES * 60:
        return
    picked = binance_breaking.run_once(now, coin_whitelist.allowed_tickers())
    if not picked:
        return
    code, text = picked[0]
    try:
        _post("binance_breaking", text)
    except binance_publisher.PublishError as e:
        logger.error("Ошибка публикации Binance Breaking: %s", e)
        _record_publish_error("binance_breaking", e)
        queue_manager.set_retry_backoff("binance_breaking", 0.25)
        return
    logger.info("Опубликован Binance Breaking: %s", code)
    binance_breaking.mark_sent(code, now)
    queue_manager.set_last_post_time("square_global")


def try_publish_news_explainer() -> None:
    """Объяснённая новость (news_explainer.py): заголовок, суть, три пункта, вывод, два графика монеты."""
    if not config.NEWS_EXPLAINER_ENABLED or config.SQUARE_TEMPLATE_LANG != "en" or not config.GROQ_API_KEY:
        return
    if not queue_manager.should_retry_now("news_explainer") or not _square_slot_available(fmt="news_explainer"):
        return
    if queue_manager.seconds_since_last_post("news_explainer") < config.NEWS_EXPLAINER_MIN_INTERVAL_HOURS * 3600:
        return
    now = time.time()
    log = [p for p in (queue_manager._get("square_post_log") or []) if now - p["ts"] < 36 * 3600]
    if len([p for p in log if p.get("fmt") == "news_explainer" and now - p["ts"] < 86400]) >= config.NEWS_EXPLAINER_MAX_PER_DAY:
        return
    state = queue_manager._get("news_radar_state") or {}
    seen_news = set(state.get("news", []))
    recent = [p.get("head", "") for p in log if p.get("fmt") in ("news_move", "breaking_news", "news_explainer")] \
        + peer.recent_post_heads(36, ("news_move", "breaking_news", "news_explainer"))
    picked = news_explainer.pick(news_radar.fetch_news(now, 8.0), seen_news, recent, coin_whitelist.is_allowed)
    if picked is None:
        queue_manager.set_retry_backoff("news_explainer", 0.5)
        return
    n, ticker = picked
    try:
        text = news_explainer.generate(n, news_explainer.fetch_article(n["link"], n.get("summary", "")))
    except groq_client.GroqRateLimited as e:
        queue_manager.set_retry_backoff("news_explainer", max(e.retry_after_seconds / 3600, 5 / 60))
        return
    except Exception as e:
        logger.error("News explained: ошибка генерации: %s", e)
        queue_manager.set_retry_backoff("news_explainer", 1)
        return
    seen_news.add(n["id"])
    state["news"] = sorted(seen_news)[-200:]
    queue_manager._set("news_radar_state", state)
    if text is None:
        queue_manager.set_retry_backoff("news_explainer", 0.25)
        return
    images = []
    try:   # собственная карточка к новости (стиль зависит от аккаунта), затем график монеты
        pct = news_radar.fetch_changes([ticker]).get(ticker)
        bars = mover_setups.fetch_klines(ticker, "4h", 42)
        if pct is not None:
            card = news_card.render(text.split("\n")[0], ticker, pct, [b[4] for b in bars],
                                    Path("charts") / f"news_card_{ticker}.png", n.get("source", ""))
            images.append(card)
    except Exception:
        logger.exception("Не удалось построить карточку новости")
    chart = _coin_chart(ticker, 7)
    if chart:
        images.append(chart)
    try:
        _post("news_explainer", news_explainer.build_post(text, [ticker]), image_paths=images or None)
    except binance_publisher.PublishError as e:
        logger.error("Ошибка публикации News explained: %s", e)
        _record_publish_error("news_explainer", e)
        queue_manager.set_retry_backoff("news_explainer", 1)
        return
    logger.info("Опубликована объяснённая новость: %s", n["title"][:80])
    queue_manager.set_last_post_time("news_explainer")
    queue_manager.set_last_post_time("square_global")


def try_publish_breaking_news() -> None:
    """Срочная новость из RSS (взлом, банкротство, депег, арест, иск): пост сразу, вне расписания и дневного окна."""
    if not config.BREAKING_NEWS_ENABLED or config.SQUARE_TEMPLATE_LANG != "en":
        return
    if not queue_manager.should_retry_now("breaking_news"):
        return
    if queue_manager.seconds_since_last_post("breaking_news_scan") < 240:
        return
    queue_manager.set_last_post_time("breaking_news_scan")
    if queue_manager.seconds_since_last_post("square_global") < config.MARKET_SHOCK_SPACING_MINUTES * 60:
        return
    now = time.time()
    log = [p for p in (queue_manager._get("square_post_log") or []) if now - p["ts"] < 36 * 3600]
    if len([p for p in log if p.get("fmt") == "breaking_news" and now - p["ts"] < 86400]) >= config.BREAKING_NEWS_MAX_PER_DAY:
        return
    state = queue_manager._get("news_radar_state") or {}
    seen_news = set(state.get("news", []))
    recent = [p.get("head", "") for p in log if p.get("fmt") in ("news_move", "breaking_news")] + peer.recent_post_heads(36, ("news_move", "breaking_news"))
    n = news_radar.pick_breaking(news_radar.fetch_news(now, 2.0), seen_news, recent, now)
    if n is None:
        return
    ticker = news_radar.coin_in_headline(n["title"])
    if not ticker or not coin_whitelist.is_allowed(ticker):
        ticker = "BTC"
    pct = news_radar.fetch_changes([ticker]).get(ticker)
    if pct is None:
        return
    text = news_radar.build_breaking_text(n, ticker, pct, recent_heads=recent)
    chart = _coin_chart(ticker, 2)
    try:
        _post("breaking_news", text, image_paths=[chart] if chart else None)
    except binance_publisher.PublishError as e:
        logger.error("Ошибка публикации Breaking News: %s", e)
        _record_publish_error("breaking_news", e)
        queue_manager.set_retry_backoff("breaking_news", 0.25)
        return
    logger.info("Опубликована срочная новость: %s", n["title"][:80])
    seen_news.add(n["id"])
    state["news"] = sorted(seen_news)[-200:]
    queue_manager._set("news_radar_state", state)
    queue_manager.set_last_post_time("square_global")


def _wry_context(now: float, rows: list) -> dict:
    btc = next((float(r["priceChangePercent"]) for r in rows if r.get("symbol") == "BTCUSDT"), None)
    ctx = {"b24": btc, "fng": event_posts.fetch_fng(), "weekend": time.gmtime(now).tm_wday >= 5, "loss_streak": 0, "level": None}
    since = queue_manager._get("futures_enabled_since") or 0
    closed = [x for x in (queue_manager._get("closed_futures_positions") or []) if x.get("closed_at", 0) >= since]
    closed.sort(key=lambda x: x["closed_at"])
    streak = 0
    for x in reversed(closed):
        if x.get("realized_pnl", 0) < 0:
            streak += 1
        else:
            break
    last_used = (queue_manager._get(wry.KEY) or {}).get("streak_end", 0)
    if streak >= 3 and closed and now - closed[-1]["closed_at"] < 36 * 3600 and closed[-1]["closed_at"] > last_used:
        ctx["loss_streak"] = streak
        ctx["streak_end"] = closed[-1]["closed_at"]
    lc = queue_manager._get("level_check") or {}
    hist = (lc.get("hist") or [])[-7:]
    log = queue_manager._get("square_post_log") or []
    if hist:
        ctx["level"] = {"held": sum(1 for h in hist if h.get("res") == "held"), "total": len(hist),
                        "fresh": any(p.get("fmt") == "level_check" and now - p["ts"] < 24 * 3600 for p in log)}
    return ctx


def try_publish_wry() -> None:
    """Редкая сухая шутка по реальному поводу (см. wry.py): не чаще раза в ~2 дня, 3 в неделю, не рядом с паникой."""
    if not config.WRY_ENABLED or config.SQUARE_TEMPLATE_LANG != "en":
        return
    if not queue_manager.should_retry_now("wry") or not _square_slot_available(fmt="wry"):
        return
    now = time.time()
    st = queue_manager._get(wry.KEY) or {}
    times = [t for t in st.get("times", []) if now - t < 7 * 86400]
    if len(times) >= config.WRY_MAX_PER_WEEK or (times and now - max(times) < config.WRY_MIN_GAP_HOURS * 3600):
        return
    if queue_manager.seconds_since_last_post("wry_scan") < 1800:
        return
    queue_manager.set_last_post_time("wry_scan")
    log = queue_manager._get("square_post_log") or []
    if any(p.get("fmt") in ("market_shock", "breaking_news", "binance_breaking") and now - p["ts"] < 6 * 3600 for p in log):
        return
    rows = market_digest.fetch_ticker_rows()
    if not rows:
        return
    ctx = _wry_context(now, rows)
    recent = [p.get("head", "") for p in log if p.get("fmt") == "wry"]
    text = wry.build(ctx, recent)
    if not text:
        return
    try:
        _post("wry", text)
    except binance_publisher.PublishError as e:
        logger.error("Ошибка публикации Wry: %s", e)
        _record_publish_error("wry", e)
        queue_manager.set_retry_backoff("wry", 1)
        return
    logger.info("Опубликован Wry")
    st = {"times": times + [now], "streak_end": ctx.get("streak_end", st.get("streak_end", 0))}
    queue_manager._set(wry.KEY, st)
    queue_manager.set_last_post_time("square_global")


def _build_story_video(story: dict):
    """Видео-разбор со сценами (карта, схема, вырезки) из текста источников. None, если сценарий не собрался
    или проверенных сцен мало: тогда вызывающий код делает обычное видео-новость."""
    if not config.STORY_VIDEO_ENABLED:
        return None
    try:
        import story_script
        import story_video
        plan = story_script.build(story, config.PROJECT_NAME)
        if plan is None:
            logger.info("Видео-разбор: проверенных сцен мало, делаю обычное видео-новость")
            return None
        mp4, poster, total, voiced = story_video.render(plan, Path("charts") / "story_video.mp4", ts=datetime.now(timezone.utc))
        return mp4, poster, total, voiced, news_video.build_caption(story, {})
    except Exception:
        logger.exception("Видео-разбор не собрался, делаю обычное видео-новость")
        return None


def try_publish_video_news() -> None:
    """Видео-новость: значимый сюжет (>=2 издания) в стиле новостной сводки с голосом, графиком и субтитрами."""
    if not (config.VIDEO_ENABLED and config.VIDEO_NEWS_ENABLED) or config.SQUARE_TEMPLATE_LANG != "en":
        return
    if not queue_manager.should_retry_now("video_news") or not _video_allowed("video_news") or not _square_slot_available(40, check_cap=False, fmt="video_news"):
        return
    now = time.time()
    st = queue_manager._get("video_news_state") or {}
    times = [t for t in st.get("times", []) if now - t < 7 * 86400]
    if len(times) >= config.VIDEO_NEWS_MAX_PER_WEEK or (times and now - max(times) < config.VIDEO_NEWS_MIN_GAP_HOURS * 3600):
        return
    if queue_manager.seconds_since_last_post("video_news_scan") < 1800:
        return
    queue_manager.set_last_post_time("video_news_scan")
    seen = list(st.get("seen", []))
    story = news_video.pick_story(news_radar.fetch_news(now, 12.0), seen, now)
    if story is None:
        return
    built_story = _build_story_video(story)
    if built_story is not None:
        mp4, poster, total, voiced, caption = built_story
        try:
            binance_publisher.tag_format("video_news")
            result = binance_publisher.publish_video(caption, mp4, total, poster)
        except binance_publisher.PublishError as e:
            logger.error("Ошибка публикации видео-разбора: %s", e)
            _record_publish_error("video_news", e)
            queue_manager.set_retry_backoff("video_news", 3)
            return
        logger.info("Опубликован видео-разбор новости (голос: %s): %s", voiced, story["title"][:80])
        if isinstance(result, dict) and result.get("status") != "duplicate_skipped":
            _crosspost_video(caption, mp4, poster, total)
            _video_published("video_news")
        queue_manager._set("video_news_state", {"times": times + [now], "seen": (seen + [story["title"]])[-30:]})
        return
    try:
        rows = market_digest.fetch_ticker_rows()
        coins = market_shock.collect(rows, coin_whitelist.allowed_tickers(), market_digest.HOT_MIN_VOLUME_USD) if rows else []
        btc = next((c for c in coins if c[0] == "BTC"), None)
        if btc is None:
            return
        ticker = story["ticker"] if story["ticker"] and any(c[0] == story["ticker"] for c in coins) else "BTC"
        coin = next(c for c in coins if c[0] == ticker)
        bars = mover_setups.fetch_klines(ticker, "1h", 48)
        if len(bars) < 24:
            queue_manager.set_retry_backoff("video_news", 1)
            return
        ctx = {"ticker": ticker, "pct": coin[2], "bars": bars, "btc_price": btc[1], "btc_pct": btc[2], "fng": event_posts.fetch_fng()}
        tape = [(c[0], c[1], c[2]) for c in coins[:10]]
        mp4, poster, total, voiced = news_video.render(story, ctx, Path("charts") / "news_video.mp4", tape)
        caption = news_video.build_caption(story, ctx)
    except Exception as e:
        logger.exception("Видео-новость: не удалось собрать: %s", e)
        queue_manager.set_retry_backoff("video_news", 3)
        return
    try:
        binance_publisher.tag_format("video_news")
        result = binance_publisher.publish_video(caption, mp4, total, poster)
    except binance_publisher.PublishError as e:
        logger.error("Ошибка публикации видео-новости: %s", e)
        _record_publish_error("video_news", e)
        queue_manager.set_retry_backoff("video_news", 3)
        return
    logger.info("Опубликована видео-новость (голос: %s): %s", voiced, story["title"][:80])
    if isinstance(result, dict) and result.get("status") != "duplicate_skipped":
        _crosspost_video(caption, mp4, poster, total)
        _video_published("video_news")
    queue_manager._set("video_news_state", {"times": times + [now], "seen": (seen + [story["title"]])[-30:]})


def try_publish_volume_alert() -> None:
    """Всплеск объёма (мем-коины в приоритете) или затишье у крупных монет: пост сразу, со своими лимитами."""
    if not config.VOLUME_ALERT_ENABLED or config.SQUARE_TEMPLATE_LANG != "en":
        return
    if not queue_manager.should_retry_now("volume_alert"):
        return
    if queue_manager.seconds_since_last_post("volume_alert_scan") < 300:
        return
    queue_manager.set_last_post_time("volume_alert_scan")
    if queue_manager.seconds_since_last_post("square_global") < config.MARKET_SHOCK_SPACING_MINUTES * 60:
        return
    now = time.time()
    log = {k: v for k, v in (queue_manager._get(volume_alert.KEY) or {}).items() if now - v < 86400}
    if len(log) >= config.VOLUME_ALERT_MAX_PER_DAY:
        return
    rows = market_digest.fetch_ticker_rows()
    if not rows:
        return
    allowed = set(coin_whitelist.allowed_tickers()) | trade_idea.MEME
    cands = []
    for r in rows:
        sym = r.get("symbol", "")
        if not sym.endswith("USDT"):
            continue
        t = sym[:-4]
        try:
            vol, pct, price = float(r["quoteVolume"]), float(r["priceChangePercent"]), float(r["lastPrice"])
        except (KeyError, ValueError, TypeError):
            continue
        meme = trade_idea.is_meme(t)
        if t not in allowed or t in log and now - log[t] < config.VOLUME_ALERT_COIN_COOLDOWN_HOURS * 3600:
            continue
        if vol < (config.VOLUME_ALERT_MEME_MIN_VOLUME_USD if meme else market_digest.HOT_MIN_VOLUME_USD):
            continue
        cands.append((0 if meme else 1, -abs(pct), t, price, pct))
    cands.sort()
    for _m, _p, t, price, pct in cands[:20]:
        bars = mover_setups.fetch_klines(t, "15m", 192)
        d = volume_alert.detect(t, bars)
        if d is None:
            continue
        setup = levels = None
        if d["kind"] == "spike" and mover_setups.eligible("momentum", pct):
            b1 = mover_setups.fetch_klines(t, "1h", 60)
            setup = mover_setups.build_setup(t, price, pct, b1)
            if setup:
                label = f"{'Long' if setup['side'] == 'long' else 'Short'} idea with the move"
                levels = trade_idea._levels(setup, None, label) + [mover_setups.record_line(mover_setups.stats())]
        text = volume_alert.build_text(t, d, price, pct, mover_setups._px, levels=levels)
        img = volume_alert.chart(t, bars, d, Path("charts") / f"{t}_volume.png")
        try:
            _post("volume_alert", text, image_paths=[img] if img else None)
        except binance_publisher.PublishError as e:
            logger.error("Ошибка публикации Volume alert: %s", e)
            _record_publish_error("volume_alert", e)
            queue_manager.set_retry_backoff("volume_alert", 1)
            return
        logger.info("Опубликован Volume alert %s (%s, %.1fx)", t, d["kind"], d["ratio"])
        if setup:
            mover_setups.register_with_shadows(setup, mover_setups.build_shadows(t, price, pct, b1, None, "momentum"), now)
        log[t] = now
        queue_manager._set(volume_alert.KEY, log)
        fl = [f for f in (queue_manager._get("mover_followups") or []) if now - f["ts"] < 48 * 3600]
        fl.append(micro_moments.followup_record({"ticker": t, "price": price}, None, now))
        queue_manager._set("mover_followups", fl[-10:])
        queue_manager.set_last_post_time("square_global")
        return


def run_smart_money_watch() -> None:
    """Суточное наблюдение за позициями топ-трейдеров: только запись событий и результатов, постов нет."""
    if config.SMART_MONEY_WATCH_ENABLED and queue_manager.seconds_since_last_post("sm_scan") >= 20 * 3600:
        smart_money.run_if_due(market_digest.fetch_ticker_rows())


def try_publish_quick_setup() -> None:
    """Частый мини-формат: введение, вход, стоп, цель, дисклеймер, тикер и хэштеги + график с пометками от руки."""
    if not config.QUICK_SETUP_ENABLED or config.SQUARE_TEMPLATE_LANG != "en":
        return
    if not queue_manager.should_retry_now("quick_setup") or not _square_slot_available(config.QUICK_SETUP_GLOBAL_SPACING_MINUTES, check_cap=False, fmt="quick_setup"):
        return
    if queue_manager.seconds_since_last_post("quick_setup_scan") < 600:
        return
    queue_manager.set_last_post_time("quick_setup_scan")
    now = time.time()
    st = queue_manager._get("quick_setup_state") or {}
    times = [x for x in st.get("times", []) if now - x < 86400]
    if len(times) >= config.QUICK_SETUP_MAX_PER_DAY or (times and now - max(times) < config.QUICK_SETUP_MIN_GAP_HOURS * 3600):
        return
    rows = market_digest.fetch_ticker_rows()
    if not rows:
        return
    log = st.get("coins", {})
    recent = " ".join(p.get("head", "") for p in (queue_manager._get("square_post_log") or []) if now - p["ts"] < 6 * 3600) + " " + peer.recent_heads(12)
    for _p, t, price, pct in quick_setup.pick_candidates(rows, log, now, recent, config.QUICK_SETUP_MIN_VOLUME_USD)[:12]:
        bars = mover_setups.fetch_klines(t, "1h", 72)
        if len(bars) < 40:
            continue
        rsi = (rsi_alert.rsi_series([b[4] for b in bars]) or [None])[-1]
        setup = quick_setup.build(t, price, pct, bars[-60:], rsi)
        if setup is None:
            continue
        vols = [b[5] for b in bars]
        vol_x = (sum(vols[-3:]) / 3) / (sum(vols[-27:-3]) / 24) if sum(vols[-27:-3]) > 0 else None
        d = quick_setup.rsi_info(rsi)
        text = quick_setup.build_text(setup, rsi, vol_x)
        chart = _mover_setup_chart(setup, quick_setup.chart_title(setup, rsi, vol_x), palette="alert")
        try:
            _post("quick_setup", text, image_paths=[chart] if chart else None)
        except binance_publisher.PublishError as e:
            logger.error("Ошибка публикации Quick setup: %s", e)
            _record_publish_error("quick_setup", e)
            queue_manager.set_retry_backoff("quick_setup", 1)
            return
        logger.info("Опубликован Quick setup %s (%s, %s)", t, setup["side"], setup["variant"])
        mover_setups.register_with_shadows(setup, mover_setups.build_shadows(t, price, pct, bars[-60:], setup["side"], setup["mode"]), now)
        log[t] = now
        queue_manager._set("quick_setup_state", {"times": times + [now], "coins": {k: v for k, v in log.items() if now - v < 86400}})
        queue_manager.set_last_post_time("square_global")
        return


def try_publish_telegram_poll() -> None:
    """Нативный Telegram-опрос (sendPoll) - без LLM, статический пул
    вопросов (см. docstring telegram_engagement.py). Публикует ТОЛЬКО
    в Telegram."""
    if not telegram_publisher.is_configured():
        return

    seconds_elapsed = queue_manager.seconds_since_last_post("telegram_poll")
    min_seconds = config.TELEGRAM_POLL_INTERVAL_HOURS * 3600 + queue_manager.get_jitter_seconds("telegram_poll")

    if seconds_elapsed < min_seconds:
        return
    if not queue_manager.should_retry_now("telegram_poll"):
        return

    poll = telegram_engagement.pick_poll(queue_manager.get_last_telegram_poll())

    try:
        telegram_publisher.publish_poll(poll["question"], poll["options"])
    except telegram_publisher.TelegramPublishError as e:
        logger.warning("Публикация опроса в Telegram не удалась: %s", e)
        queue_manager.set_retry_backoff("telegram_poll", 1)
        return

    logger.info("Опубликован опрос в Telegram: %s", poll["question"])
    queue_manager.set_last_telegram_poll(poll["question"])
    queue_manager.set_last_post_time("telegram_poll")
    queue_manager.roll_new_jitter("telegram_poll", config.TELEGRAM_POLL_JITTER_HOURS * 3600)


def try_publish_telegram_ama() -> None:
    """Приглашение на AMA - без LLM, статический пул текстов (см.
    docstring telegram_engagement.py). Сам разбор ответов на вопросы из
    комментариев - за пределами автоматизации, это делает человек
    вручную отдельным постом позже. Публикует ТОЛЬКО в Telegram."""
    if not telegram_publisher.is_configured():
        return

    seconds_elapsed = queue_manager.seconds_since_last_post("telegram_ama")
    min_seconds = config.TELEGRAM_AMA_INTERVAL_HOURS * 3600 + queue_manager.get_jitter_seconds("telegram_ama")

    if seconds_elapsed < min_seconds:
        return
    if not queue_manager.should_retry_now("telegram_ama"):
        return

    prompt = telegram_engagement.pick_ama_prompt(queue_manager.get_last_telegram_ama_prompt())

    try:
        telegram_publisher.publish_post(prompt)
    except telegram_publisher.TelegramPublishError as e:
        logger.warning("Публикация приглашения на AMA в Telegram не удалась: %s", e)
        queue_manager.set_retry_backoff("telegram_ama", 1)
        return

    logger.info("Опубликовано приглашение на AMA в Telegram")
    queue_manager.set_last_telegram_ama_prompt(prompt)
    queue_manager.set_last_post_time("telegram_ama")
    queue_manager.roll_new_jitter("telegram_ama", config.TELEGRAM_AMA_JITTER_HOURS * 3600)


# ============================================================
# Формат "Предложения по ребалансировке" - ТОЛЬКО Telegram
# (см. rebalance_advisor.py)
# ============================================================

def try_publish_rebalance_report() -> None:
    """ПОЛУавтоматический - бот только ПРЕДЛАГАЕТ кандидатов на пересмотр
    состава Treasury Index, ничего не меняет в BASKET сам (см. docstring
    rebalance_advisor.py). Если кандидатов нет - отчёт не публикуется
    вообще (это нормальный, самый частый исход, не ошибка). Публикует
    ТОЛЬКО в Telegram."""
    if not config.LEGACY_CHANNEL_FORMATS_ENABLED:
        return
    if not telegram_publisher.is_configured():
        return

    seconds_elapsed = queue_manager.seconds_since_last_post("rebalance_report")
    min_seconds = (
        config.REBALANCE_REVIEW_INTERVAL_HOURS * 3600 + queue_manager.get_jitter_seconds("rebalance_report")
    )

    if seconds_elapsed < min_seconds:
        return
    if not queue_manager.should_retry_now("rebalance_report"):
        return

    candidates = rebalance_advisor.find_rebalance_candidates()
    if not candidates:
        logger.info("Ребалансировка: кандидатов на пересмотр состава индекса нет - отчёт не нужен")
        # Не откладываем окно джиттером - следующая проверка пройдёт по
        # тому же базовому интервалу, а не будет искусственно сдвинута
        # тем, что в этот раз предлагать было нечего.
        queue_manager.set_last_post_time("rebalance_report")
        return

    try:
        report_text = rebalance_advisor.build_rebalance_report(candidates)
    except groq_client.GroqRateLimited as e:
        backoff_hours = max(e.retry_after_seconds / 3600, 5 / 60)
        logger.warning("Groq rate limit на отчёте по ребалансировке - жду %.1fч", backoff_hours)
        queue_manager.set_retry_backoff("rebalance_report", backoff_hours)
        return
    except Exception as e:
        logger.error("Ошибка генерации отчёта по ребалансировке: %s", e)
        queue_manager.set_retry_backoff("rebalance_report", 1)
        return

    if report_text is None:
        queue_manager.set_retry_backoff("rebalance_report", 1)
        return

    try:
        telegram_publisher.publish_post(report_text)
    except telegram_publisher.TelegramPublishError as e:
        logger.warning("Публикация отчёта по ребалансировке в Telegram не удалась: %s", e)
        queue_manager.set_retry_backoff("rebalance_report", 1)
        return

    logger.info("Опубликован отчёт по ребалансировке (%d кандидатов) в Telegram", len(candidates))
    queue_manager.set_last_post_time("rebalance_report")
    queue_manager.roll_new_jitter("rebalance_report", config.REBALANCE_REVIEW_JITTER_HOURS * 3600)


# ============================================================
# Формат 2.5: "treasury" - Treasury Index (собственный инфраструктурный индекс)
# ============================================================

def try_publish_treasury_post() -> None:
    seconds_elapsed = queue_manager.seconds_since_last_post("treasury")
    min_seconds = config.TREASURY_INTERVAL_HOURS * 3600 + queue_manager.get_jitter_seconds("treasury")

    if seconds_elapsed < min_seconds:
        return
    if not queue_manager.should_retry_now("treasury"):
        return  # недавно был сбой - ждём отступ, не долбим API на каждом тике
    if not _square_slot_available(fmt="treasury_post"):
        return  # что-то другое недавно вышло в Square - подождём, окно не сгорает

    logger.info("Окно публикации (Treasury Index) открыто - считаю индекс")

    try:
        result = treasury_generator.generate_treasury_post(config.TREASURY_PERIOD_HOURS)
    except groq_client.GroqRateLimited as e:
        backoff_hours = max(e.retry_after_seconds / 3600, 5 / 60)
        logger.warning("Groq rate limit на Treasury Index - жду %.1fч перед следующей попыткой", backoff_hours)
        queue_manager.set_retry_backoff("treasury", backoff_hours)
        return
    except Exception as e:
        logger.error("Ошибка генерации Treasury Index: %s", e)
        queue_manager.set_retry_backoff("treasury", 1)
        return

    if result is None:
        logger.warning("Treasury Index не удалось посчитать (нет данных с Binance) - пропускаю до следующего окна")
        queue_manager.set_retry_backoff("treasury", 1)
        return

    binance_text, telegram_text, _index_result, chart_path, heatmap_path, composition_path = result

    # Square поддерживает карусель из нескольких картинок - отдаём все,
    # что удалось построить. Heatmap первой (самый информативный "снимок
    # периода" каждый раз), дальше equity curve (история), и, если в
    # этот раз сгенерирована, диаграмма состава (редкая, но ценная).
    square_images = [p for p in (heatmap_path, chart_path, composition_path) if p is not None]
    image_paths = square_images or None

    # Telegram/Bluesky (см. _crosspost_to_telegram/_crosspost_to_bluesky)
    # принимают только ОДНУ картинку - приоритет: диаграмма состава,
    # если сгенерирована в этот раз (редкое "особое" событие, стоит
    # выделить), иначе тепловая карта (ценность каждый раз), equity
    # curve сюда намеренно не идёт - она менее нужна как единственная
    # картинка при живом текстовом "с запуска" блоке в самом посте.
    single_image_path = composition_path or heatmap_path

    try:
        published_result = _post("altcoin_basket", binance_text, image_paths=image_paths)
    except binance_publisher.PublishError as e:
        logger.error("Ошибка публикации Treasury Index: %s", e)
        queue_manager.set_retry_backoff("treasury", 2)
        return

    logger.info("Опубликовано (Treasury Index): %s", published_result)
    _crosspost_to_telegram(telegram_text, single_image_path)
    _crosspost_to_bluesky(telegram_text, single_image_path)
    queue_manager.set_last_post_time("treasury")
    queue_manager.set_last_post_time("square_global")
    queue_manager.roll_new_jitter("treasury", config.TREASURY_JITTER_HOURS * 3600)


# ============================================================
# Формат "index_signal" - удобный момент купить/продать монету
# из Treasury Index (умный менеджмент по индексу)
# ============================================================

def try_publish_index_signal_post() -> None:
    seconds_elapsed = queue_manager.seconds_since_last_post("index_signal")
    min_seconds = config.INDEX_SIGNAL_INTERVAL_HOURS * 3600 + queue_manager.get_jitter_seconds("index_signal")

    if seconds_elapsed < min_seconds:
        return
    if not queue_manager.should_retry_now("index_signal"):
        return
    if not _square_slot_available(fmt="index_signal_post"):
        return  # что-то другое недавно вышло в Square - подождём, окно не сгорает

    picked = queue_manager.get_pending_index_signal(config.MIN_INDEX_SIGNAL_SCORE_TO_PUBLISH)
    if picked is None:
        # Нет подходящего сигнала прямо сейчас - это нормально (вселенная
        # всего 15 монет), не двигаем таймер, просто ждём следующего окна.
        return
    idx, signal = picked

    logger.info("Окно публикации (index_signal) открыто - генерирую текст для %s", signal.ticker)

    try:
        binance_text = index_signal_generator.generate_index_signal_post(signal)
    except groq_client.GroqRateLimited as e:
        backoff_hours = max(e.retry_after_seconds / 3600, 5 / 60)
        logger.warning("Groq rate limit на index_signal - жду %.1fч перед следующей попыткой", backoff_hours)
        queue_manager.set_retry_backoff("index_signal", backoff_hours)
        return
    except Exception as e:
        logger.error("Ошибка генерации index_signal для %s: %s", signal.ticker, e)
        if queue_manager.register_failed_index_attempt(idx):
            logger.warning("Сигнал %s выброшен из очереди индекса по лимиту попыток", signal.ticker)
        queue_manager.set_retry_backoff("index_signal", 1)
        return

    try:
        published_result = binance_publisher.publish_post(binance_text)
    except binance_publisher.PublishError as e:
        logger.error("Ошибка публикации index_signal для %s: %s", signal.ticker, e)
        if queue_manager.register_failed_index_attempt(idx):
            logger.warning("Сигнал %s выброшен из очереди индекса по лимиту попыток", signal.ticker)
        queue_manager.set_retry_backoff("index_signal", 2)
        return

    logger.info("Опубликовано (index_signal, %s): %s", signal.ticker, published_result)
    _crosspost_to_telegram(binance_text)
    _crosspost_to_bluesky(binance_text, ticker=signal.ticker)
    queue_manager.clear_pending_index_signal(idx)
    queue_manager.set_last_post_time("index_signal")
    queue_manager.set_last_post_time("square_global")
    queue_manager.roll_new_jitter("index_signal", config.INDEX_SIGNAL_JITTER_HOURS * 3600)


# ============================================================
# Формат 3: "article" - еженедельная статья-сводка
# ============================================================

def try_publish_article_post() -> None:
    seconds_elapsed = queue_manager.seconds_since_last_post("article")
    min_seconds = config.ARTICLE_INTERVAL_HOURS * 3600 + queue_manager.get_jitter_seconds("article")

    if seconds_elapsed < min_seconds:
        return
    if not queue_manager.should_retry_now("article"):
        return  # недавно был сбой - ждём отступ, не долбим API на каждом тике
    if not _square_slot_available(fmt="article_post"):
        return  # что-то другое недавно вышло в Square - подождём, окно не сгорает

    logger.info("Окно публикации (статья) открыто - собираю историю за неделю")

    history = queue_manager.get_digest_history(min_seconds)
    try:
        result = article_generator.generate_weekly_article(history)
    except groq_client.GroqRateLimited as e:
        # Groq сам сказал, сколько ждать (Retry-After) - используем это,
        # а не фиксированные 2 часа на глазок. Минимум 5 минут, чтобы не
        # долбить API почти сразу же, если Retry-After окажется крошечным.
        backoff_hours = max(e.retry_after_seconds / 3600, 5 / 60)
        logger.warning(
            "Groq rate limit на статье - жду %.1fч перед следующей попыткой", backoff_hours,
        )
        queue_manager.set_retry_backoff("article", backoff_hours)
        return
    except Exception as e:
        logger.error("Ошибка генерации статьи: %s", e)
        queue_manager.set_retry_backoff("article", 2)
        return

    if result is None:
        logger.warning("Недостаточно данных для статьи - пропускаю до следующего окна")
        # сдвигаем таймер, чтобы не пытаться каждую минуту - попробуем
        # снова через обычный интервал, а не спамить логи
        queue_manager.set_last_post_time("article")
        queue_manager.roll_new_jitter("article", config.ARTICLE_JITTER_HOURS * 3600)
        return

    title, body, _ = result
    ok, reason = article_generator.validate_article_text(title, body, history)
    if not ok:
        logger.error("Статья не прошла проверку, публикация отменена: %s", reason)
        queue_manager.set_retry_backoff("article", 2)
        return

    try:
        cover_path = article_generator.generate_cover_image()
    except Exception as e:
        logger.warning("Не удалось сгенерировать обложку для статьи: %s", e)
        cover_path = None

    try:
        published_result = binance_publisher.publish_article(
            title, f"{body}\n\n{post_format.square_article_hashtags_line()}", cover_path
        )
    except binance_publisher.PublishError as e:
        logger.error("Ошибка публикации статьи: %s", e)
        queue_manager.set_retry_backoff("article", 2)
        return

    logger.info("Опубликовано (статья): %s", published_result)
    _crosspost_to_telegram(f"{title}\n\n{body}", cover_path)
    # Обложка для Bluesky - тот же локальный файл, что уже был загружен
    # на Binance Square (uploadBlob в AT Protocol требует сырые байты,
    # не URL - см. bluesky_publisher).
    _crosspost_to_bluesky(f"{title}\n\n{body}", cover_path)
    queue_manager.set_last_post_time("article")
    queue_manager.roll_new_jitter("article", config.ARTICLE_JITTER_HOURS * 3600)


def try_publish_accuracy_report() -> None:
    """Еженедельный отчёт точности сигналов (win-rate, средний % результата)
    на основе outcome_tracker (Фаза 1). Та же схема backoff/jitter, что
    у treasury/article - см. try_publish_treasury_post выше."""
    seconds_elapsed = queue_manager.seconds_since_last_post("accuracy_report")
    min_seconds = config.ACCURACY_REPORT_INTERVAL_HOURS * 3600 + queue_manager.get_jitter_seconds("accuracy_report")

    if seconds_elapsed < min_seconds:
        return
    if not queue_manager.should_retry_now("accuracy_report"):
        return  # недавно был сбой - ждём отступ, не долбим API на каждом тике
    if not _square_slot_available(fmt="accuracy_report"):
        return  # что-то другое недавно вышло в Square - подождём, окно не сгорает

    logger.info("Окно публикации (отчёт точности) открыто - считаю статистику")

    try:
        result = accuracy_report_generator.generate_accuracy_report_post()
    except groq_client.GroqRateLimited as e:
        backoff_hours = max(e.retry_after_seconds / 3600, 5 / 60)
        logger.warning("Groq rate limit на отчёте точности - жду %.1fч перед следующей попыткой", backoff_hours)
        queue_manager.set_retry_backoff("accuracy_report", backoff_hours)
        return
    except Exception as e:
        logger.error("Ошибка генерации отчёта точности: %s", e)
        queue_manager.set_retry_backoff("accuracy_report", 1)
        return

    if result is None:
        # Недостаточно закрытых сигналов за период - не сбой, а штатная
        # ситуация (например, только что включили трекинг). Сдвигаем
        # таймер на обычный интервал, а не долбим каждый тик.
        logger.info("Недостаточно данных для отчёта точности - пропускаю до следующего окна")
        queue_manager.set_last_post_time("accuracy_report")
        queue_manager.roll_new_jitter("accuracy_report", config.ACCURACY_REPORT_JITTER_HOURS * 3600)
        return

    binance_text, telegram_text, chart_path = result

    try:
        published_result = binance_publisher.publish_post(
            binance_text, image_paths=[chart_path] if chart_path else None,
        )
    except binance_publisher.PublishError as e:
        logger.error("Ошибка публикации отчёта точности: %s", e)
        queue_manager.set_retry_backoff("accuracy_report", 2)
        return

    logger.info("Опубликован отчёт точности: %s", published_result)
    _crosspost_to_telegram(telegram_text, image_path=chart_path)
    _crosspost_to_bluesky(telegram_text, image_path=chart_path)
    queue_manager.set_last_post_time("accuracy_report")
    queue_manager.set_last_post_time("square_global")
    queue_manager.roll_new_jitter("accuracy_report", config.ACCURACY_REPORT_JITTER_HOURS * 3600)


def try_publish_loss_review() -> None:
    """Разбор неудачных сигналов за период (Фаза 4, вторая часть) - та же
    схема backoff/jitter, что у accuracy_report/treasury/article выше."""
    seconds_elapsed = queue_manager.seconds_since_last_post("loss_review")
    min_seconds = config.LOSS_REVIEW_INTERVAL_HOURS * 3600 + queue_manager.get_jitter_seconds("loss_review")

    if seconds_elapsed < min_seconds:
        return
    if not queue_manager.should_retry_now("loss_review"):
        return  # недавно был сбой - ждём отступ, не долбим API на каждом тике
    if not _square_slot_available(fmt="loss_review"):
        return  # что-то другое недавно вышло в Square - подождём, окно не сгорает

    logger.info("Окно публикации (разбор промахов) открыто - собираю закрытые убыточные сигналы")

    try:
        result = loss_review_generator.generate_loss_review_post()
    except groq_client.GroqRateLimited as e:
        backoff_hours = max(e.retry_after_seconds / 3600, 5 / 60)
        logger.warning("Groq rate limit на разборе промахов - жду %.1fч перед следующей попыткой", backoff_hours)
        queue_manager.set_retry_backoff("loss_review", backoff_hours)
        return
    except Exception as e:
        logger.error("Ошибка генерации разбора промахов: %s", e)
        queue_manager.set_retry_backoff("loss_review", 1)
        return

    if result is None:
        # Недостаточно убыточных сигналов за период - не сбой, а штатная
        # ситуация (в том числе хорошая - значит, стратегия давно не мажет).
        logger.info("Недостаточно убыточных сигналов для разбора промахов - пропускаю до следующего окна")
        queue_manager.set_last_post_time("loss_review")
        queue_manager.roll_new_jitter("loss_review", config.LOSS_REVIEW_JITTER_HOURS * 3600)
        return

    binance_text, telegram_text = result

    try:
        published_result = binance_publisher.publish_post(binance_text)
    except binance_publisher.PublishError as e:
        logger.error("Ошибка публикации разбора промахов: %s", e)
        queue_manager.set_retry_backoff("loss_review", 2)
        return

    logger.info("Опубликован разбор промахов: %s", published_result)
    _crosspost_to_telegram(telegram_text)
    _crosspost_to_bluesky(telegram_text)
    queue_manager.set_last_post_time("loss_review")
    queue_manager.set_last_post_time("square_global")
    queue_manager.roll_new_jitter("loss_review", config.LOSS_REVIEW_JITTER_HOURS * 3600)


# ============================================================
# Общий цикл
# ============================================================

def _check_dead_mans_switch() -> None:
    """Если currency-формат не публиковался дольше config.DEAD_MANS_SWITCH_HOURS
    часов - это, скорее всего, не штатное "нет хороших сигналов" (такое
    бывает часами), а признак реальной поломки. Шлём алерт владельцу
    (троттлится внутри alerting.send_owner_alert - не чаще раза в тот
    же период, чтобы не долбить в личку каждые 10 минут)."""
    elapsed_hours = queue_manager.seconds_since_last_post("currency") / 3600
    if elapsed_hours == float("inf"):
        return  # бот ни разу ещё не публиковал - это старт, а не сбой
    if elapsed_hours >= config.DEAD_MANS_SWITCH_HOURS:
        alerting.send_owner_alert(
            "dead_mans_switch_currency",
            f"Бот не публиковал сигналы уже {elapsed_hours:.1f}ч "
            f"(порог: {config.DEAD_MANS_SWITCH_HOURS}ч). Возможно, сломался "
            f"источник сигналов, протух API-ключ, или перестал запускаться workflow "
            f"- стоит проверить Actions и check_state.py.",
            min_repeat_hours=config.DEAD_MANS_SWITCH_HOURS,
        )


def tick() -> None:
    try:
        if config.FUTURES_SCANNER_TRADING_ENABLED:
            __import__("futures_ledger").mark_enabled()
        queue_manager.prune_expired_entries(config.SIGNAL_MAX_AGE_HOURS)

        try:
            outcome_summary = outcome_tracker.check_open_outcomes()
            if outcome_summary["closed"]:
                logger.info(
                    "Трекинг результатов: закрыто %d, ещё открыто %d",
                    outcome_summary["closed"], outcome_summary["still_open"],
                )
                _post_outcome_updates_to_bluesky(outcome_summary["closed_records"])
                if config.WIN_CELEBRATIONS_ENABLED:
                    _publish_win_celebrations(outcome_summary["closed_records"])
        except Exception:
            logger.exception("Ошибка проверки открытых результатов - пропускаю до следующего тика")

        try:
            # Дёшево (без сети, работает по уже посчитанным closed_outcomes) -
            # можно пересчитывать каждый тик, не только по расписанию.
            strategy_tuner.recompute_adjustments()
        except Exception:
            logger.exception("Ошибка автокоррекции тактики - пропускаю до следующего тика")

        try:
            _check_dead_mans_switch()
        except Exception:
            logger.exception("Ошибка проверки dead man's switch - пропускаю до следующего тика")

        try:
            _process_pending_crossposts()
        except Exception:
            logger.exception("Ошибка обработки отложенных кроспостов - пропускаю до следующего тика")

        queue_manager.prune_expired_index_signals(config.INDEX_SIGNAL_MAX_AGE_HOURS)
        try:
            # В отличие от общего сканера, здесь вселенная всего 15 монет -
            # сканируем каждый тик независимо от окна публикации (дёшево),
            # публикация всё равно ограничена своим отдельным интервалом
            # в try_publish_index_signal_post().
            if config.INDEX_SIGNALS_ENABLED:
                index_signal_scanner.run_index_scan()
        except Exception:
            logger.exception("Ошибка в сканере индекс-сигналов - пропускаю до следующего тика")

        seconds_elapsed = queue_manager.seconds_since_last_post("currency")
        min_seconds = config.MIN_POST_INTERVAL_HOURS * 3600 + queue_manager.get_jitter_seconds("currency")
        seconds_until_window = min_seconds - seconds_elapsed

        # "Активный" режим: окно публикации уже открыто (seconds_until_window <= 0)
        # или откроется в ближайшие ACTIVE_WINDOW_LOOKAHEAD_MINUTES. Только в этом
        # режиме дёргаем сканер и канал - до этого момента нет смысла собирать
        # сигналы, которые всё равно устареют за несколько часов ожидания.
        window_active = seconds_until_window <= config.ACTIVE_WINDOW_LOOKAHEAD_MINUTES * 60

        if window_active:
            check_for_new_signals()
            try:
                if config.LEGACY_SCANNER_ENABLED:
                    scanner.run_scan()
            except Exception:
                logger.exception("Ошибка в собственном сканере сигналов - пропускаю до следующего тика")
        else:
            logger.info(
                "Окно публикации (валюта) откроется через %.0f мин - сканирование "
                "пропущено на этом тике (активный режим начнётся за %.0f мин до окна)",
                seconds_until_window / 60, config.ACTIVE_WINDOW_LOOKAHEAD_MINUTES,
            )

        try_publish_emergency_post()
        try_publish_trend_breakout()
        try_publish_rsi_alert()
        try_send_rsi_telegram()
        try_publish_market_shock()
        try_publish_binance_breaking()
        try_publish_breaking_news()
        try_publish_volume_alert()
        try_publish_hot_mover()   # срочное: раньше плановых слотов, иначе их интервал задержит пост про скачок
        try_publish_level_check()   # раньше обычных слотов: иначе плотный график постов отодвигает серию
        try_publish_market_digest()
        try_publish_news_explainer()   # до плановых форматов: при дневном лимите они иначе всегда занимают слот первыми
        try_publish_fng_post()   # дневной слот: идёт раньше событийных форматов, иначе они забирают окно
        try_publish_square_question()
        try_publish_wry()
        try_publish_quick_setup()
        run_smart_money_watch()
        try_publish_video_news()
        try_publish_mover_result()
        try_publish_mover_followup()
        try_publish_video()
        try_publish_video_map()
        try_publish_video_replay()
        try_publish_anchor()
        try_publish_funding_radar()
        try:
            run_telegram_bot()
        except Exception:
            logger.exception("Telegram-бот: ошибка")
        try_publish_crowd_result()
        try_publish_listing_announcement()
        try_publish_listing_report()
        try_publish_binance_alerts()
        try_track_basket()
        try_publish_momentum()
        try_publish_weekly_brief()
        try_publish_news_radar()
        if config.LEGACY_SCANNER_ENABLED:
            try_publish_currency_post()
        try_publish_hypothetical_post()
        try_publish_opinion_post()
        try_publish_news_take()
        try_publish_hot_take()
        try_publish_mini_lesson()
        try_publish_audience_question()
        try_publish_telegram_glossary()
        try_publish_telegram_poll()
        try_publish_telegram_ama()
        try_publish_rebalance_report()
        try_publish_treasury_post()
        if config.LEGACY_SCANNER_ENABLED:
            try_publish_article_post()
        if config.LEGACY_SCANNER_ENABLED:
            try_publish_accuracy_report()
        if config.LEGACY_SCANNER_ENABLED:
            try_publish_loss_review()
        if config.INDEX_SIGNALS_ENABLED:
            try_publish_index_signal_post()
    except Exception as e:
        logger.exception("Неожиданная ошибка в основном цикле")
        alerting.send_owner_alert(
            "tick_unhandled_exception",
            f"Необработанная ошибка в основном цикле бота: {type(e).__name__}: {e}\n"
            f"Подробности - в логе запуска (Actions -> последний run -> Run one bot check).",
        )


def main() -> None:
    missing = config.validate_config()
    if missing:
        logger.error(
            "Не заполнены обязательные переменные в .env: %s. "
            "Заполни их и перезапусти бота.",
            ", ".join(missing),
        )
        return

    once = "--once" in sys.argv

    logger.info(
        "Бот запущен. Интервал проверки: %sс. Окна публикации - валюта: %sч, мнение: %sч, "
        "treasury: %sч, статья: %sч, отчёт точности: %sч, новость: enabled=%s (мин. %sд между постами, канал %s)",
        config.POLL_INTERVAL_SECONDS, config.MIN_POST_INTERVAL_HOURS,
        config.OPINION_INTERVAL_HOURS, config.TREASURY_INTERVAL_HOURS, config.ARTICLE_INTERVAL_HOURS,
        config.ACCURACY_REPORT_INTERVAL_HOURS,
        config.NEWS_TAKE_ENABLED, news_opinion_generator.MIN_DAYS_BETWEEN_NEWS_POSTS, config.NEWS_SOURCE_CHANNEL,
    )

    if once:
        # Режим разового запуска (GitHub Actions: python main.py --once) -
        # делаем ровно один проход и выходим, НЕ запускаем планировщик,
        # иначе процесс зависнет навсегда (BlockingScheduler.start()
        # никогда не возвращает управление).
        logger.info("Режим --once: запуск одного тика")
        tick()
        fast_lane()
        logger.info("Тик завершён, выход")
        return

    scheduler = BlockingScheduler()
    scheduler.add_job(tick, "interval", seconds=config.POLL_INTERVAL_SECONDS, next_run_time=None)
    tick()  # сразу один проход при старте, не дожидаясь первого интервала
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("Бот остановлен.")


if __name__ == "__main__":
    main()