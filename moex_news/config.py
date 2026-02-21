
from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Optional



CAPTCHA_API_KEY: str = "bebdcdbe22f1b5bf702071513c7b08af"


@dataclass(frozen=True)
class MoexNewsConfig:

    base_url: str = "https://www.moex.com"
    news_path: str = "/ru/news/"
    news_url: str = field(init=False)
    rss_path: str = "/s355"
    rss_url: str = field(init=False)

    output_dir: Path = field(default_factory=lambda: Path("data"))
    output_filename: str = "moex_news.txt"
    output_path: Path = field(init=False)

    poll_interval_seconds: int = 3600
    request_timeout_ms: int = 30_000
    page_load_wait_seconds: float = 10.0

    captcha_api_key: Optional[str] = field(
        default_factory=lambda: CAPTCHA_API_KEY or os.environ.get("TWO_CAPTCHA_API_KEY") or None
    )

    user_agent: str = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )

    def __post_init__(self) -> None:
        object.__setattr__(self, "news_url", self.base_url + self.news_path)
        object.__setattr__(self, "rss_url", self.base_url + self.rss_path)
        object.__setattr__(self, "output_path", self.output_dir / self.output_filename)

    def ensure_output_dir(self) -> None:
        self.output_dir.mkdir(parents=True, exist_ok=True)


def get_default_dates() -> tuple[date, date]:
    today = date.today()
    return today, today - timedelta(days=1)
