import json

import pytest

from evshop_mcp import parse
from tests.fakesite import fixture


def test_clean_and_lines():
    assert parse.clean("<b>a&amp;b</b>\n  c") == "a&b c"
    assert parse.clean("x" * 400) == "x" * parse.MAX_TEXT
    assert parse.clean(None) == ""
    assert parse.lines("<p>a<br/>b</p><ul><li>c</li><li> </li></ul>") == ["a", "b", "c"]


@pytest.mark.parametrize("s,v", [("24.995", 24995), ("0", None), ("", None), (None, None), ("abc", None), ("1.075,00", 1075)])
def test_int_eur(s, v):
    assert parse.int_eur(s) == v


@pytest.mark.parametrize("s,v", [("€ 1.075,00 leasing", 1075.0), ("€ 695,86", 695.86), ("-", None), ("€ 0,00", None), (None, None)])
def test_eur_cents(s, v):
    assert parse.eur_cents(s) == v


@pytest.mark.parametrize("s,v", [("69 kwh", 69), ("85.4 kWh", 85.4), ("94,9 kWh", 94.9), ("56000 km", None), (None, None)])
def test_kwh(s, v):
    assert parse.kwh(s) == v


@pytest.mark.parametrize("s,v", [("56000 km", 56000), ("56.000 km", 56000), ("69 kwh", None), (None, None)])
def test_km(s, v):
    assert parse.km(s) == v


@pytest.mark.parametrize(
    "url,slug",
    [
        ("https://evshop.be/product/bmw-i4/", "bmw-i4"),
        ("https://www.evshop.be/en/product/bmw-i4", "bmw-i4"),
        ("/product/bmw-i4/", "bmw-i4"),
        ("https://example.com/product/bmw-i4/", None),
        ("https://evshop.be/contact/", None),
        ("", None),
    ],
)
def test_slug_from_url(url, slug):
    assert parse.slug_from_url(url) == slug


def test_product_id_from_url():
    assert parse.product_id_from_url("https://evshop.be/?p=12") == 12
    assert parse.product_id_from_url("https://evshop.be/wagen-reserveren/?id=7") == 7
    assert parse.product_id_from_url("https://evshop.be/") is None


def test_list_page():
    page = parse.parse_list(fixture("list_page1.html"))
    assert len(page["cars"]) == 12
    assert page["next"] == "https://evshop.be/elektrische-wagen-kopen/page/2/"
    first = page["cars"][0]
    assert first["title"] == "Polestar 2 Standard Range"
    assert (first["battery_kwh"], first["km"], first["range_km"], first["price_eur"]) == (69, 56000, 474, 24995)
    assert first["vat_deductible"] is False and first["lease_eur_month"] is None
    last = page["cars"][-1]
    assert last["vat_deductible"] is True and last["lease_eur_month"] == 759.0
    assert parse.parse_list(fixture("list_page6.html"))["next"] is None


def test_list_page_skips_cards_without_a_product_link_and_tolerates_missing_parts():
    page = '<li class="x product type-product">no link</li><li class="product type-product"><a href="https://evshop.be/product/a/">x</a></li>'
    cars = parse.parse_list(page)["cars"]
    assert cars == [{"url": "https://evshop.be/product/a/", "slug": "a", "title": None, "battery_kwh": None, "km": None,
                     "range_km": None, "price_eur": None, "price_on_request": False, "vat_deductible": False, "lease_eur_month": None, "image": None}]


def test_json_list():
    assert parse.parse_json_list('[{"a": 1}, 2]') == [{"a": 1}]
    with pytest.raises(ValueError, match="not JSON"):
        parse.parse_json_list("<html>")
    with pytest.raises(ValueError, match="unexpected JSON shape"):
        parse.parse_json_list('{"code": "x"}')


def test_wp_product():
    rec = json.loads(fixture("wp_products.json"))[0]
    p = parse.wp_product(rec)
    assert p["id"] == 20035 and p["slug"] == "polestar-2-standard-range" and p["in_stock"] is True
    assert p["lines"][1] == "01/2023" and p["listed"] == "2026-12-16"
    assert parse.wp_product({"id": "x", "class_list": ["outofstock"], "brand": "bad"}) == {
        "id": None, "slug": "", "url": "", "title": "", "brand_ids": [], "in_stock": False,
        "listed": None, "updated": None, "lines": []}
    assert parse.wp_product({"class_list": "bad"})["in_stock"] is True


@pytest.mark.parametrize(
    "line,v",
    [
        ("97% batterijcapaciteit ( SoH)", 97),
        ("91,8 % SoH (batterijcapaciteit)", 91.8),
        ("Batterijcapaciteit 95,4%", 95.4),
        ("SoH: 93.3%", 93.3),
        ("120% SoH", None),
        ("geen info", None),
    ],
)
def test_soh(line, v):
    assert parse.soh(["x", line])[0] == v


def test_first_registration():
    assert parse.first_registration(["Title", "01/2023"]) == "2023-01"
    assert parse.first_registration(["Title", "fabrieksgarantie 01/2029"]) is None
    assert parse.first_registration([]) is None


def test_third_party_and_warranty():
    lines = ["*Deze wagen wordt in opdracht van onze klant verkocht.", "12 maanden garantie"]
    assert parse.third_party(lines) == lines[0]
    assert parse.third_party(["gewoon"]) is None
    assert parse.warranty_lines(lines) == ["12 maanden garantie"]


def test_availability():
    assert parse.availability("Audi Q6 ( beschikbaar januari 2027)") == {"text": "beschikbaar januari 2027", "month": 1, "year": 2027}
    assert parse.availability("A6 beschikbaar half december")["year"] is None
    assert parse.availability("snel beschikbaar") is None
    assert parse.availability("") is None


def test_equipment_flags():
    f = parse.equipment_flags({"options": ["360° camera"], "description": ["Warmtepomp", "geen trekhaak"]})
    assert f["heat_pump"]["value"] is True and f["heat_pump"]["evidence"] == [{"source": "description", "text": "Warmtepomp"}]
    assert f["tow_hitch"]["value"] is False
    assert f["camera_360"]["value"] is True
    # a later positive line wins over a negative one; a negative after a positive keeps it true
    f = parse.equipment_flags({"description": ["zonder trekhaak", "Afneembare trekhaak", "geen trekhaak"]})
    assert f["tow_hitch"]["value"] is True
    # prepared only: unknown with a note; horsepower "360 PK" and a dashcam are no camera
    f = parse.equipment_flags({"description": ["Voorbereiding trekhaak", "265 kW/360 PK", "Dashcam 360° optioneel"]})
    assert f["tow_hitch"]["value"] is None and "prepared" in f["tow_hitch"]["note"]
    assert f["camera_360"] == {"value": None, "evidence": []}
    f = parse.equipment_flags({"description": ["Voorbereiding trekhaak", "Trekhaak"]})
    assert f["tow_hitch"]["value"] is True and "note" not in f["tow_hitch"]


def test_detail_pages():
    d = parse.parse_detail(fixture("detail_byd_han.html"))
    assert d["id"] == 9119 and d["slug"] == "byd-han" and d["status_labels"] == ["Op Voorraad", "Gereserveerd"]
    assert (d["price_eur"], d["price_excl_vat_eur"]) == (54989, 45445)
    assert d["specs"]["Batterij capaciteit"] == "85.4 kWh" and len(d["options"]) == 77
    assert len(d["images"]) == len(set(d["images"])) > 0
    p = parse.parse_detail(fixture("detail_polestar2.html"))
    assert p["price_excl_vat_eur"] is None and p["description"][1] == "01/2023"


def test_detail_without_specs_is_not_a_car():
    assert parse.parse_detail("<html></html>") is None


def test_detail_minimal_page():
    page = "<ul class='car-specs-list'><li><strong>Merk</strong><span> X </span></li></ul>"
    d = parse.parse_detail(page)
    assert d["specs"] == {"Merk": "X"} and d["id"] is None and d["url"] is None and d["slug"] is None
    assert d["title"] is None and d["price_eur"] is None and d["options"] == [] and d["description"] == []
    page += '<div id="tab-description"><p>a</p></div>'
    assert parse.parse_detail(page)["description"] == ["a"]
    page2 = "<ul class='car-specs-list'></ul><div id=\"tab-description\"><h2>B</h2><p>b</p></div>"
    assert parse.parse_detail(page2)["description"] == ["b"]
    images = '<img data-large_image="https://evshop.be/wp-content/uploads/a.jpg"><img data-large_image="https://evshop.be/wp-content/uploads/a.jpg">'
    assert parse.parse_detail(page2 + images)["images"] == ["https://evshop.be/wp-content/uploads/a.jpg"]


def test_unterminated_sections():
    assert parse._section("<ul class='x'><li>a", "<ul class='x'>") == "<ul class='x'><li>a"


def test_status():
    assert parse.status(["Op Voorraad"]) == {"labels": ["Op Voorraad"], "sold": False, "reserved": False, "available": True}
    assert parse.status(["Verkocht"])["sold"] is True
    assert parse.status(["Op Voorraad", "Gereserveerd"])["available"] is False
    assert parse.status([])["available"] is False


def test_spec_int():
    assert parse.spec_int({"Garantie": " 12 maand(en)"}, "Garantie") == 12
    assert parse.spec_int({"Kilometerstand": "56.000 km"}, "Kilometerstand") == 56000
    assert parse.spec_int({}, "Garantie") is None


@pytest.mark.parametrize(
    "line,flag,value",
    [
        ("Vaste trekhaak (niet afneembaar)", "tow_hitch", True),
        ("Warmtepomp, trekhaak, geen panoramadak", "heat_pump", True),
        ("Warmtepomp, trekhaak, geen panoramadak", "tow_hitch", True),
        ("Warmtepomp: nee", "heat_pump", False),
        ("Trekhaak - neen", "tow_hitch", False),
        ("Geen warmtepomp", "heat_pump", False),
        ("zonder elektrische trekhaak", "tow_hitch", False),
        ("360° camera en 408 pk", "camera_360", True),
        ("Sensoren voor en achter + 360°", "camera_360", True),
        ("265 kW/360 PK", "camera_360", None),
        ("Dashcam met 360° camera", "camera_360", None),
        ("Sensoren voor + 360 pk", "camera_360", None),
    ],
)
def test_negation_and_exclusions_apply_only_next_to_the_item(line, flag, value):
    assert parse.equipment_flags({"description": [line]})[flag]["value"] is value


@pytest.mark.parametrize(
    "lines,v",
    [
        (["Batterijgarantie 8 jaar of 160.000 km op 70% batterijcapaciteit"], None),
        (["8 jaar garantie op minimaal 70% SoH"], None),
        (["Garantie op 70% SoH", "93,1% SoH"], 93.1),
        (["Battery warranty: 70% state of health"], None),
    ],
)
def test_warranty_lines_are_not_the_state_of_health(lines, v):
    assert parse.soh(lines)[0] == v


@pytest.mark.parametrize("s,v", [("Citroën", "citroen"), ("Škoda Enyaq", "skoda enyaq"), ("ID.4", "id 4"), ("ë-C4", "e c4")])
def test_norm_drops_diacritics(s, v):
    assert parse.norm(s) == v


@pytest.mark.parametrize("s", ["56 000 km", "56,000 km", "56.000 km", "56\u202f000 km", "56\u00a0000km", "56000 km"])
def test_km_thousands_separators(s):
    assert parse.km(s) == 56000


def test_spec_int_thousands_separators():
    assert parse.spec_int({"Kilometerstand": " 56 000 km"}, "Kilometerstand") == 56000
