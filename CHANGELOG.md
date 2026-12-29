# Changelog

All notable changes are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [1.0.1] - 2026-12-29

### Changed

- GitHub Actions are pinned to commit SHAs, checkout runs without persisted credentials, and the
  release workflow is split into a read-only build job and a publish job (#24).

## [1.0.0] - 2026-12-28

First stable release.

### Fixed

- Redirects are followed only within evshop.be, and bodies are read in chunks up to the size
  limit (#13).
- An equipment flag is negated only by "geen …"/"zonder …" right before the item or ": nee" right
  after it, not by a negation elsewhere on the line (#14).
- A battery warranty line ("8 jaar garantie op 70% SoH") is no longer read as the state of health
  (#15).
- Brand and model filters ignore accents, so `Citroen` finds `Citroën` and `Škoda` finds `Skoda`
  (#16).
- km with a space, comma or dot as thousands separator ("56 000 km") is read correctly (#17).

### Added

- `search_cars`: brand, model, price, year, km, battery kWh and postcode + radius filters over the
  EV Shop stock, with straight-line distance to the showroom. Price filters are applied by the site
  and checked again locally.
- `get_car`: specifications, options, tri-state flags for heat pump, tow hitch and 360° camera with
  evidence, battery capacity and state of health, warranty, reservation status and contact.
- Polite fetcher (≥1 s, memory and disk cache, stale copy when the site fails).
- `battery_kwh_note` / `battery.capacity_note` when the listed capacity is really the state of
  health in % (#1).
- `price_on_request` when the site shows € 0 instead of a price (#2).
- `representative_listing` in `search_cars` for listings that show a model to order, not one car
  in stock (#3).
- Car pages are cached for 2 hours (`EVSHOP_CAR_TTL_S`), list pages for 30 minutes (#4).
- Weekly live canary that opens an issue when the site's structure changes (#5).
- README: data limits (battery report, year, status, range, distance) and how the server relates
  to `robots.txt` (#6).
- CI tests with a 100% line and branch coverage gate, BDD scenarios and a tag-driven release workflow.

[Unreleased]: https://github.com/gjoris/evshop-mcp/compare/v1.0.1...HEAD
[1.0.1]: https://github.com/gjoris/evshop-mcp/compare/v1.0.0...v1.0.1
[1.0.0]: https://github.com/gjoris/evshop-mcp/releases/tag/v1.0.0
