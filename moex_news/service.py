
from __future__ import annotations

import logging
from datetime import date
from typing import List

from .config import MoexNewsConfig, get_default_dates
from .fetcher import fetch_html
from .models import NewsItem
from .parser import filter_items_by_dates, parse_news_html, parse_rss
from .storage import append_today_news, save_news

logger = logging.getLogger(__name__)


def fetch_all_news(config: MoexNewsConfig) -> List[NewsItem]:

    combined: List[NewsItem] = []
    seen: set[str] = set()

    html = fetch_html(config.news_url, config)
    if html:
        items = parse_news_html(html, config.base_url, config)
        for it in items:
            if it.url not in seen:
                seen.add(it.url)
                combined.append(it)

    rss_html = fetch_html(config.rss_url, config)
    if rss_html and "<?xml" in rss_html[:100]:
        rss_items = parse_rss(rss_html, config.base_url)
        for it in rss_items:
            if it.url not in seen:
                seen.add(it.url)
                combined.append(it)

    return combined


def run_full_parse(
    config: MoexNewsConfig,
    date1: date | None = None,
    date2: date | None = None,
) -> None:

    if date1 is None or date2 is None:
        date1, date2 = get_default_dates()
    dates = [date1, date2]
    logger.info("Полный парсинг за даты: %s", dates)
    items = fetch_all_news(config)
    filtered = filter_items_by_dates(items, dates)
    if not filtered:
        logger.warning("Нет новостей за выбранные даты. Сохраняем все полученные.")
        filtered = items
    save_news(config, filtered, only_today=False)


def run_today_incremental(config: MoexNewsConfig) -> None:

    logger.info("Проверка новых новостей за сегодня...")
    items = fetch_all_news(config)
    today = date.today()
    today_items = [it for it in items if it.date_key == today]
    if not today_items:
        logger.info("Нет новостей за сегодня для добавления.")
        return
    append_today_news(config, today_items)
