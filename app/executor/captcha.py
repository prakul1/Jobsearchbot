from playwright.sync_api import Page

from app.executor.dom_scan import Scope

_CAPTCHA_SELECTORS = [
    "iframe[src*='recaptcha']",
    "iframe[src*='hcaptcha']",
    "div.g-recaptcha",
    "div.h-captcha",
    "[data-sitekey]",
]

# Live-verified against a real Coinbase careers page: Cloudflare's bot-check
# interstitial ("Just a moment...") doesn't match any of the widget
# selectors above -- it's a full-page challenge, not an embedded captcha --
# but reliably sets a distinctive page title. Same treatment as a captcha:
# stop and route to manual application rather than trying to wait it out or
# defeat it.
_TITLE_CHALLENGE_PHRASES = [
    "just a moment",
    "verifying you are",
    "checking your browser",
    "security check",
    "attention required",
]


def page_has_captcha(scope: Scope) -> bool:
    return any(scope.locator(selector).count() > 0 for selector in _CAPTCHA_SELECTORS)


def page_blocked_by_challenge(page: Page) -> bool:
    try:
        title = (page.title() or "").lower()
    except Exception:
        return False
    return any(phrase in title for phrase in _TITLE_CHALLENGE_PHRASES)
