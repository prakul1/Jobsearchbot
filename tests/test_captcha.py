from app.executor.captcha import page_blocked_by_challenge, page_has_captcha


def test_page_has_captcha_detects_recaptcha_iframe(page):
    page.set_content('<iframe src="https://www.google.com/recaptcha/api2/anchor"></iframe>')
    assert page_has_captcha(page)


def test_page_has_captcha_false_on_clean_page(page):
    page.set_content("<form><input id='x'></form>")
    assert not page_has_captcha(page)


def test_page_blocked_by_challenge_detects_cloudflare_style_title(page):
    page.set_content("<html><head><title>Just a moment...</title></head><body></body></html>")
    assert page_blocked_by_challenge(page)


def test_page_blocked_by_challenge_false_on_normal_title(page):
    page.set_content("<html><head><title>AI Engineer at Acme</title></head><body></body></html>")
    assert not page_blocked_by_challenge(page)
