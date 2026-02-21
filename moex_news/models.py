

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Optional


@dataclass
class NewsItem:

    title: str
    url: str
    published_date: Optional[date] = None
    published_datetime: Optional[datetime] = None
    summary: str = ""
    body: str = ""
    category: str = ""

    @property
    def date_key(self) -> Optional[date]:

        if self.published_date:
            return self.published_date
        if self.published_datetime:
            return self.published_datetime.date()
        return None

    def to_text_block(self) -> str:

        lines = [
            f"Заголовок: {self.title}",
            f"Ссылка: {self.url}",
        ]
        if self.published_datetime:
            lines.append(f"Дата/время: {self.published_datetime.isoformat()}")
        elif self.published_date:
            lines.append(f"Дата: {self.published_date.isoformat()}")
        if self.category:
            lines.append(f"Категория: {self.category}")
        if self.summary:
            lines.append(f"Кратко: {self.summary}")
        if self.body:
            lines.append(f"Текст: {self.body}")
        lines.append("")
        return "\n".join(lines)
