"""Step definitions for the behaviour scenarios in tests/features."""

import asyncio

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from evshop_mcp import server
from tests.fakesite import FakeSite

scenarios("features")


@pytest.fixture
def ctx():
    return {}


@given("the EV Shop site with its saved pages", target_fixture="site")
def site(monkeypatch):
    s = FakeSite()
    monkeypatch.setattr(server, "fetcher", s)
    return s


@given(parsers.parse('the site answers "{error}"'))
def site_fails(site, error):
    site.fail_with = error


@given(parsers.parse("the car-page budget is {n:d}"))
def budget(monkeypatch, n):
    monkeypatch.setattr(server, "MAX_DETAILS", n)


def _search(ctx, **kw):
    ctx["result"] = asyncio.run(server.search_cars(**kw))


@when("I search with no filters")
def search_all(ctx):
    _search(ctx)


@when(parsers.parse("I search with price_max {n:d}"))
def search_price(ctx, n):
    _search(ctx, price_max=n)


@when(parsers.parse('I search with brand "{brand}" and model "{model}"'))
def search_brand_model(ctx, brand, model):
    _search(ctx, brand=brand, model=model)


@when(parsers.parse("I search with battery_kwh_min {n:d}"))
def search_kwh(ctx, n):
    _search(ctx, battery_kwh_min=n)


@when(parsers.parse('I search near postcode "{pc}" within {r:d} km'))
def search_near(ctx, pc, r):
    _search(ctx, postcode=pc, radius_km=r)


@when(parsers.parse('I search with brand "{brand}" and year_min {y:d}'))
def search_brand_year(ctx, brand, y):
    _search(ctx, brand=brand, year_min=y)


@when(parsers.parse('I search with brand "{brand}" and include_details'))
def search_details(ctx, brand):
    _search(ctx, brand=brand, include_details=True)


@when(parsers.parse("I search with year_min {y:d}"))
def search_year(ctx, y):
    _search(ctx, year_min=y)


def _car(ctx, cid):
    return next(c for c in ctx["result"]["cars"] if c["id"] == cid)


@then(parsers.parse("I get {n:d} cars"))
def count(ctx, n):
    assert ctx["result"]["count"] == n
    assert len(ctx["result"]["cars"]) == n


@then("the cars are sorted by price")
def sorted_by_price(ctx):
    prices = [c["price_eur"] for c in ctx["result"]["cars"] if c["price_eur"] is not None]
    assert prices == sorted(prices)
    tail = [c["price_eur"] for c in ctx["result"]["cars"]][len(prices):]
    assert all(p is None for p in tail)


@then(parsers.parse('the "{title}" service page is not a car'))
def not_a_car(ctx, title):
    assert all(c["title"] != title for c in ctx["result"]["cars"])


@then(parsers.parse("every car costs at most {n:d} euro"))
def max_price(ctx, n):
    assert ctx["result"]["cars"] and all(c["price_eur"] <= n for c in ctx["result"]["cars"])


@then(parsers.parse("the site was asked for max_price_incl {n:d}"))
def asked_price(site, n):
    assert ("/elektrische-wagen-kopen/", {"max_price_incl": str(n)}) in site.requests


@then(parsers.parse('every car title contains "{text}"'))
def titles(ctx, text):
    assert ctx["result"]["cars"] and all(text in c["title"] for c in ctx["result"]["cars"])


@then(parsers.parse('every car brand is "{brand}"'))
def brands(ctx, brand):
    assert all(c["brand"] == brand for c in ctx["result"]["cars"])


@then(parsers.parse("every car has a battery of at least {n:d} kWh"))
def min_kwh(ctx, n):
    assert ctx["result"]["cars"] and all(c["battery_kwh"] >= n for c in ctx["result"]["cars"])


@then(parsers.parse("car {cid:d} has a state of health of {pct:g} percent"))
def soh(ctx, cid, pct):
    assert _car(ctx, cid)["battery_soh_pct"] == pct


@then(parsers.parse('car {cid:d} was first registered in "{reg}"'))
def registered(ctx, cid, reg):
    c = _car(ctx, cid)
    assert c["first_registration"] == reg and c["year"] == int(reg[:4])


@then(parsers.parse("every car is {d:g} km away"))
def distance(ctx, d):
    assert ctx["result"]["cars"] and all(c["distance_km"] == d for c in ctx["result"]["cars"])


@then(parsers.parse('the result names the showroom in "{city}"'))
def showroom(ctx, city):
    assert ctx["result"]["dealer"]["city"] == city


@then(parsers.parse('the note says "{text}"'))
def note(ctx, text):
    assert text in ctx["result"]["note"]


@then(parsers.parse('car {cid:d} has year {y:d} from "{source}"'))
def year_from(ctx, cid, y, source):
    c = _car(ctx, cid)
    assert (c["year"], c["year_source"]) == (y, source)


@then(parsers.parse("car {cid:d} is reserved"))
def reserved(ctx, cid):
    assert _car(ctx, cid)["status"]["reserved"] is True


@then(parsers.parse("at most {n:d} car page was read"))
def pages_read(ctx, site, n):
    assert site.detail_requests() <= n and ctx["result"]["car_pages_fetched"] <= n


@then("the result lists cars that were not checked")
def not_checked(ctx):
    assert ctx["result"]["not_checked"]["urls"]


# ---------------------------------------------------------------- get_car


@when(parsers.parse('I ask for car "{ref}"'))
def ask(ctx, ref):
    ctx["car"] = asyncio.run(server.get_car(ref))


@when(parsers.parse('I ask for car "{ref}" expecting an error'))
def ask_error(ctx, ref):
    with pytest.raises(ValueError) as e:
        asyncio.run(server.get_car(ref))
    ctx["error"] = str(e.value)


@then(parsers.parse('the error mentions "{text}"'))
def error_mentions(ctx, text):
    assert text in ctx["error"]


@then(parsers.parse('I get car {cid:d} "{title}" for {price:d} euro'))
def got_car(ctx, cid, title, price):
    c = ctx["car"]
    assert (c["id"], c["title"], c["price_eur"]) == (cid, title, price)


@then(parsers.parse("the battery is {cap:g} kWh with a state of health of {pct:g} percent"))
def battery(ctx, cap, pct):
    b = ctx["car"]["battery"]
    assert (b["capacity_kwh"], b["soh_pct"]) == (cap, pct)
    assert b["report_url"] is None and b["report_note"]


@then(parsers.parse("the warranty is {m:d} months"))
def warranty(ctx, m):
    assert ctx["car"]["warranty"]["months"] == m


@then(parsers.parse('flag "{name}" is true from the "{source}"'))
def flag_true(ctx, name, source):
    f = ctx["car"]["equipment_flags"][name]
    assert f["value"] is True and any(e["source"] == source for e in f["evidence"])


@then(parsers.parse('flag "{name}" is unknown'))
def flag_unknown(ctx, name):
    assert ctx["car"]["equipment_flags"][name]["value"] is None


@then(parsers.parse('flag "{name}" is unknown with a note "{text}"'))
def flag_note(ctx, name, text):
    f = ctx["car"]["equipment_flags"][name]
    assert f["value"] is None and text in f["note"]


@then(parsers.parse("the expected availability is month {m:d} of {y:d}"))
def available(ctx, m, y):
    a = ctx["car"]["status"]["availability"]
    assert (a["month"], a["year"]) == (m, y)


@then("the car is reserved")
def car_reserved(ctx):
    assert ctx["car"]["status"]["reserved"] is True and ctx["car"]["status"]["available"] is False


@then(parsers.parse("the price excl. VAT is {n:d} euro"))
def excl_vat(ctx, n):
    assert ctx["car"]["price_excl_vat_eur"] == n


@then("the listing is marked as representative")
def representative(ctx):
    assert "informatief" in ctx["car"]["representative_listing"]


@then(parsers.parse('the contact phone is "{phone}"'))
def phone(ctx, phone):
    assert ctx["car"]["contact"]["phone"] == phone


@then(parsers.parse('the reserve link ends with "{tail}"'))
def reserve(ctx, tail):
    assert ctx["car"]["contact"]["reserve_url"].endswith(tail)


@given(parsers.parse('the site lists "{value}" as the battery of car "{slug}"'))
def capacity_is_soh(site, value, slug):
    site.edits += [("83.9 kwh", value.lower()), (" 83.9 kWh</span>", f" {value}</span>")]


@then(parsers.parse("car {cid:d} has a battery capacity note"))
def kwh_note(ctx, cid):
    assert "state of health" in _car(ctx, cid)["battery_kwh_note"]


@then("the battery capacity has a note")
def capacity_note(ctx):
    assert "state of health" in ctx["car"]["battery"]["capacity_note"]


@given("the site shows price 0 for the Polestar 2 Standard Range")
def price_zero(site):
    site.edits.append(("&nbsp;24.995", "&nbsp;0"))


@then(parsers.parse("car {cid:d} is marked as price on request"))
def on_request(ctx, cid):
    c = _car(ctx, cid)
    assert c["price_eur"] is None and c["price_on_request"] is True


@then(parsers.parse("car {cid:d} is not in the result"))
def absent(ctx, cid):
    assert all(c["id"] != cid for c in ctx["result"]["cars"])


@then("the result says price filters leave out cars with the price on request")
def on_request_note(ctx):
    assert "price on request" in ctx["result"]["price_note"]


@then("the car is marked as price on request")
def car_on_request(ctx):
    assert ctx["car"]["price_eur"] is None and ctx["car"]["price_on_request"] is True


@then(parsers.parse("car {cid:d} is marked as a representative listing"))
def representative_in_search(ctx, cid):
    assert "informatief" in _car(ctx, cid)["representative_listing"]


@then("no car page was read")
def no_car_pages(ctx, site):
    assert site.detail_requests() == 0
