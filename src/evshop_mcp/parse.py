"""Parsers for evshop.be pages and its WordPress REST API.

All input is untrusted text from a third-party site. It is only matched with
regular expressions or decoded as JSON; nothing in it is ever executed or
followed except links to the same site that the server builds itself.
"""

from __future__ import annotations

import html
import json
import re
import unicodedata
from typing import Any
from urllib.parse import urlparse

BASE_URL = "https://evshop.be"
LIST_PATH = "/elektrische-wagen-kopen/"
PRODUCTS_API = "/wp-json/wp/v2/product"
BRANDS_API = "/wp-json/wp/v2/brand"
PRODUCT_FIELDS = "id,slug,link,title,content,brand,class_list,date,modified"
MAX_TEXT = 300  # longest string copied from the site into a tool result

# The one EV Shop location (approximate street-level position of Mechelsesteenweg, Dendermonde).
DEALER: dict[str, Any] = {
    "name": "EV Shop",
    "address": "Mechelsesteenweg 328M, 9200 Dendermonde, Belgium",
    "postcode": "9200",
    "city": "Dendermonde",
    "lat": 51.0336,
    "lon": 4.1111,
    "phone": "+32 52 86 04 57",
    "email": "info@evshop.be",
    "opening_hours": "Mon-Fri 9:00-17:00 (the site also mentions Mon-Sat)",
    "contact_url": BASE_URL + "/contact/",
    "coordinates_note": "street-level estimate from OpenStreetMap; the house number is not mapped",
}
BATTERY_SERVICE_URL = BASE_URL + "/battery-check/"

# Products that are not cars for sale (the "we find your car" service page).
NOT_A_CAR_SLUGS = {"wij-zoeken-jouw-auto"}


def clean(s: Any, limit: int = MAX_TEXT) -> str:
    """Tags removed, entities decoded, whitespace collapsed, length capped."""
    t = html.unescape(re.sub(r"<[^>]+>", " ", str(s or "")))
    t = re.sub(r"\s+", " ", t).strip()
    return t[:limit]


def lines(fragment: str) -> list[str]:
    """Text lines of an HTML fragment: one per block element or <br>."""
    t = re.sub(r"(?i)<br\s*/?>|</(p|li|div|h\d|ul|ol|tr)>", "\n", fragment or "")
    out = []
    for raw in t.split("\n"):
        c = clean(raw)
        if c:
            out.append(c)
    return out


def norm(s: Any) -> str:
    """Lower case without diacritics ("Citroën" -> "citroen"); other characters become one space."""
    t = unicodedata.normalize("NFKD", str(s or "").lower())
    t = "".join(ch for ch in t if not unicodedata.combining(ch))
    return re.sub(r"[^0-9a-z]+", " ", t).strip()


def int_eur(s: str | None) -> int | None:
    """"24.995" -> 24995; "0" or nothing -> None (the site shows 0 when there is no price)."""
    if not s:
        return None
    digits = re.sub(r"[^\d]", "", s.split(",")[0])
    v = int(digits) if digits else 0
    return v or None


def eur_cents(s: str | None) -> float | None:
    """"€ 1.075,00" -> 1075.0."""
    m = re.search(r"(\d[\d.]*)(?:,(\d{1,2}))?", s or "")
    if not m:
        return None
    v = float(m.group(1).replace(".", "") + "." + (m.group(2) or "0"))
    return v or None


def kwh(s: str | None) -> float | int | None:
    """"69 kwh" -> 69, "85.4 kWh" / "94,9 kWh" -> 85.4 / 94.9."""
    m = re.search(r"(\d{1,3}(?:[.,]\d{1,2})?)\s*kwh", s or "", re.I)
    if not m:
        return None
    v = float(m.group(1).replace(",", "."))
    return int(v) if v.is_integer() else v


_THOUSANDS = r"\d{1,3}(?:[ .,\u00a0\u202f]\d{3})+|\d+"


def _whole(text: str) -> int:
    return int(re.sub(r"\D", "", text))


def km(s: str | None) -> int | None:
    """"56000 km" / "56.000 km" / "56 000 km" / "56,000 km" -> 56000."""
    m = re.search(rf"({_THOUSANDS})\s*km", s or "", re.I)
    return _whole(m.group(1)) if m else None


def product_id_from_url(url: str) -> int | None:
    m = re.search(r"[?&](?:p|id)=(\d+)", url or "")
    return int(m.group(1)) if m else None


def slug_from_url(url: str) -> str | None:
    """The product slug of an evshop.be product URL, or None for other URLs."""
    p = urlparse(url or "")
    if p.netloc and p.netloc.lower().removeprefix("www.") != "evshop.be":
        return None
    m = re.fullmatch(r"/(?:(?:nl|en|fr)/)?product/([a-z0-9-]+)/?", p.path or "")
    return m.group(1) if m else None


# ---------------------------------------------------------------- list pages

_CARD_SPLIT = re.compile(r'<li class="[^"]*\bproduct type-product\b')


def parse_list(page: str) -> dict[str, Any]:
    """Cars on one list page and the URL of the next page (None on the last page)."""
    cards = []
    for chunk in _CARD_SPLIT.split(page)[1:]:
        link = re.search(r'href="(https://evshop\.be/product/[^"]+)"', chunk)
        if not link:
            continue
        title = re.search(r"<h2[^>]*>(.*?)</h2>", chunk, re.S)
        facts = [clean(x) for x in re.findall(r'fusion-li-item-content">(.*?)</div>', chunk, re.S)]
        price = re.search(r'custom-acf_field-evshop-price">(.*?)</div>', chunk, re.S)
        lease = re.search(r'custom-acf_field-evshop-leasing_amount">(.*?)</div>', chunk, re.S)
        img = re.search(r'data-orig-src="(https://evshop\.be/wp-content/uploads/[^"]+\.(?:jpe?g|png|webp))"', chunk)
        price_html = price.group(1) if price else ""
        amount = re.search(r"currencySymbol\">€</span>&nbsp;([\d.]+)", price_html)
        lease_text = clean(lease.group(1)) if lease else ""
        url = link.group(1)
        cards.append(
            {
                "url": url,
                "slug": slug_from_url(url),
                "title": clean(title.group(1)) if title else None,
                "battery_kwh": next((v for v in map(kwh, facts) if v is not None), None),
                "km": km(facts[1]) if len(facts) > 1 else None,
                "range_km": km(facts[2]) if len(facts) > 2 else None,
                "price_eur": int_eur(amount.group(1)) if amount else None,
                "price_on_request": amount is not None and int_eur(amount.group(1)) is None,
                "vat_deductible": "aftrekbaar" in price_html.lower(),
                "lease_eur_month": eur_cents(lease_text) if "per maand" in lease_text else None,
                "image": img.group(1) if img else None,
            }
        )
    nxt = re.search(r'<a class="pagination-next"[^>]*href="([^"]+)"', page)
    return {"cars": cards, "next": html.unescape(nxt.group(1)) if nxt else None}


# ---------------------------------------------------------------- WordPress API


def parse_json_list(text: str) -> list[dict[str, Any]]:
    try:
        data = json.loads(text)
    except ValueError:
        raise ValueError("the site's API returned something that is not JSON") from None
    if not isinstance(data, list):
        raise ValueError("the site's API returned an unexpected JSON shape")
    return [d for d in data if isinstance(d, dict)]


def wp_product(rec: dict[str, Any]) -> dict[str, Any]:
    """The fields of a /wp/v2/product record that the server uses."""
    content = rec.get("content")
    body = content.get("rendered", "") if isinstance(content, dict) else ""
    title = rec.get("title")
    brands = rec.get("brand") if isinstance(rec.get("brand"), list) else []
    return {
        "id": rec.get("id") if isinstance(rec.get("id"), int) else None,
        "slug": str(rec.get("slug") or ""),
        "url": str(rec.get("link") or ""),
        "title": clean(title.get("rendered") if isinstance(title, dict) else ""),
        "brand_ids": [b for b in brands if isinstance(b, int)],
        "in_stock": "outofstock" not in (rec.get("class_list") if isinstance(rec.get("class_list"), list) else []),
        "listed": str(rec.get("date") or "")[:10] or None,
        "updated": str(rec.get("modified") or "")[:10] or None,
        "lines": lines(body),
    }


# ---------------------------------------------------------------- facts in free text

_SOH = [
    re.compile(r"(\d{2,3}(?:[.,]\d{1,2})?)\s*%\s*\(?\s*(?:soh|state of health|batterij\s*capaciteit|batterijgezondheid|battery)", re.I),
    re.compile(r"(?:soh|state of health|batterij\s*capaciteit|batterijgezondheid)\s*[:=(]?\s*(\d{2,3}(?:[.,]\d{1,2})?)\s*%", re.I),
]


_GUARANTEE = re.compile(r"garantie|warranty|gewaarborgd|minimaal|minimum", re.I)


def soh(texts: list[str]) -> tuple[float | None, str | None]:
    """Battery state of health in % and the line it was read from."""
    for line in texts:
        if _GUARANTEE.search(line):  # "8 jaar garantie op 70% SoH" is a promise, not a measurement
            continue
        for rx in _SOH:
            m = rx.search(line)
            if m:
                v = float(m.group(1).replace(",", "."))
                if 50 <= v <= 100:
                    return (int(v) if v.is_integer() else v), line
    return None, None


CAPACITY_IS_SOH_NOTE = (
    "the listed capacity equals the state of health in %; the site probably put the SoH in the "
    "capacity field, so the real capacity is unknown"
)


def capacity_note(capacity: float | int | None, soh_pct: float | int | None) -> str | None:
    """A note when a battery capacity in kWh is really the state of health in %."""
    if capacity is not None and soh_pct is not None and abs(capacity - soh_pct) < 0.05:
        return CAPACITY_IS_SOH_NOTE
    return None


def first_registration(texts: list[str]) -> str | None:
    """"01/2023" on a line of its own (EV Shop's usual way to give the first registration)."""
    for line in texts[:8]:
        m = re.fullmatch(r"(0?[1-9]|1[0-2])\s*/\s*(20\d\d)", line.strip())
        if m:
            return f"{int(m.group(2))}-{int(m.group(1)):02d}"
    return None


_THIRD_PARTY = re.compile(r"verkocht (?:in opdracht van|door een derde partij)|in opdracht van (?:onze|een) klant", re.I)


def third_party(texts: list[str]) -> str | None:
    """The line saying EV Shop sells the car on behalf of someone else, if any."""
    return next((t for t in texts if _THIRD_PARTY.search(t)), None)


_REPRESENTATIVE = re.compile(r"louter informatief|levertijd", re.I)


def representative(texts: list[str]) -> str | None:
    """The line saying the listing shows a model to order rather than one car in stock."""
    return next((t for t in texts if _REPRESENTATIVE.search(t)), None)


def warranty_lines(texts: list[str]) -> list[str]:
    return [t for t in texts if re.search(r"garantie|warranty", t, re.I)][:6]


_MONTHS = {
    "januari": 1, "februari": 2, "maart": 3, "april": 4, "mei": 5, "juni": 6, "juli": 7,
    "augustus": 8, "september": 9, "oktober": 10, "november": 11, "december": 12,
}


def availability(title: str) -> dict[str, Any] | None:
    """"... ( beschikbaar januari 2027)" in a title -> expected availability."""
    m = re.search(r"beschikbaar\s+(?:(begin|half|eind)\s+)?([a-z]+)(?:\s+(20\d\d))?", title or "", re.I)
    if not m or m.group(2).lower() not in _MONTHS:
        return None
    month = _MONTHS[m.group(2).lower()]
    return {"text": clean(m.group(0)), "month": month, "year": int(m.group(3)) if m.group(3) else None}


# Tri-state equipment flags: True when a line names the item, False when a line
# says it is missing, None when nothing is said (unknown, not "absent").
FLAGS: dict[str, re.Pattern[str]] = {
    "heat_pump": re.compile(r"warmtepomp|heat\s*-?pump|pompe\s+[aà]\s+chaleur", re.I),
    "tow_hitch": re.compile(r"trekhaak|towbar|tow\s*hitch|attelage", re.I),
    "camera_360": re.compile(
        r"360\s*°?\s*(?:graden\s*)?(?:camera|cam\b|surround|view|zicht|$)|(?:camera|surround\s*view|area\s*view)[^.;|]{0,20}360"
        r"|sensoren[^.;|]{0,40}\+\s*360|around\s*view|surround\s*view\s*camera",
        re.I,
    ),
}
# A negation counts only right before the item ("geen trekhaak", "zonder elektrische trekhaak")
# or right after it ("Warmtepomp: nee"); "Vaste trekhaak (niet afneembaar)" stays positive.
_NEG_BEFORE = re.compile(r"\b(geen|zonder|no|without|sans)\s+(?:[\w-]+\s+){0,2}$", re.I)
_NEG_AFTER = re.compile(r"^\s*[:=-]\s*(nee|neen|no|niet|non)\b", re.I)
_PREPARED = re.compile(r"(voorbereiding|voorbereid|prepar\w*)\s+(?:voor\s+)?(?:[\w-]+\s+)?$", re.I)
_POWER_AFTER = re.compile(r"^\s*(pk|ps|hp|kw)\b", re.I)


def _is_power(text: str, m: re.Match[str]) -> bool:
    """The "360" in the match is a horsepower figure ("265 kW/360 PK")."""
    i = text.find("360", m.start(), m.end())
    return i >= 0 and bool(_POWER_AFTER.match(text[i + 3 :]))


def equipment_flags(sources: dict[str, list[str]]) -> dict[str, dict[str, Any]]:
    """Flags with the lines and the source ("options" list or "description") they came from."""
    out: dict[str, dict[str, Any]] = {}
    for name, rx in FLAGS.items():
        value: bool | None = None
        hits: list[dict[str, str]] = []
        note = None
        for source, texts in sources.items():
            for t in texts:
                for m in rx.finditer(t):
                    before = t[: m.start()]
                    if name == "camera_360" and (_is_power(t, m) or "dashcam" in before.lower()):
                        continue
                    hits.append({"source": source, "text": t})
                    if _NEG_BEFORE.search(before) or _NEG_AFTER.match(t[m.end() :]):
                        value = False if value is None else value
                    elif _PREPARED.search(before):
                        note = "only prepared for it (pre-wiring), not fitted"
                    else:
                        value = True
                    break
        flag: dict[str, Any] = {"value": value, "evidence": hits[:4]}
        if note and value is not True:
            flag["note"] = note
        out[name] = flag
    return out


# ---------------------------------------------------------------- car pages


def _section(page: str, start: str) -> str:
    i = page.find(start)
    if i < 0:
        return ""
    j = page.find("</ul>", i)
    return page[i : j if j > 0 else None]


def parse_detail(page: str) -> dict[str, Any] | None:
    """One car page; None when the page is not a car (no specification list)."""
    specs_html = _section(page, "<ul class='car-specs-list'>")
    if not specs_html:
        return None
    specs = {clean(k): clean(v) for k, v in re.findall(r"<strong>(.*?)</strong>\s*<span>(.*?)</span>", specs_html, re.S)}
    options = [clean(o) for o in re.findall(r'car-options-item">(.*?)</li>', _section(page, "<ul class='car-options-list'>"), re.S)]
    title = re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S)
    canonical = re.search(r'<link rel="canonical" href="([^"]+)"', page)
    shortlink = re.search(r"<link rel='shortlink' href='([^']+)'", page)
    labels = [clean(x) for x in re.findall(r"car-status-label'>(.*?)<", page)]
    price_block = re.search(r'fusion-woo-price-tb[^>]*>\s*<p class="price">(.*?)</p>', page, re.S)
    amounts = re.findall(r"currencySymbol\">€</span>&nbsp;([\d.]+)", price_block.group(1) if price_block else "")
    excl = price_block is not None and "excl. BTW" in price_block.group(1)
    desc = []
    desc_i = page.find('id="tab-description"')
    if desc_i >= 0:
        body = page[page.find(">", desc_i) + 1 :]
        body = re.sub(r"(?s)^\s*<h2[^>]*>.*?</h2>", "", body)
        desc = lines(body.split("</div>", 1)[0])
    images = []
    for src in re.findall(r'data-large_image="(https://evshop\.be/wp-content/uploads/[^"]+)"', page):
        if src not in images:
            images.append(src)
    url = canonical.group(1) if canonical else None
    return {
        "id": product_id_from_url(shortlink.group(1)) if shortlink else None,
        "url": url,
        "slug": slug_from_url(url or ""),
        "title": clean(title.group(1)) if title else None,
        "status_labels": labels,
        "price_eur": int_eur(amounts[0]) if amounts else None,
        "price_on_request": bool(amounts) and int_eur(amounts[0]) is None,
        "price_excl_vat_eur": int_eur(amounts[1]) if excl and len(amounts) > 1 else None,
        "specs": specs,
        "options": options,
        "description": desc,
        "images": images[:20],
    }


def status(labels: list[str]) -> dict[str, Any]:
    low = [x.lower() for x in labels]
    sold = any("verkocht" in x for x in low)
    reserved = any("gereserveerd" in x or "reserved" in x for x in low)
    return {
        "labels": labels,
        "sold": sold,
        "reserved": reserved,
        "available": bool(labels) and not sold and not reserved,
    }


def spec_int(specs: dict[str, str], key: str) -> int | None:
    m = re.search(_THOUSANDS, specs.get(key, ""))
    return _whole(m.group(0)) if m else None
