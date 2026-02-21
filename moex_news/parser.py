
from __future__ import annotations

import logging
import re
import xml.etree.ElementTree as ET
from datetime import date, datetime
from html import unescape
from typing import List, Optional
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from .config import MoexNewsConfig
from .models import NewsItem

logger = logging.getLogger(__name__)

NEWS_LIST_SELECTORS = [
    "div.news-list ul li",
    "ul.news-list li",
    "div.news_item",
    "article.news",
    "div.list-item",
    ".news-list li",
    "div[class*='news'] ul li",
    "ul li a[href*='/n']",
]

NEWS_LINK_PATTERN = re.compile(r"/n\d+", re.I)


def _normalize_text(s: Optional[str]) -> str:
    if s is None:
        return ""
    return " ".join(unescape(s).split()).strip()


def _parse_date_str(s: Optional[str]) -> Optional[datetime]:
    if not s:
        return None
    s = _normalize_text(s)
    for fmt in (
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d %H:%M:%S",
        "%d.%m.%Y %H:%M",
        "%d.%m.%Y",
        "%Y-%m-%d",
    ):
        try:
            return datetime.strptime(s[: len(s)].strip(), fmt)
        except ValueError:
            continue
    return None


def _parse_date_only(s: Optional[str]) -> Optional[date]:
    if not s:
        return None
    dt = _parse_date_str(s)
    return dt.date() if dt else None


def parse_news_html(html: str, base_url: str, config: MoexNewsConfig) -> List[NewsItem]:

    soup = BeautifulSoup(html, "lxml")
    if not soup:
        soup = BeautifulSoup(html, "html.parser")
    items: List[NewsItem] = []
    seen_urls: set[str] = set()

    # 1) Поиск ссылок вида /n12345
    for a in soup.find_all("a", href=True):
        href = a.get("href", "")
        if not NEWS_LINK_PATTERN.search(href):
            continue
        full_url = urljoin(base_url, href)
        if full_url in seen_urls:
            continue
        seen_urls.add(full_url)
        title = _normalize_text(a.get_text())
        if not title or len(title) < 3:
            continue
        parent = a.parent
        date_str = None
        for _ in range(5):
            if parent is None:
                break
            text = parent.get_text()
            date_match = re.search(
                r"(\d{1,2})\.(\d{1,2})\.(\d{4})|\d{4}-\d{2}-\d{2}", text
            )
            if date_match:
                date_str = date_match.group(0)
                break
            parent = parent.parent if hasattr(parent, "parent") else None
        items.append(
            NewsItem(
                title=title,
                url=full_url,
                published_date=_parse_date_only(date_str),
                summary="",
            )
        )

    for selector in NEWS_LIST_SELECTORS:
        for el in soup.select(selector):
            link = el.find("a", href=NEWS_LINK_PATTERN)
            if not link:
                continue
            href = link.get("href", "")
            full_url = urljoin(base_url, href)
            if full_url in seen_urls:
                continue
            seen_urls.add(full_url)
            title = _normalize_text(link.get_text())
            if not title:
                title = _normalize_text(el.get_text())[:200]
            date_el = el.find(class_=re.compile(r"date|time", re.I)) or el
            date_str = date_el.get_text() if date_el else None
            items.append(
                NewsItem(
                    title=title,
                    url=full_url,
                    published_date=_parse_date_only(date_str),
                    summary="",
                )
            )

    logger.info("Из HTML получено новостей: %s", len(items))
    return items


def parse_rss(rss_text: str, base_url: str) -> List[NewsItem]:

    items: List[NewsItem] = []
    try:
        root = ET.fromstring(rss_text)
    except ET.ParseError as e:
        logger.warning("Ошибка разбора RSS: %s", e)
        return items

    ns = {
        "rss": "http://purl.org/rss/1.0/",
        "dc": "http://purl.org/dc/elements/1.1/",
        "content": "http://purl.org/rss/1.0/modules/content/",
    }
    # channel/item или item на верхнем уровне
    for item_el in root.findall(".//item") or root.findall(".//rss:item", ns):
        title_el = item_el.find("title") or item_el.find("rss:title", ns)
        link_el = item_el.find("link") or item_el.find("rss:link", ns)
        if link_el is None or link_el.text is None:
            continue
        url = link_el.text.strip()
        if not url.startswith("http"):
            url = urljoin(base_url, url)
        title = _normalize_text(title_el.text if title_el is not None else "")
        if not title:
            continue
        date_el = (
            item_el.find("pubDate")
            or item_el.find("dc:date", ns)
            or item_el.find("rss:pubDate", ns)
        )
        pub_dt = None
        if date_el is not None and date_el.text:
            pub_dt = _parse_date_str(date_el.text.strip())
        desc_el = item_el.find("description") or item_el.find("content:encoded", ns)
        summary = _normalize_text(desc_el.text if desc_el is not None else "")
        items.append(
            NewsItem(
                title=title,
                url=url,
                published_datetime=pub_dt,
                published_date=pub_dt.date() if pub_dt else None,
                summary=summary,
            )
        )
    logger.info("Из RSS получено новостей: %s", len(items))
    return items


def filter_items_by_dates(
    items: List[NewsItem],
    dates: List[date],
) -> List[NewsItem]:

    date_set = set(dates)
    result = [
        it
        for it in items
        if it.date_key is not None and it.date_key in date_set
    ]

    first = min(date_set) if date_set else None
    for it in items:
        if it.date_key is None and first is not None:
            result.append(
                NewsItem(
                    title=it.title,
                    url=it.url,
                    published_date=first,
                    published_datetime=it.published_datetime,
                    summary=it.summary,
                    body=it.body,
                    category=it.category,
                )
            )
    return result
