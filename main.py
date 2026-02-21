# -*- coding: utf-8 -*-
"""
Точка входа: полный парсинг за две даты и почасовая проверка новых новостей за сегодня.

Запуск:
  python main.py                    — один полный парсинг и выход
  python main.py --schedule          — полный парсинг + фоновая проверка раз в час
  python main.py --schedule --interval 3600  — интервал в секундах (по умолчанию 3600)
"""

from __future__ import annotations

import argparse
import logging
import signal
import sys
from pathlib import Path

# Корень проекта в PYTHONPATH для импорта moex_news
sys.path.insert(0, str(Path(__file__).resolve().parent))

from moex_news.config import MoexNewsConfig
from moex_news.service import run_full_parse, run_today_incremental

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

_shutdown = False


def _sig_handler(_signum, _frame):
    global _shutdown
    _shutdown = True


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Парсинг новостей и пресс-релизов Московской Биржи (MOEX)."
    )
    parser.add_argument(
        "--schedule",
        action="store_true",
        help="После полного парсинга запустить почасовую проверку новых новостей за сегодня",
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=3600,
        metavar="SEC",
        help="Интервал проверки в секундах (по умолчанию 3600)",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Директория для файла выгрузки (по умолчанию: data)",
    )
    args = parser.parse_args()

    config = MoexNewsConfig(
        output_dir=args.output_dir if args.output_dir is not None else Path("data"),
    )

    run_full_parse(config)

    if not args.schedule:
        return 0

    try:
        import schedule
    except ImportError:
        logger.warning(
            "Пакет schedule не установлен. Установите: pip install schedule. "
            "Запускаю простой цикл с time.sleep."
        )
        schedule = None

    signal.signal(signal.SIGINT, _sig_handler)
    signal.signal(signal.SIGTERM, _sig_handler)

    if schedule:
        schedule.every(args.interval).seconds.do(
            lambda: run_today_incremental(config)
        )
        logger.info("Почасовая проверка включена (интервал %s с). Ctrl+C для выхода.", args.interval)
        while not _shutdown:
            schedule.run_pending()
            import time
            time.sleep(60)
    else:
        import time
        logger.info("Проверка каждые %s с. Ctrl+C для выхода.", args.interval)
        while not _shutdown:
            time.sleep(args.interval)
            run_today_incremental(config)

    return 0


if __name__ == "__main__":
    sys.exit(main())
