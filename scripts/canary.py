"""Live structure check over stdio, independent of which cars are in stock.

Checks: tools/list, the whole stock over several list pages, the WordPress API ids,
a price filter, a brand filter and get_car (specs, options, status, battery).
Exit code 1 with a reason on the first failure.
"""

import asyncio
import json
import sys

from mcp import Client
from mcp.client.stdio import StdioServerParameters


def check(cond: bool, msg: str) -> None:
    print(("ok   " if cond else "FAIL ") + msg)
    if not cond:
        sys.exit(1)


async def call(client: Client, tool: str, args: dict) -> dict:
    res = await client.call_tool(tool, args)
    check(not res.is_error, f"{tool}({args}) returned no error")
    return json.loads(res.content[0].text)


def share(cars: list[dict], key: str) -> float:
    return sum(1 for c in cars if c.get(key) is not None) / max(1, len(cars))


async def main() -> None:
    params = StdioServerParameters(command="uv", args=["run", "--quiet", "evshop-mcp"])
    async with Client(params, read_timeout_seconds=300) as client:
        names = {t.name for t in (await client.list_tools()).tools}
        check({"search_cars", "get_car"} <= names, f"tools/list has search_cars and get_car ({sorted(names)})")

        every = await call(client, "search_cars", {"limit": 200})
        cars = every["cars"]
        check(every["count"] >= 10, f"stock is plausible ({every['count']} cars)")
        check(every["list_pages_fetched"] >= 2, "pagination reads more than one list page")
        check(all(c["url"] and c["title"] for c in cars), "every card has a url and a title")
        for key, need in (("id", 0.9), ("brand", 0.9), ("price_eur", 0.8), ("battery_kwh", 0.8), ("km", 0.8)):
            check(share(cars, key) >= need, f"{key} found for >= {need:.0%} of cars ({share(cars, key):.0%})")

        cheap = await call(client, "search_cars", {"price_max": 35000, "limit": 200})
        check(0 < cheap["count"] < every["count"], f"price filter narrows the stock ({cheap['count']})")
        check(all(c["price_eur"] <= 35000 for c in cheap["cars"]), "price filter applied")

        brand = cars[0]["brand"]
        b = await call(client, "search_cars", {"brand": brand})
        check(b["count"] > 0 and all(c["brand"] == brand for c in b["cars"]), f"brand filter for {brand!r}")

        d = await call(client, "get_car", {"car": str(cheap["cars"][0]["id"])})
        check(d["id"] == cheap["cars"][0]["id"] and d["title"], "get_car returns the same car")
        check(len(d["specs"]) >= 8 and len(d["options"]) >= 5, f"specs ({len(d['specs'])}) and options ({len(d['options'])})")
        check(bool(d["status"]["labels"]), f"status labels present ({d['status']['labels']})")
        check(d["battery"]["capacity_kwh"] is not None and d["price_eur"], "battery capacity and price present")
        check(set(d["equipment_flags"]) == {"heat_pump", "tow_hitch", "camera_360"}, "equipment flags present")


asyncio.run(main())
