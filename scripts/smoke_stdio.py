"""Live smoke test over stdio: tools/list, all cars, cars up to EUR 35,000 near Mechelen (2800), one get_car."""

import asyncio
import json
import sys
import time

from mcp import Client
from mcp.client.stdio import StdioServerParameters


async def main() -> None:
    params = StdioServerParameters(command="uv", args=["run", "--quiet", "evshop-mcp"])
    async with Client(params, read_timeout_seconds=300) as client:
        tools = await client.list_tools()
        print("tools:", [t.name for t in tools.tools])

        t0 = time.time()
        res = await client.call_tool("search_cars", {"limit": 200})
        every = json.loads(res.content[0].text)
        print(f"all cars: {every['count']} ({every['list_pages_fetched']} list pages, {time.time() - t0:.1f}s)")

        t0 = time.time()
        res = await client.call_tool("search_cars", {"price_max": 35000, "postcode": "2800", "radius_km": 50,
                                                      "include_details": True, "limit": 200})
        cheap = json.loads(res.content[0].text)
        print(f"<= EUR 35,000 within 50 km of 2800: {cheap['count']} cars, showroom {cheap['distance_km']} km away "
              f"({cheap['car_pages_fetched']} car pages, {time.time() - t0:.1f}s)")
        for c in cheap["cars"]:
            soh = f"{c['battery_soh_pct']}%" if c["battery_soh_pct"] else "-"
            st = "reserved" if c["status"]["reserved"] else ("available" if c["status"]["available"] else "?")
            print(f"  {c['id']:>6}  EUR {c['price_eur']:>6}  {c['year'] or '----'}  {c['km']:>7} km  "
                  f"{c['battery_kwh']:>5} kWh  SoH {soh:>5}  {st:9}  {c['title'][:45]}")
        if not cheap["cars"] or any(c["price_eur"] > 35000 for c in cheap["cars"]):
            sys.exit(1)

        first = cheap["cars"][0]
        res = await client.call_tool("get_car", {"car": str(first["id"])})
        d = json.loads(res.content[0].text)
        print("get_car:", {k: d[k] for k in ("id", "title", "price_eur", "year", "km", "range_km")})
        print("  battery:", d["battery"]["capacity_kwh"], "kWh, SoH", d["battery"]["soh_pct"])
        print("  flags:", {k: v["value"] for k, v in d["equipment_flags"].items()}, "status:", d["status"]["labels"])
        print("  warranty:", d["warranty"])


asyncio.run(main())
