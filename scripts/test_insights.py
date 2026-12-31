"""Optional browser checks. Requires Playwright, Chromium and WebKit."""
from pathlib import Path
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
with sync_playwright() as p:
    for engine in (p.chromium, p.webkit):
        browser = engine.launch()
        tab = browser.new_page(viewport={"width": 390, "height": 844})
        tab.set_default_timeout(3500)
        errors = []
        tab.on("pageerror", lambda e: errors.append(str(e)))
        tab.on("request", lambda r: errors.append("Unexpected network request") if not r.url.startswith("file:") else None)
        tab.goto((root / "docs/index.html").as_uri())
        ev, click = tab.evaluate, tab.click
        for w in [320, 390, 768, 1280]:
            tab.set_viewport_size({"width": w, "height": 850})
            for key in ["guide", "rank", "compare", "lab"]:
                click("#" + key)
                assert ev("innerWidth >= document.documentElement.scrollWidth"), (w, key)
        tab.set_viewport_size({"width": 390, "height": 850})
        click("#compare")
        assert tab.locator(".copy").count() == 3
        assert "5 / 32" in tab.inner_text("#workspace")
        assert "0.72" in tab.inner_text("#workspace")
        click("[data-do=scrollBlind]")
        click("[data-do=sample]")
        click("#answers button")
        assert tab.locator(".pick").count() == 2
        assert "Meeting notes" not in tab.inner_text("#arena")
        click("[data-do=reveal]")
        assert "Meeting notes" in tab.inner_text("#arena")
        click("[data-do=reveal]")
        tab.locator(".pick").first.click()
        assert "You chose" in tab.inner_text("#arena")
        click("[data-do=edit]")
        text = "<b>sample & text</b>"
        tab.fill("[data-field='1']", text)
        click("#lab")
        click("#compare")
        assert tab.input_value("[data-field='1']") == text
        click("#answers button")
        assert text in tab.inner_text("#arena")
        for i in range(9):
            tab.select_option("#scope", str(i))
            assert tab.locator("#target").count()
        tab.select_option("#scope", "4")
        click("#lab")
        assert "Not listed" in tab.inner_text("#workspace")
        click("[data-do=symptom][data-i='1']")
        tab.locator("#workspace summary").first.click()
        tab.check("[data-evidence='5']")
        assert "High" in tab.inner_text("#workspace")
        assert tab.locator("#reason option").count() == 11
        for i in range(11):
            tab.select_option("#reason", str(i))
            assert tab.is_disabled("#prepare")
            assert "undefined" not in tab.inner_text("#workspace")
            assert "Prompt" in tab.inner_text("#actions")
            tab.check("#confirm")
            click("#prepare")
            assert tab.is_visible("#resultA")
        tab.fill("#resultA", text)
        tab.fill("#resultB", "B")
        click("#record button")
        assert text in tab.inner_text("#outcome")
        tab.uncheck("#confirm")
        assert tab.locator("#resultA").count() == 0
        click("#guide")
        tab.fill("#q", "Chart")
        tab.locator(".card").first.click()
        tab.locator("article [data-do=lab]").first.click()
        click("[data-do=symptom][data-i='3']")
        click("[data-do=back]")
        assert tab.input_value("#q") == "Chart"
        assert not errors, errors
        print("Insights passed", engine.name)
        browser.close()
