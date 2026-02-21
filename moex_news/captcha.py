
from __future__ import annotations

import logging
import re
from typing import Optional, Tuple

from .config import MoexNewsConfig

logger = logging.getLogger(__name__)

RECAPTCHA_SITEKEY_PATTERN = re.compile(r"^6L[a-zA-Z0-9_-]{33,48}$")

TURNSTILE_SITEKEY_PATTERN = re.compile(r"^[0-3]x[A-Za-z0-9_-]{20,60}$")


def is_captcha_page(html: str, url: str = "") -> bool:

    if not html:
        return False
    text = html.lower()
    if "g-recaptcha" in text and "data-sitekey" in text:
        return True
    if "cf-turnstile" in text or ('class="turnstile"' in text and "data-sitekey" in text):
        return True
    if "challenge-form" in text or "cf-browser-verification" in text or "cf_chl_opt" in text:
        return True
    if "<title>" in html:
        title = re.search(r"<title[^>]*>([^<]+)</title>", html, re.I | re.S)
        if title:
            t = title.group(1).lower()
            if "just a moment" in t or "attention required" in t or "one more step" in t:
                return True
            if "проверка" in t and ("браузера" in t or "подключения" in t):
                return True
    return False


def _valid_recaptcha_key(key: Optional[str]) -> bool:
    return bool(key and RECAPTCHA_SITEKEY_PATTERN.match(key.strip()))


def _valid_turnstile_key(key: Optional[str]) -> bool:
    return bool(key and TURNSTILE_SITEKEY_PATTERN.match(key.strip()))


def get_sitekeys(html: str) -> Tuple[Optional[str], Optional[str]]:

    v2_candidates: list[str] = []
    v3_candidates: list[str] = []

    for m in re.finditer(r'data-sitekey=["\']([^"\']+)["\']', html, re.I):
        v2_candidates.append(m.group(1).strip())
    for m in re.finditer(r'sitekey["\']?\s*[:=]\s*["\']([^"\']+)["\']', html, re.I):
        v2_candidates.append(m.group(1).strip())
    for m in re.finditer(r'(?:recaptcha\.net|google\.com/recaptcha/api)[^"\'?]*[?&]k=([^&"\']+)', html, re.I):
        v2_candidates.append(m.group(1).strip())

    for m in re.finditer(r'recaptcha/api\.js\?render=([^&"\'\s]+)', html, re.I):
        v3_candidates.append(m.group(1).strip())
    for m in re.finditer(r'grecaptcha\.execute\s*\(\s*["\']([^"\']+)["\']', html, re.I):
        v3_candidates.append(m.group(1).strip())

    v2 = next((k for k in v2_candidates if _valid_recaptcha_key(k)), None)
    v3 = next((k for k in v3_candidates if _valid_recaptcha_key(k)), None)
    return (v2, v3)


def get_turnstile_sitekey(html: str) -> Optional[str]:
    for m in re.finditer(r'cf-turnstile[^>]+data-sitekey=["\']([^"\']+)["\']', html, re.I | re.S):
        k = m.group(1).strip()
        if _valid_turnstile_key(k):
            return k
    for m in re.finditer(r'turnstile[^>]+data-sitekey=["\']([^"\']+)["\']', html, re.I | re.S):
        k = m.group(1).strip()
        if _valid_turnstile_key(k):
            return k
    for m in re.finditer(r'data-sitekey=["\']([^"\']+)["\']', html, re.I):
        k = m.group(1).strip()
        if _valid_turnstile_key(k):
            return k
    return None


def get_all_data_sitekeys_for_debug(html: str) -> list[str]:
    keys: list[str] = []
    for m in re.finditer(r'data-sitekey=["\']([^"\']+)["\']', html, re.I):
        k = m.group(1).strip()
        if k and k not in keys:
            keys.append(k)
    return keys


def solve_recaptcha(
    page,
    sitekey: str,
    page_url: str,
    config: MoexNewsConfig,
    version: str = "v2",
) -> bool:

    api_key = config.captcha_api_key
    if not api_key:
        logger.warning("2captcha: API ключ не задан (CAPTCHA_API_KEY или TWO_CAPTCHA_API_KEY).")
        return False

    try:
        from twocaptcha import TwoCaptcha
    except ImportError:
        logger.warning("2captcha: установите pip install 2captcha-python")
        return False

    solver = TwoCaptcha(api_key)
    try:
        if version == "v3":
            result = solver.recaptcha(
                sitekey=sitekey,
                url=page_url,
                version="v3",
                action="verify",
                score=0.7,
            )
        else:
            result = solver.recaptcha(sitekey=sitekey, url=page_url)
        token = result.get("code")
        if not token:
            return False
        _inject_token(page, token)
        logger.info("2captcha: капча решена (%s).", version)
        return True
    except Exception as e:
        msg = str(e).upper()
        if "WRONG_GOOGLEKEY" in msg:
            logger.warning("2captcha: неверный sitekey (ключ не для reCAPTCHA этого сайта).")
        else:
            logger.warning("2captcha: %s", e)
        return False


def solve_turnstile(
    page,
    sitekey: str,
    page_url: str,
    config: MoexNewsConfig,
) -> bool:
    api_key = config.captcha_api_key
    if not api_key:
        logger.warning("2captcha: API ключ не задан.")
        return False
    try:
        from twocaptcha import TwoCaptcha
    except ImportError:
        logger.warning("2captcha: установите pip install 2captcha-python")
        return False
    solver = TwoCaptcha(api_key)
    try:
        result = solver.turnstile(sitekey=sitekey, url=page_url)
        token = result.get("code")
        if not token:
            return False
        _inject_turnstile_token(page, token)
        logger.info("2captcha: Turnstile решён.")
        return True
    except Exception as e:
        logger.warning("2captcha Turnstile: %s", e)
        return False


def _inject_token(page, token: str) -> None:

    page.evaluate(
        """(token) => {
            const el = document.getElementById('g-recaptcha-response');
            if (el) { el.innerHTML = token; el.value = token; }
            document.querySelectorAll('textarea[name="g-recaptcha-response"]').forEach(t => { t.innerHTML = token; t.value = token; });
            if (typeof ___grecaptcha_cfg !== 'undefined' && ___grecaptcha_cfg.count !== undefined) {
                const cl = ___grecaptcha_cfg.clients[___grecaptcha_cfg.count - 1];
                if (cl && cl.callback) cl.callback(token);
            }
        }""",
        token,
    )


def _inject_turnstile_token(page, token: str) -> None:
    page.evaluate(
        """(token) => {
            document.querySelectorAll('input[name="cf-turnstile-response"]').forEach(el => { el.value = token; });
            document.querySelectorAll('textarea[name="g-recaptcha-response"]').forEach(el => { el.value = token; });
            const el = document.getElementById('g-recaptcha-response');
            if (el) { el.value = token; el.innerHTML = token; }
        }""",
        token,
    )
