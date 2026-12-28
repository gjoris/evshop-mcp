import asyncio
import json
import logging

import pytest

from evshop_mcp import parse, server
from evshop_mcp.fetch import FetchError
from tests.fakesite import FakeSite


@pytest.fixture
def site(monkeypatch):
    s = FakeSite()
    monkeypatch.setattr(server, "fetcher", s)
    return s


def run(coro):
    return asyncio.run(coro)


def test_main_runs_stdio_server_and_quiets_httpx(monkeypatch):
    ran = []
    monkeypatch.setattr(server.server, "run", lambda: ran.append(True))
    server.main()
    assert ran == [True]
    assert logging.getLogger("httpx").level == logging.WARNING


def test_tools_are_read_only():
    tools = {t.name: t for t in run(server.server.list_tools())}
    assert set(tools) == {"search_cars", "get_car"}
    assert all(t.annotations.read_only_hint for t in tools.values())


def test_argument_errors(site):
    with pytest.raises(ValueError, match="requires postcode"):
        run(server.search_cars(radius_km=10))
    with pytest.raises(ValueError, match="unknown Belgian postcode"):
        run(server.search_cars(postcode="0000"))


def test_price_min_is_sent_and_rechecked(site):
    r = run(server.search_cars(price_min=30000, price_max=35000))
    assert ("/elektrische-wagen-kopen/", {"min_price_incl": "30000", "max_price_incl": "35000"}) in site.requests
    assert r["cars"] and all(30000 <= c["price_eur"] <= 35000 for c in r["cars"])


def test_km_and_battery_max_filters(site):
    r = run(server.search_cars(km_max=50000, battery_kwh_max=80))
    assert r["cars"] and all(c["km"] <= 50000 and c["battery_kwh"] <= 80 for c in r["cars"])


def test_year_max_and_limit(site):
    r = run(server.search_cars(year_max=2022, limit=1))
    assert r["returned"] == 1 and len(r["cars"]) == 1 and r["count"] >= 1
    assert all(c["year"] <= 2022 for c in r["cars"])
    assert "status_note" in r


def test_cars_without_known_year_are_left_out_by_year_filters(site, monkeypatch):
    monkeypatch.setattr(server, "MAX_DETAILS", 0)
    r = run(server.search_cars(year_min=1990))
    assert all(c["first_registration"] for c in r["cars"])


def test_site_errors_become_value_errors(site):
    site.fail_with = "HTTP 500 for /x"
    with pytest.raises(ValueError, match="HTTP 500"):
        run(server.search_cars())


def test_car_page_errors_during_search(site):
    site.fail_with, site.fail_on = "HTTP 429 for /product/byd-han/", "/product/"
    with pytest.raises(ValueError, match="HTTP 429"):
        run(server.search_cars(brand="BYD", include_details=True))


def test_missing_car_page_during_search_marks_it_unavailable(site):
    site.fail_with, site.fail_on = "not found: /product/byd-han/", "/product/"
    r = run(server.search_cars(brand="BYD", include_details=True))
    assert r["cars"][0]["status"]["available"] is False


def test_details_keep_description_facts(site):
    r = run(server.search_cars(brand="BMW", model="i4 eDrive40", include_details=True))
    c = r["cars"][0]
    assert c["year_source"] == "first registration in the description" and c["battery_soh_pct"] == 96.4


def test_details_fill_missing_soh_and_keep_unknown_year(monkeypatch):
    c = {"year": None, "year_source": None, "battery_kwh": 93, "battery_soh_pct": None, "battery_soh_text": None}
    server._add_detail(c, {"status_labels": [], "specs": {"Bouwjaar": "onbekend"}, "description": ["93% SoH"]})
    assert c["year"] is None and c["battery_soh_pct"] == 93 and c["battery_kwh_note"]
    assert server._year_from({"specs": {"Bouwjaar": "1900"}}) is None


def test_pagination_stops_on_unexpected_next_links(site, monkeypatch):
    real = site.get_text

    async def odd_next(path, params=None, ttl=None):
        text = await real(path, params)
        return text.replace("/elektrische-wagen-kopen/page/2/", "https://evil.example/page/9/")

    monkeypatch.setattr(site, "get_text", odd_next)
    r = run(server.search_cars())
    assert r["list_pages_fetched"] == 1
    assert not any("evil" in p for p, _ in site.requests)


def test_pagination_is_capped(site, monkeypatch):
    monkeypatch.setattr(server, "MAX_LIST_PAGES", 1)
    r = run(server.search_cars())
    assert r["list_pages_fetched"] == 1 and "truncated" in r


def test_api_paging(site):
    products = site.products
    site.api_pages = [products + products[:29], products[29:30]]  # 100, then 1
    r = run(server.search_cars())
    assert any(p == parse.PRODUCTS_API and params.get("page") == "2" for p, params in site.requests)
    assert r["count"] == 23


def test_api_paging_stops_at_http_400(site):
    site.api_pages = [site.products + site.products[:29]]  # exactly 100, page 2 answers 400
    assert run(server.search_cars())["count"] == 23


def test_api_paging_is_capped(site, monkeypatch):
    monkeypatch.setattr(server, "MAX_API_PAGES", 1)
    site.api_pages = [site.products + site.products[:29]]
    assert run(server.search_cars())["count"] == 23


def test_api_errors_on_the_first_page_are_raised(site):
    site.fail_with, site.fail_on = "HTTP 400 for /wp-json", "/wp-json"
    with pytest.raises(ValueError, match="HTTP 400"):
        run(server.search_cars())


def test_cars_missing_from_the_api_still_appear(site):
    site.products = []
    r = run(server.search_cars())
    assert r["count"] == 23 and all(c["id"] is None for c in r["cars"])
    assert {c["brand"] for c in r["cars"]} >= {"Tesla"}


def test_duplicate_and_untitled_cards(site, monkeypatch):
    real = site.get_text

    async def twice(path, params=None, ttl=None):
        text = await real(path, params)
        if path == "/elektrische-wagen-kopen/page/2/":
            text += '<li class="product type-product"><a href="https://evshop.be/contact/">x</a></li>'
            text += '<li class="product type-product"><a href="https://evshop.be/product/new-car/">x</a></li>'
            return text + text.split("</ul>")[0]
        return text

    monkeypatch.setattr(site, "get_text", twice)
    r = run(server.search_cars())
    urls = [c["url"] for c in r["cars"]]
    assert len(urls) == len(set(urls))
    new = next(c for c in r["cars"] if c["url"].endswith("/new-car/"))
    assert new["title"] is None and new["brand"] is None


@pytest.mark.parametrize(
    "ref,path",
    [
        ("19324", "/?p=19324"),
        ("bmw-i4-edrive40", "/product/bmw-i4-edrive40/"),
        ("https://evshop.be/?p=5", "/?p=5"),
        ("www.evshop.be/product/a-b", "/product/a-b/"),
    ],
)
def test_resolve(ref, path):
    assert server._resolve(ref) == path


@pytest.mark.parametrize("ref", ["", "https://example.com/?p=5", "https://evshop.be/contact/", "drop table;", "AB"])
def test_resolve_rejects(ref):
    with pytest.raises(ValueError, match="EV Shop id"):
        server._resolve(ref)


def test_get_car_without_id_has_no_links(site, monkeypatch):
    real = site.get_text

    async def no_shortlink(path, params=None, ttl=None):
        return (await real(path, params)).replace("rel='shortlink'", "rel='x'")

    monkeypatch.setattr(site, "get_text", no_shortlink)
    car = run(server.get_car("19324"))
    assert car["id"] is None and car["contact"]["reserve_url"] is None and car["contact"]["test_drive_url"] is None


def test_get_car_result_is_json(site):
    car = run(server.get_car("19852"))
    json.dumps(car)
    assert car["interior"] and car["range_km"] and car["representative_listing"] is None


def test_get_car_interior_missing(site, monkeypatch):
    real = site.get_text

    async def strip(path, params=None, ttl=None):
        t = await real(path, params)
        return t.replace("<strong>Bekleding</strong>", "<strong>x1</strong>").replace("<strong>Interieurkleur</strong>", "<strong>x2</strong>")

    monkeypatch.setattr(site, "get_text", strip)
    assert run(server.get_car("19852"))["interior"] is None


def test_fetch_errors_other_than_not_found_propagate():
    class Boom:
        async def get_text(self, path, params=None, ttl=None):
            raise FetchError("HTTP 503 for x")

    server_fetcher = server.fetcher
    server.fetcher = Boom()
    try:
        with pytest.raises(FetchError):
            run(server._detail_page("/product/x/"))
    finally:
        server.fetcher = server_fetcher


def test_car_pages_use_the_car_page_ttl(monkeypatch):
    seen = []

    class Recorder:
        async def get_text(self, path, params=None, ttl=None):
            seen.append((path, ttl))
            return "<html></html>"

    monkeypatch.setattr(server, "fetcher", Recorder())
    run(server._detail_page("/product/x/"))
    assert seen == [("/product/x/", server.CAR_TTL_S)]


def test_brand_filter_ignores_accents(site):
    site.edits += [("Polestar 2 Standard Range", "Citroën ë-C4 Standard Range")]
    site.products = [dict(p, brand=[155]) if p["id"] == 20035 else p for p in site.products]  # 155 = Citroën
    for query in ("Citroen", "citroën", "CITROËN"):
        r = run(server.search_cars(brand=query))
        assert [c["id"] for c in r["cars"]] == [20035]
    assert run(server.search_cars(model="e-c4"))["count"] == 1
