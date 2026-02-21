

from __future__ import annotations

import logging
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Dict, List, Set

from .config import MoexNewsConfig
from .models import NewsItem

logger = logging.getLogger(__name__)

SECTION_HEADER = "--- {date} ---"


def _parse_existing_file(path: Path) -> Dict[date, List[NewsItem]]:

    by_date: Dict[date, List[NewsItem]] = defaultdict(list)
    if not path.exists():
        return by_date
    current_date: date | None = None
    current_lines: List[str] = []
    seen_urls: Set[str] = set()

    def flush_current() -> None:
        if current_date is None or not current_lines:
            return
        text = "\n".join(current_lines)

        title = ""
        url = ""
        for line in text.split("\n"):
            if line.startswith("Заголовок: "):
                title = line[11:].strip()
            elif line.startswith("Ссылка: "):
                url = line[8:].strip()
                if url and url not in seen_urls:
                    seen_urls.add(url)
                    by_date[current_date].append(
                        NewsItem(
                            title=title or "Без заголовка",
                            url=url,
                            published_date=current_date,
                            summary="",
                        )
                    )
                title = ""
                url = ""

    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if line.startswith("--- ") and line.endswith(" ---"):
                flush_current()
                try:
                    current_date = date.fromisoformat(
                        line[4 : line.index(" ---")]
                    )
                except ValueError:
                    current_date = None
                current_lines = []
            else:
                current_lines.append(line)
    flush_current()
    return by_date


def _all_news_by_date(
    config: MoexNewsConfig,
    existing_by_date: Dict[date, List[NewsItem]],
    new_items: List[NewsItem],
    only_append_date: date | None,
) -> Dict[date, List[NewsItem]]:

    existing_urls: Set[str] = set()
    for items in existing_by_date.values():
        for it in items:
            existing_urls.add(it.url)

    by_date: Dict[date, List[NewsItem]] = defaultdict(list)
    for d, items in existing_by_date.items():
        if only_append_date is not None and d != only_append_date:
            by_date[d] = list(items)
            continue
        by_date[d] = list(items)
        for it in items:
            existing_urls.add(it.url)

    for it in new_items:
        if it.url in existing_urls:
            continue
        d = it.date_key or only_append_date
        if d is None:
            continue
        if only_append_date is not None and d != only_append_date:
            continue
        existing_urls.add(it.url)
        by_date[d].append(it)

    return by_date


def save_news(
    config: MoexNewsConfig,
    new_items: List[NewsItem],
    only_today: bool = False,
) -> None:

    config.ensure_output_dir()
    path = config.output_path
    existing = _parse_existing_file(path)
    only_append_date = date.today() if only_today else None
    by_date = _all_news_by_date(config, existing, new_items, only_append_date)
    if not by_date:
        logger.info("Нет новостей для записи.")
        return
    sorted_dates = sorted(by_date.keys(), reverse=True)
    lines: List[str] = []
    for d in sorted_dates:
        lines.append(SECTION_HEADER.format(date=d.isoformat()))
        for item in by_date[d]:
            lines.append(item.to_text_block())
    content = "\n".join(lines)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    logger.info("Записано в %s", path)


def append_today_news(config: MoexNewsConfig, new_items: List[NewsItem]) -> None:

    today = date.today()
    today_items = [it for it in new_items if it.date_key == today]
    if not today_items:
        return
    save_news(config, today_items, only_today=True)
