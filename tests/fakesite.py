"""A fake evshop.be for behaviour tests, serving saved pages from tests/fixtures.

List pages: "/elektrische-wagen-kopen/" is the saved first page (next: page 2) and
"/elektrische-wagen-kopen/page/2/" is the saved last page. With a price filter the
first page is the saved "max_price_incl=35000" page, whose next page is the same saved
last page (with dearer cars, so the server must re-check the filter itself).
"""

from __future__ import annotations

import json
from pathlib import Path

from evshop_mcp import parse
from evshop_mcp.fetch import FetchError

FIX = Path(__file__).parent / "fixtures"

DETAILS = {
    "polestar-2-standard-range": "detail_polestar2.html",
    "byd-han": "detail_byd_han.html",
    "audi-a6-e-tron-avant-beschikbaar-half-december": "detail_audi_a6.html",
    "audi-q6-e-tron-quattro-beschikbaar-half-december-2026": "detail_audi_q6.html",
    "bmw-i4-edrive40": "detail_bmw_i4.html",
}
IDS = {"20035": "polestar-2-standard-range", "9119": "byd-han", "19852": "audi-a6-e-tron-avant-beschikbaar-half-december",
       "19646": "audi-q6-e-tron-quattro-beschikbaar-half-december-2026", "19324": "bmw-i4-edrive40"}


def fixture(name: str) -> str:
    return (FIX / name).read_text("utf-8")


class FakeSite:
    def __init__(self) -> None:
        self.requests: list[tuple[str, dict[str, str]]] = []
        self.fail_with: str | None = None
        self.fail_on: str | None = None  # only fail for paths containing this
        self.products: list[dict] = json.loads(fixture("wp_products.json"))
        self.api_pages: list[list[dict]] | None = None  # override API paging
        self.edits: list[tuple[str, str]] = []  # text replacements applied to every page

    def detail_requests(self) -> int:
        return sum(1 for p, _ in self.requests if p.startswith("/product/") or p.startswith("/?p="))

    async def get_text(self, path: str, params: dict[str, str] | None = None, ttl: float | None = None) -> str:
        text = await self._serve(path, params)
        for old, new in self.edits:
            text = text.replace(old, new)
        return text

    async def _serve(self, path: str, params: dict[str, str] | None = None) -> str:
        params = dict(params or {})
        self.requests.append((path, params))
        if self.fail_with and (self.fail_on is None or self.fail_on in path):
            raise FetchError(self.fail_with)
        if path == parse.LIST_PATH:
            return fixture("list_max35000.html" if params else "list_page1.html")
        if path == parse.LIST_PATH + "page/2/":
            return fixture("list_page6.html")
        if path == parse.BRANDS_API:
            return fixture("wp_brands.json")
        if path == parse.PRODUCTS_API:
            if self.api_pages is not None:
                n = int(params.get("page", "1"))
                if n > len(self.api_pages):
                    raise FetchError(f"HTTP 400 for {path}")
                return json.dumps(self.api_pages[n - 1])
            return json.dumps(self.products)
        slug = path.removeprefix("/product/").strip("/") if path.startswith("/product/") else None
        if path.startswith("/?p="):
            slug = IDS.get(path[4:])
        if slug in DETAILS:
            return fixture(DETAILS[slug])
        if slug:
            return "<html><body>not a car</body></html>"
        raise FetchError(f"not found: {path}")
