
from __future__ import annotations

import logging
import time
from typing import Optional

from .captcha import (
    get_all_data_sitekeys_for_debug,
    get_sitekeys,
    get_turnstile_sitekey,
    is_captcha_page,
    solve_recaptcha,
    solve_turnstile,
)
from .config import MoexNewsConfig

logger = logging.getLogger(__name__)


def fetch_html(url: str, config: MoexNewsConfig) -> Optional[str]:

    try:
        from playwright.sync_api import sync_playwright
        from playwright_stealth import Stealth
    except ImportError as e:
        raise ImportError(
            "Нужны: pip install playwright playwright-stealth && playwright install chromium"
        ) from e

    with Stealth().use_sync(sync_playwright()) as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-blink-features=AutomationControlled"],
        )
        try:
            context = browser.new_context(
                user_agent=config.user_agent,
                viewport={"width": 1920, "height": 1080},
                ignore_https_errors=True,
                locale="ru-RU",
            )
            page = context.new_page()
            page.set_default_timeout(config.request_timeout_ms)
            page.goto(url, wait_until="domcontentloaded")
            time.sleep(config.page_load_wait_seconds)

            html = page.content()
            if not is_captcha_page(html, url):
                return html

            v2_key, v3_key = get_sitekeys(html)
            turnstile_key = get_turnstile_sitekey(html)
            if v3_key or v2_key or turnstile_key:
                logger.info(
                    "Обнаружена капча: reCAPTCHA v3=%s, v2=%s, Turnstile=%s",
                    bool(v3_key), bool(v2_key), bool(turnstile_key),
                )

            if v3_key and solve_recaptcha(page, v3_key, url, config, version="v3"):
                time.sleep(2)
                _submit_form(page)
                time.sleep(config.page_load_wait_seconds)
                html = page.content()
                if not is_captcha_page(html, url):
                    return html
            if v2_key and solve_recaptcha(page, v2_key, url, config, version="v2"):
                time.sleep(2)
                _submit_form(page)
                time.sleep(config.page_load_wait_seconds)
                html = page.content()
                if not is_captcha_page(html, url):
                    return html

            if turnstile_key and solve_turnstile(page, turnstile_key, url, config):
                time.sleep(2)
                _submit_form(page)
                time.sleep(config.page_load_wait_seconds)
                html = page.content()
                if not is_captcha_page(html, url):
                    return html

            all_keys = get_all_data_sitekeys_for_debug(html)
            if all_keys:
                logger.warning(
                    "Капча не решена. На странице найдены data-sitekey (формат не распознан): %s",
                    [k[:40] + ("..." if len(k) > 40 else "") for k in all_keys],
                )
            else:
                logger.warning(
                    "Капча не решена: на странице нет подходящего sitekey. Возвращаем HTML — парсер попробует извлечь новости."
                )

            return html
        except Exception as e:
            logger.exception("Playwright: %s", e)
            return None
        finally:
            browser.close()


def _submit_form(page) -> None:
    page.evaluate("() => { const f = document.querySelector('form'); if (f) f.submit(); }")
