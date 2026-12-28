# evshop-mcp

[![tests](https://github.com/gjoris/evshop-mcp/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/gjoris/evshop-mcp/actions/workflows/tests.yml?query=branch%3Amain)
[![live canary](https://github.com/gjoris/evshop-mcp/actions/workflows/canary.yml/badge.svg)](https://github.com/gjoris/evshop-mcp/actions/workflows/canary.yml)
[![coverage](https://img.shields.io/badge/coverage-100%25%20lines%20%2B%20branches-brightgreen)](https://github.com/gjoris/evshop-mcp/blob/main/pyproject.toml)
[![release](https://img.shields.io/github/v/release/gjoris/evshop-mcp)](https://github.com/gjoris/evshop-mcp/releases/latest)
[![python](https://img.shields.io/badge/python-%E2%89%A53.12-blue)](https://github.com/gjoris/evshop-mcp/blob/main/pyproject.toml)
[![license: MIT](https://img.shields.io/github/license/gjoris/evshop-mcp)](https://github.com/gjoris/evshop-mcp/blob/main/LICENSE)

A read-only [MCP](https://modelcontextprotocol.io) server (stdio) for the stock of
**EV Shop** — <https://evshop.be>, a used electric car specialist in Dendermonde (Belgium) that
runs a battery analysis on its cars.

The site is WordPress/WooCommerce. The server reads three public sources:

| Source | Used for |
|---|---|
| `/elektrische-wagen-kopen/` and `/page/N/` (12 cars per page) | price, VAT-deductible, lease, battery kWh, km, range |
| `/wp-json/wp/v2/product` and `/wp-json/wp/v2/brand` (WordPress REST API) | id, brand, description (first registration, state of health) |
| `/product/<slug>/` (one car page) | specifications, options, status (reserved), price excl. VAT |

No login, no browser, no JavaScript is ever executed.

## Tools

| Tool | What it does |
|---|---|
| `search_cars` | Filter on brand, model (title words; case and accents are ignored), price, year, km, battery kWh, and postcode + radius. Adds `distance_km` (straight line to the showroom). `include_details=true` also reads each result's car page for reservation status. |
| `get_car` | One car by id, slug or URL: specifications, full option list, tri-state flags for heat pump, tow hitch and 360° camera (with evidence and source), battery capacity and state of health, range, warranty, status, price incl./excl. VAT and contact. |

Some listings show a model EV Shop can order ("afbeeldingen louter informatief", "levertijden
3–10 weken"), not one car in stock. Both tools return the line that says so as
`representative_listing`; for such cars "Bouwjaar" and km describe a new car.

The site shows € 0 when the price is on request: such cars get `price_eur: null` and
`price_on_request: true`, and price filters leave them out.

When the listed battery capacity equals the state of health in % (the site sometimes puts the SoH
in the capacity field), `battery_kwh_note` says so; the real capacity is then unknown.

Equipment flags are `true` (named in the option list or description), `false` (explicitly
absent: "geen trekhaak", "zonder warmtepomp" or "Warmtepomp: nee") or `null` (not mentioned — unknown, not absent). A tow hitch that is
only "voorbereiding" (pre-wiring) stays `null` with a note.

## What the data can and cannot tell you

- **Battery report.** EV Shop advertises a battery analysis with a report, but it does not publish
  the report per car. `get_car` returns `battery.report_url: null` with a note; ask EV Shop for the
  report. The state of health (`battery_soh_pct`) is read from the description when the dealer
  wrote it there (e.g. "96.4% Batterijcapaciteit", "91,8 % SoH") — about a third of the cars. Warranty promises such as "8 jaar garantie op 70% SoH"
  are skipped.
- **Year.** The first registration ("06/2022") is in the description for some cars only. For the
  others the year comes from "Bouwjaar" on the car page, which costs one request per car. Year
  filters therefore read car pages, up to `EVSHOP_MAX_DETAILS` per search; cars that could not be
  checked are listed under `not_checked`.
- **Reservation status** ("Op Voorraad", "Gereserveerd", "Snel Beschikbaar") is only on car pages:
  use `get_car` or `include_details=true`.
- **Range.** "Actieradius" is the manufacturer figure, normally WLTP.
- **Third-party sales.** Some cars are sold on behalf of a customer or a third party; the
  description says so and `sold_by_third_party` reflects it. Warranty can differ for those.
- **Distance.** There is one showroom (Mechelsesteenweg 328M, 9200 Dendermonde). Its coordinates
  are a street-level estimate from OpenStreetMap; `distance_km` is a straight line from the
  postcode centroid.

## robots.txt

evshop.be's `robots.txt` blocks AI crawlers such as ClaudeBot and Claude-Web site-wide, and asks
all agents to avoid heavy filter URLs (`?orderby=`, `?pagesize=`, `?pagenumber=`, `?add_to_wishlist=`,
nonce/action parameters). This server is not a crawler: it fetches only when a user calls a tool,
never indexes or stores the site beyond a short cache, says who it is in its user agent, keeps to
those generic `Disallow` rules (it uses `/page/N/` paths and the `min_price_incl`/`max_price_incl`
filters the site itself links to), and waits at least a second between requests. If EV Shop asks
for automated access to stop, this project will honour that.

## Install

Requires [uv](https://docs.astral.sh/uv/) and Python ≥ 3.12.

```bash
git clone https://github.com/gjoris/evshop-mcp.git
cd evshop-mcp
uv sync
claude mcp add -s user evshop -- uv run --directory "$PWD" evshop-mcp
```

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `EVSHOP_MIN_INTERVAL_S` | `1.2` | seconds between requests (never below 1) |
| `EVSHOP_CACHE_TTL_S` | `1800` | how long a list page or API answer is reused |
| `EVSHOP_CAR_TTL_S` | `7200` | how long a car page is reused (never shorter than the above) |
| `EVSHOP_STALE_MAX_S` | `86400` | how old a cached page may be when the site fails |
| `EVSHOP_CACHE_DIR` | `~/.cache/evshop-mcp` | disk cache; empty or `off` disables it |
| `EVSHOP_MAX_LIST_PAGES` | `15` | list pages read per search |
| `EVSHOP_MAX_DETAILS` | `25` | car pages read per search (year filter, `include_details`) |

## Speed

A search without year filters reads the list pages (~1.9 MB each, 12 cars) and one API answer:
~10–15 s for the whole stock, less with a price filter. Year filters (for cars whose description
has no first registration) and `include_details=true` read one car page per car, ≥1 s apart:
the 24 cars up to EUR 35,000 took ~45 s the first time. Car pages are then reused for 2 hours.

## Politeness and safety

- One request at a time, at least 1 s apart, cached in memory and on disk.
- The user agent says what it is: `evshop-mcp/<version> (+https://github.com/gjoris/evshop-mcp)`.
- Everything from the site is treated as untrusted data: it is parsed as JSON or matched as
  text, never executed, and only links on `evshop.be` that the server builds itself are followed.
  Redirects are followed by hand and only within `https://evshop.be`; a body is abandoned past 10 MB.

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md). Tests run offline against saved pages:

```bash
uv run pytest                          # unit + BDD tests, 100% line and branch coverage
uv run python scripts/smoke_stdio.py   # live: all cars and cars up to EUR 35,000, over stdio
uv run python scripts/canary.py        # live: structure check, also weekly in GitHub Actions
```

## License

[MIT](LICENSE). Postcode coordinates: [GeoNames](https://www.geonames.org/) (CC BY 4.0).
