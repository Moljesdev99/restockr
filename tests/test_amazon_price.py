"""Amazon US price-drop watch. No paid API. Parse misses are not $0 and do not alert."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import restockr_amazon as amazon
import restockr_core as core

ASIN = "B0DCBB2YTR"
URL = "https://www.amazon.com/dp/B0DCBB2YTR"
DESCRIPTION = (
    "25,000mAh / 90Wh portable charger with 165W total output, "
    "up to 100W single USB-C, retractable + built-in USB-C cables, "
    "and 100W fast recharge."
)

PRODUCT_HTML = """
<html><head><title>Amazon.com: Anker Laptop Power Bank</title></head><body>
<div id="corePriceDisplay_desktop_feature_div">
<span class="a-price apex-pricetopay-value" data-a-size="xl">
  <span class="a-offscreen"> </span>
  <span class="a-price-whole">104<span class="a-price-decimal">.</span></span>
  <span class="a-price-fraction">99</span>
</span>
<span class="apex-basisprice-offscreen-label">List Price: $134.99</span>
</div>
<div class="twister-plus-buying-options-price-data">{"desktop_buybox_group_1":[
  {"displayPrice":"$104.99","priceAmount":104.99,"buyingOptionType":"NEW","aapiBuyingOptionIndex":0},
  {"displayPrice":"$95.99","priceAmount":95.99,"buyingOptionType":"USED","aapiBuyingOptionIndex":1}
]}</div>
<span class="primary-availability-message"> In Stock </span>
data-csa-c-asin="B0DCBB2YTR"
"hiRes":"https://m.media-amazon.com/images/I/61CF1s8tz1L._AC_SL1500_.jpg"
</body></html>
"""

APEX_ONLY_HTML = """
<html><head><title>Amazon.com: Anker Laptop Power Bank</title></head><body>
B0DCBB2YTR
<span class="a-price apex-pricetopay-value" data-a-size="xl">
  <span class="a-offscreen"> </span>
  <span class="a-price-whole">94<span class="a-price-decimal">.</span></span>
  <span class="a-price-fraction">99</span>
</span>
<span>List Price: $134.99</span>
</body></html>
"""

USED_ONLY_HTML = """
<html><head><title>Amazon.com: Anker Laptop Power Bank</title></head><body>
B0DCBB2YTR
<div>{"desktop_buybox_group_1":[
  {"displayPrice":"$95.99","priceAmount":95.99,"buyingOptionType":"USED"}
]}</div>
</body></html>
"""

ZERO_PRICE_HTML = """
<html><head><title>Amazon.com: Anker Laptop Power Bank</title></head><body>
B0DCBB2YTR
<div>{"desktop_buybox_group_1":[
  {"displayPrice":"$0.00","priceAmount":0,"buyingOptionType":"NEW"}
]}</div>
</body></html>
"""

DISAGREE_HTML = """
<html><head><title>Amazon.com: Anker Laptop Power Bank</title></head><body>
B0DCBB2YTR
<span class="apex-pricetopay-value">
  <span class="a-price-whole">99</span><span class="a-price-fraction">99</span>
</span>
<div>{"desktop_buybox_group_1":[
  {"displayPrice":"$104.99","priceAmount":104.99,"buyingOptionType":"NEW"}
]}</div>
</body></html>
"""

TWO_APEX_HTML = """
<html><head><title>Amazon.com: Anker</title></head><body>
B0DCBB2YTR
<span class="apex-pricetopay-value"><span class="a-price-whole">104</span><span class="a-price-fraction">99</span></span>
<span class="apex-pricetopay-value"><span class="a-price-whole">95</span><span class="a-price-fraction">99</span></span>
</body></html>
"""

BLOCK_HTML = """
<html><head><title>Robot Check</title></head>
<body><form action="/errors/validateCaptcha">Enter the characters you see below</form></body></html>
"""

OFFERS_HTML = """
<html><head><title>Amazon</title></head><body>
B0DCBB2YTR
<div id="aod-offer-heading"><span> New </span></div>
<span class="aok-offscreen"> $104.99 with 22 percent savings </span>
List Price: $134.99
<input aria-label="Add to Cart from seller AnkerDirect and price $104.99 "/>
<div id="aod-offer-heading"><span> New </span></div>
<span> $90.00 with 10 percent savings </span>
<input aria-label="Add to Cart from seller Someone and price $90.00 "/>
<div id="aod-offer-heading"><span> Used </span></div>
<span> $87.99 with 30 percent savings </span>
</body></html>
"""

CCC_HTML = """
<html><head><title>Anker price tracker B0DCBB2YTR</title></head>
<table>
<tr><td>Amazon</td><td><span class="green">$104.99</span></td></tr>
<tr><td>3rd Party New</td><td>$99.00</td></tr>
<tr><td>Used</td><td>$87.99</td></tr>
</table>
</html>
"""

PRODUCT_NAME = "Anker Laptop Power Bank — 25,000mAh · 165W · Dual USB-C Cables"
IMAGE_URL = "https://m.media-amazon.com/images/I/61CF1s8tz1L._AC_SL1500_.jpg"
CAPTION_94_99 = """\
🔋 <b>Anker Laptop Power Bank — 25,000mAh · 165W · Dual USB-C Cables</b>
25,000mAh / 90Wh portable charger with 165W total output, up to 100W single USB-C, retractable + built-in USB-C cables, and 100W fast recharge.

<b>Status:</b> 🟢 Price drop!
<b>Price:</b> US$94.99 — $10 below target · ATL $87.99

🔗 https://www.amazon.com/dp/B0DCBB2YTR"""


def anker(**overrides) -> dict:
    product = {
        "id": "anker-laptop-power-bank",
        "name": PRODUCT_NAME,
        "short_name": "Anker Laptop Power Bank",
        "url": URL,
        "emoji": "🔋",
        "type": "amazon_price",
        "description": DESCRIPTION,
        "button_text": "🛒 View product",
        "asin": ASIN,
        "threshold": 104.99,
        "list_price": 134.99,
        "all_time_low": 87.99,
        "check_interval": 600,
        "currency": "USD",
    }
    product.update(overrides)
    return product


def found(amount, **extra) -> dict:
    data = {
        "amount": amount,
        "list_price": 134.99,
        "availability": "In stock",
        "image_url": None,
        "source": "Amazon US",
        "ambiguous": False,
    }
    data.update(extra)
    return data


@pytest.fixture
def tmp_state(tmp_path, monkeypatch):
    path = tmp_path / "state.json"
    monkeypatch.setattr(core, "STATE_PATH", path)
    monkeypatch.setattr(core, "TEST_MODE", False)
    return path


@pytest.fixture
def cfg():
    return {"topic": "restockr-no-topic", "_ntfy_enabled": False}


def _silence_delivery(monkeypatch):
    sent = []

    def card(info=None, state=None, product=None, event_line=None, reply_markup=None, **_kw):
        sent.append({
            "kind": "card",
            "caption": core.build_caption(
                info, state, product=product, event_line=event_line
            ),
            "markup": reply_markup,
            "info": info,
        })
        return True

    def text(body, reply_markup=None):
        sent.append({"kind": "text", "text": body, "markup": reply_markup})
        return True

    monkeypatch.setattr(core, "tg_send_card", card)
    monkeypatch.setattr(core, "tg_send", text)
    monkeypatch.setattr(core, "ntfy_card", lambda *a, **k: (True, 200))
    monkeypatch.setattr(core, "ntfy", lambda *a, **k: (True, 200))
    return sent


def _state_for(product):
    state = core.default_state()
    core._migrate_state(state, [product])
    return state


def _handle(cfg, state, product, amount, **extra):
    info = core.evaluate_amazon_price(product, found(amount, **extra))
    core.handle_amazon_price(cfg, state, product, info)
    return info


class TestMoneyAndParsing:
    def test_missing_and_zero_are_not_prices(self):
        for raw in (None, False, True, 0, 0.0, -1, "", "0", "0.00", "$0", "free"):
            assert amazon.money_cents(raw) is None
        assert amazon.money_cents(104.99) == 10499
        assert amazon.money_cents("US$94.99") == 9499
        assert amazon.money_cents("$95.99") == 9599

    def test_new_buy_box_ignores_used_price(self):
        parsed = amazon.parse_product_html(PRODUCT_HTML, ASIN)
        assert parsed["amount"] == 104.99
        assert parsed["amount"] != 95.99
        assert parsed["list_price"] == 134.99
        assert parsed["availability"] == "In stock"
        assert parsed["image_url"].startswith("https://m.media-amazon.com/")

    def test_blank_offscreen_is_not_zero(self):
        parsed = amazon.parse_product_html(APEX_ONLY_HTML, ASIN)
        assert parsed["amount"] == 94.99
        assert parsed["amount"] > 0

    def test_used_only_page_is_a_miss(self):
        with pytest.raises(amazon.PriceUnavailable) as caught:
            amazon.parse_product_html(USED_ONLY_HTML, ASIN)
        assert "95.99" not in str(caught.value)
        assert "0.00" not in str(caught.value)

    def test_zero_new_price_is_a_miss(self):
        with pytest.raises(amazon.PriceUnavailable) as caught:
            amazon.parse_product_html(ZERO_PRICE_HTML, ASIN)
        assert "0.00" not in str(caught.value)

    def test_disagreement_does_not_pick_a_price(self):
        with pytest.raises(amazon.PriceUnavailable):
            amazon.parse_product_html(DISAGREE_HTML, ASIN)

    def test_two_visible_prices_without_new_buy_box_do_not_alert_as_the_lower_one(self):
        with pytest.raises(amazon.PriceUnavailable) as caught:
            amazon.parse_product_html(TWO_APEX_HTML, ASIN)
        assert "95.99" not in str(caught.value)

    def test_block_page_is_a_miss(self):
        assert amazon.looks_like_amazon_block("Robot Check", BLOCK_HTML, 200)
        with pytest.raises(amazon.PriceUnavailable):
            amazon.parse_product_html(BLOCK_HTML, ASIN)

    def test_offers_parser_keeps_the_pinned_new_price(self):
        parsed = amazon.parse_offers_html(OFFERS_HTML, ASIN)
        assert parsed["amount"] == 104.99
        assert parsed["amount"] != 90.00
        assert parsed["amount"] != 87.99
        assert parsed["list_price"] == 134.99

    def test_camel_parser_keeps_the_amazon_row(self):
        parsed = amazon.parse_camel_html(CCC_HTML, ASIN)
        assert parsed["amount"] == 104.99
        with pytest.raises(amazon.PriceUnavailable):
            amazon.parse_camel_html(
                "<html><table><tr><td>Used</td><td>$87.99</td></tr></table>B0DCBB2YTR</html>",
                ASIN,
            )

    def test_fallback_when_product_page_is_blocked(self):
        calls = []

        def get(url, timeout=30):
            calls.append(url)
            if "/dp/" in url:
                return 200, url, BLOCK_HTML
            if "aodAjaxMain" in url:
                return 200, url, OFFERS_HTML
            raise AssertionError(url)

        parsed = amazon.fetch_amazon_us_price(get, ASIN)
        assert parsed["amount"] == 104.99
        assert parsed["source"] == "Amazon US offers"
        assert parsed["amount"] > 0
        assert not any("camelcamelcamel" in url for url in calls)

    def test_camel_is_only_the_last_resort(self):
        def get(url, timeout=30):
            if "camelcamelcamel" in url:
                return 200, url, CCC_HTML
            return 503, url, BLOCK_HTML

        parsed = amazon.fetch_amazon_us_price(get, ASIN)
        assert parsed["source"] == "CamelCamelCamel"
        assert parsed["amount"] == 104.99

    def test_every_source_missing_raises_and_is_not_zero(self):
        def get(url, timeout=30):
            return 200, url, BLOCK_HTML

        with pytest.raises(amazon.PriceUnavailable) as caught:
            amazon.fetch_amazon_us_price(get, ASIN)
        text = str(caught.value)
        assert "0.00" not in text
        assert "$0" not in text


class TestThreshold:
    def test_strictly_below_104_99(self):
        under = core.evaluate_amazon_price(anker(), found(104.98))
        exact = core.evaluate_amazon_price(anker(), found(104.99))
        over = core.evaluate_amazon_price(anker(), found(105.00))
        assert under["triggered"] is True
        assert under["status"] == "below_target"
        assert under["price"] == "US$104.98"
        assert exact["triggered"] is False
        assert exact["status"] == "above_target"
        assert exact["price_value"] == 104.99
        assert over["triggered"] is False
        assert over["target_gap"] is None

    def test_missing_amount_raises_instead_of_zero(self):
        with pytest.raises(RuntimeError) as caught:
            core.evaluate_amazon_price(anker(), {"amount": None, "source": "Amazon US"})
        assert "0" not in str(caught.value)
        with pytest.raises(RuntimeError):
            core.evaluate_amazon_price(anker(), {"amount": 0, "source": "Amazon US"})

    def test_ambiguous_result_does_not_trigger(self):
        info = core.evaluate_amazon_price(
            anker(),
            {"ambiguous": True, "reason": "two New prices", "amount": None},
        )
        assert info["triggered"] is False
        assert info["price_value"] is None
        assert info["price"] is None
        assert info["status"] == "ambiguous"

    def test_sample_card_for_94_99(self):
        product = anker()
        info = core.evaluate_amazon_price(product, found(94.99, image_url=IMAGE_URL))
        headline = "🟢 <b>Price dropped to US$94.99</b>"
        caption = core.build_caption(info, {}, product=product, event_line=headline)
        assert caption == CAPTION_94_99
        assert not caption.startswith("🟢")
        assert "Price dropped" not in caption
        assert len(caption) <= 1024
        assert "US$0.00" not in caption
        assert info["image_url"] == IMAGE_URL
        assert core.entry_image(product, info) == IMAGE_URL
        labels = [
            button["text"]
            for row in core.build_alert_keyboard(product)["inline_keyboard"]
            for button in row
        ]
        assert labels == [
            "🛒 View product",
            "✅ Bought it",
            "🚫 Not buying",
            "🔔 Keep alerting",
        ]

    def test_all_time_low_is_called_out(self):
        product = anker()
        match = core.evaluate_amazon_price(product, found(87.99))
        beat = core.evaluate_amazon_price(product, found(80.00))
        assert match["atl_relation"] == "matches"
        assert match["status_text"] == "🟢 All-time low!"
        match_caption = core.build_caption(match, {}, product=product)
        assert "🟢 All-time low!" in match_caption
        assert "Price dropped" not in match_caption
        assert "US$87.99 — $17 below target · ATL $87.99" in match_caption
        beat_caption = core.build_caption(beat, {}, product=product)
        assert beat["atl_relation"] == "beats"
        assert "🟢 All-time low!" in beat_caption
        assert "US$80.00 — $24.99 below target · ATL $87.99" in beat_caption


class TestAlertState:
    def test_threshold_and_further_drops_and_parse_miss(self, tmp_state, cfg, monkeypatch):
        sent = _silence_delivery(monkeypatch)
        product = anker()
        state = _state_for(product)

        _handle(cfg, state, product, 104.99)
        _handle(cfg, state, product, 104.99)
        assert sent == []
        assert state["products"][product["id"]]["product_price"] == "US$104.99"
        assert state["products"][product["id"]]["last_watch_triggered"] is False

        _handle(cfg, state, product, 99.00)
        assert len(sent) == 1
        assert "US$99.00" in sent[0]["caption"]
        assert "🟢 Price drop!" in sent[0]["caption"]
        assert "Price dropped" not in sent[0]["caption"]
        buttons = json.dumps(sent[0]["markup"])
        assert "Bought it" in buttons and "Not buying" in buttons and "Keep alerting" in buttons

        _handle(cfg, state, product, 99.00)
        assert len(sent) == 1

        _handle(cfg, state, product, 94.99)
        assert len(sent) == 2
        assert sent[1]["caption"] == CAPTION_94_99

        _handle(cfg, state, product, 96.00)
        assert len(sent) == 2

        _handle(cfg, state, product, 110.00)
        assert len(sent) == 2
        _handle(cfg, state, product, 100.00)
        assert len(sent) == 3
        assert "US$100.00" in sent[2]["caption"]

    def test_first_read_already_below_does_not_alert_until_it_drops_again(
        self, tmp_state, cfg, monkeypatch
    ):
        sent = _silence_delivery(monkeypatch)
        product = anker()
        state = _state_for(product)
        _handle(cfg, state, product, 94.99)
        _handle(cfg, state, product, 94.99)
        assert sent == []
        _handle(cfg, state, product, 90.00)
        assert len(sent) == 1
        assert "US$90.00" in sent[0]["caption"]

    def test_ambiguous_and_failure_do_not_alert_or_zero_the_price(
        self, tmp_state, cfg, monkeypatch
    ):
        sent = _silence_delivery(monkeypatch)
        product = anker()
        state = _state_for(product)
        _handle(cfg, state, product, 104.99)
        info = core.evaluate_amazon_price(
            product, {"ambiguous": True, "reason": "disagree", "amount": 0}
        )
        core.handle_amazon_price(cfg, state, product, info)
        assert sent == []
        assert state["products"][product["id"]]["product_price"] == "US$104.99"
        for _ in range(5):
            extra = core.handle_failure(
                cfg, state, product, "Amazon price unavailable: blocked"
            )
        assert extra == 0.0
        assert state["products"][product["id"]]["product_price"] == "US$104.99"
        blob = json.dumps(sent)
        assert "Price drop!" not in blob
        assert "Price dropped" not in blob
        assert "US$0.00" not in blob
        assert any("could not read" in item.get("text", "") for item in sent)

    def test_restock_failure_still_backs_off(self, tmp_state, cfg, monkeypatch):
        _silence_delivery(monkeypatch)
        product = {
            "id": "disney-ezra",
            "name": "Ezra",
            "url": "https://www.disneystore.com/example",
            "type": "restock",
        }
        state = _state_for(product)
        extra = 0.0
        for _ in range(5):
            extra = core.handle_failure(cfg, state, product, "nope")
        assert extra > 0

    def test_muted_and_resume(self, tmp_state, cfg, monkeypatch):
        sent = _silence_delivery(monkeypatch)
        product = anker()
        state = _state_for(product)
        _handle(cfg, state, product, 104.99)
        core.set_alert_mode(state, product, core.ALERT_MODE_BOUGHT)
        _handle(cfg, state, product, 90.00)
        assert sent == []
        core.set_alert_mode(state, product, None)
        _handle(cfg, state, product, 90.00)
        assert len(sent) == 1
        assert "US$90.00" in sent[0]["caption"]

    def test_keep_alerting_does_not_repeat_the_same_price(self, tmp_state, cfg, monkeypatch):
        sent = _silence_delivery(monkeypatch)
        product = anker()
        state = _state_for(product)
        _handle(cfg, state, product, 104.99)
        core.set_alert_mode(state, product, core.ALERT_MODE_KEEP)
        _handle(cfg, state, product, 94.99)
        _handle(cfg, state, product, 94.99)
        assert len(sent) == 1
        labels = [
            button["text"]
            for row in sent[0]["markup"]["inline_keyboard"]
            for button in row
        ]
        assert "🔔 Keep alerting ✓" in labels

    def test_check_interval_and_mute_spacing(self):
        product = anker()
        state = _state_for(product)
        assert core.should_check(state, product, now=1_000_000) is True
        state["products"][product["id"]]["last_amazon_check"] = 1_000_000
        assert core.should_check(state, product, now=1_000_100) is False
        assert core.should_check(state, product, now=1_000_600) is True
        state["products"][product["id"]]["alert_mode"] = core.ALERT_MODE_SKIP
        state["products"][product["id"]]["last_amazon_check"] = 1_000_000
        assert core.should_check(state, product, now=1_000_600) is False
        assert core.should_check(state, product, now=1_001_800) is True


class TestConfig:
    def test_live_config_has_the_anker_watch(self):
        raw = json.loads((ROOT / "config.json").read_text())
        assert [item["id"] for item in raw["products"]] == ["disney-ezra"]
        cfg = core.parse_config(raw, require_topic=False)
        by_id = {item["id"]: item for item in cfg["products"]}
        watch = by_id["anker-laptop-power-bank"]
        assert watch["type"] == "amazon_price"
        assert watch["asin"] == ASIN
        assert watch["url"] == URL
        assert amazon.money_cents(watch["threshold"]) == 10499
        assert amazon.money_cents(watch["list_price"]) == 13499
        assert amazon.money_cents(watch["all_time_low"]) == 8799
        assert watch["check_interval"] == 600
        assert watch["primary"] is False
        assert watch["description"] == DESCRIPTION
        assert "Dual USB-C Cables" in watch["name"]
        assert watch.get("image_url", "").startswith("https://m.media-amazon.com/")
        assert by_id["disney-ezra"]["type"] == "restock"
        assert by_id["disney-ezra"]["primary"] is True

    def test_bad_amazon_config_is_rejected(self):
        base = {
            "id": "anker",
            "name": "Anker",
            "url": URL,
            "type": "amazon_price",
            "asin": ASIN,
            "threshold": 104.99,
        }
        core.parse_config({"products": [base]})
        with pytest.raises(ValueError):
            core.parse_config({"products": [{**base, "threshold": 0}]})
        with pytest.raises(ValueError):
            core.parse_config({"products": [{k: v for k, v in base.items() if k != "threshold"}]})
        with pytest.raises(ValueError):
            core.parse_config({"products": [{**base, "url": "https://www.amazon.co.uk/dp/B0DCBB2YTR"}]})
        with pytest.raises(ValueError):
            core.parse_config({"products": [{**base, "asin": "B0AAAAAAAA"}]})
        with pytest.raises(ValueError):
            core.parse_config({"products": [{**base, "check_interval": 30}]})

    def test_example_config_parses(self):
        raw = json.loads((ROOT / "config.example.json").read_text())
        cfg = core.parse_config(raw, require_topic=False)
        ids = [item["id"] for item in cfg["products"]]
        assert "anker-laptop-power-bank" in ids


def test_sample_mode_sends_one_card_without_touching_state(tmp_path, monkeypatch):
    import restockr

    previous_creds = core._tg_creds
    sentinel = tmp_path / "state.json"
    sentinel.write_text('{"sentinel": true}\n')
    monkeypatch.setattr(core, "STATE_PATH", sentinel)
    monkeypatch.setenv("WATCH_ID", "anker-laptop-power-bank")
    monkeypatch.setenv("SAMPLE_PRICE", "94.99")
    sent = []

    def card(info=None, state=None, product=None, event_line=None, reply_markup=None, **_kw):
        sent.append({
            "caption": core.build_caption(info, state, product=product, event_line=event_line),
            "markup": reply_markup,
            "image": core.entry_image(product, info, state),
            "event_line": event_line,
        })
        return True

    monkeypatch.setattr(core, "tg_send_card", card)
    try:
        code = restockr.run_sample_alert(restockr.load_config())
        assert code == 0
        assert len(sent) == 1
        assert sent[0]["event_line"] is None
        assert sent[0]["caption"] == CAPTION_94_99
        assert sent[0]["image"] == IMAGE_URL
        labels = [b["text"] for row in sent[0]["markup"]["inline_keyboard"] for b in row]
        assert labels[0] == "🛒 View product"
        assert "✅ Bought it" in labels
        assert sentinel.read_text() == '{"sentinel": true}\n'
    finally:
        core._tg_creds = previous_creds


def test_sendphoto_falls_back_to_text(monkeypatch):
    calls = []

    def post(method, fields, file_field=None, **_kw):
        calls.append(method)
        if method == "sendPhoto":
            return {"ok": False, "description": "failed"}
        return {"ok": True}

    monkeypatch.setattr(core, "_tg_post", post)
    monkeypatch.setattr(core, "_download_image", lambda _url: None)
    monkeypatch.setattr(core, "_tg_creds", lambda: ("token", "chat"))
    product = anker(image=IMAGE_URL)
    info = core.evaluate_amazon_price(product, found(94.99, image_url=IMAGE_URL))
    ok = core.tg_send_card(
        info, {}, product=product, reply_markup=core.build_alert_keyboard(product)
    )
    assert ok is True
    assert calls[0] == "sendPhoto"
    assert "sendMessage" in calls


def test_sample_price_at_threshold_is_not_sent(monkeypatch):
    import restockr

    previous_creds = core._tg_creds
    monkeypatch.setenv("WATCH_ID", "anker-laptop-power-bank")
    monkeypatch.setenv("SAMPLE_PRICE", "104.99")
    monkeypatch.setattr(core, "tg_send_card", lambda *a, **k: True)
    try:
        assert restockr.run_sample_alert(restockr.load_config()) == 2
    finally:
        core._tg_creds = previous_creds


@pytest.mark.network
def test_live_anker_price_parses_without_a_false_alert(tmp_path, monkeypatch):
    """Dry run against the live product. Does not send Telegram."""
    from curl_cffi import requests as cr

    def get(url, timeout=30):
        response = cr.get(
            url,
            timeout=timeout,
            impersonate="chrome",
            allow_redirects=True,
            headers={"Accept-Language": "en-US,en;q=0.9"},
        )
        return response.status_code, str(response.url), response.text or ""

    parsed = amazon.fetch_amazon_us_price(get, ASIN)
    amount = parsed["amount"]
    print(
        f"LIVE amount={amount} source={parsed.get('source')} "
        f"list={parsed.get('list_price')} availability={parsed.get('availability')}"
    )
    assert amazon.money_cents(amount) is not None
    assert amount > 1
    assert parsed["source"] in {"Amazon US", "Amazon US offers", "CamelCamelCamel"}
    assert amount != 0
    image = parsed.get("image_url") or IMAGE_URL
    photo = cr.get(image, timeout=30, impersonate="chrome", headers={"Accept": "image/*,*/*"})
    body = photo.content or b""
    assert photo.status_code == 200
    assert "image" in (photo.headers.get("content-type") or "")
    assert len(body) > 500
    assert body[:3] == b"\xff\xd8\xff"

    product = anker()
    info = core.evaluate_amazon_price(product, parsed)
    cents = amazon.money_cents(amount)
    if cents >= 10499:
        assert info["triggered"] is False
    else:
        assert info["triggered"] is True
    assert info.get("price") != "US$0.00"
    assert amazon.money_cents(info.get("price_value")) == cents

    monkeypatch.setattr(core, "STATE_PATH", tmp_path / "state.json")
    monkeypatch.setattr(core, "TEST_MODE", False)
    sent = []
    monkeypatch.setattr(core, "tg_send_card", lambda *a, **k: sent.append("card") or True)
    monkeypatch.setattr(core, "tg_send", lambda *a, **k: sent.append("text") or True)
    monkeypatch.setattr(core, "ntfy_card", lambda *a, **k: (True, 200))
    monkeypatch.setattr(core, "ntfy", lambda *a, **k: (True, 200))
    state = _state_for(product)
    core.handle_amazon_price(
        {"topic": "restockr-no-topic", "_ntfy_enabled": False},
        state,
        product,
        info,
    )
    assert sent == []
    assert state["products"][product["id"]]["watch_baseline_set"] is True
    assert state["products"][product["id"]]["product_price"] != "US$0.00"
