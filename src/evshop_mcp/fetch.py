"""Polite HTTP access: one request at a time, >=1 s apart, cached in memory and on disk.

Everything downloaded here is untrusted data. It is only parsed (JSON or
HTML text), never executed. The disk cache stores the same text; it is read back as text.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import time
from pathlib import Path

import httpx

from . import __version__

BASE_URL = "https://evshop.be"
USER_AGENT = f"evshop-mcp/{__version__} (+https://github.com/gjoris/evshop-mcp)"
MIN_INTERVAL_S = max(1.0, float(os.environ.get("EVSHOP_MIN_INTERVAL_S", "1.2")))
CACHE_TTL_S = float(os.environ.get("EVSHOP_CACHE_TTL_S", "1800"))
# Car pages are ~1.9 MB each and change slowly (reservation status), so they are kept longer.
CAR_TTL_S = max(CACHE_TTL_S, float(os.environ.get("EVSHOP_CAR_TTL_S", "7200")))
# How old a cached page may be when the site fails (network error, 403/429, 5xx).
STALE_MAX_S = float(os.environ.get("EVSHOP_STALE_MAX_S", "86400"))
MAX_BYTES = 10 * 1024 * 1024  # a list or car page is ~1.9 MB
MAX_CACHE_ENTRIES = 500
MAX_REDIRECTS = 5

_DEFAULT = object()


class FetchError(RuntimeError):
    pass


def default_cache_dir() -> Path | None:
    """EVSHOP_CACHE_DIR (empty or "off" disables), else $XDG_CACHE_HOME or ~/.cache, + /evshop-mcp."""
    env = os.environ.get("EVSHOP_CACHE_DIR")
    if env is not None:
        return None if env.strip().lower() in ("", "off", "0", "none") else Path(env).expanduser()
    base = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(base) / "evshop-mcp"


class DiskCache:
    def __init__(self, root: Path) -> None:
        self.root = root

    def _path(self, key: str) -> Path:
        return self.root / (hashlib.sha256(key.encode()).hexdigest() + ".json")

    def get(self, key: str) -> tuple[float, str] | None:
        try:
            data = json.loads(self._path(key).read_text("utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(data, dict) or data.get("key") != key or not isinstance(data.get("text"), str):
            return None
        t = data.get("t")
        return (float(t), data["text"]) if isinstance(t, (int, float)) else None

    def put(self, key: str, text: str, now: float) -> None:
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            path = self._path(key)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"key": key, "t": now, "text": text}), "utf-8")
            tmp.replace(path)
        except OSError:
            pass  # a cache that cannot be written is not an error

    def prune(self, max_age_s: float, now: float) -> None:
        for f in self.root.glob("*.json"):  # a missing directory yields nothing
            try:
                if now - f.stat().st_mtime > max_age_s:
                    f.unlink()
            except OSError:
                pass


class Fetcher:
    def __init__(
        self,
        base_url: str = BASE_URL,
        transport: httpx.AsyncBaseTransport | None = None,
        cache_dir: Path | str | None | object = _DEFAULT,
    ) -> None:
        self.base_url = base_url
        self._transport = transport
        self._client: httpx.AsyncClient | None = None
        self._lock = asyncio.Lock()
        self._last = 0.0
        self._cache: dict[str, tuple[float, str]] = {}
        root = default_cache_dir() if cache_dir is _DEFAULT else cache_dir
        self.disk = DiskCache(Path(root)) if root else None  # type: ignore[arg-type]
        if self.disk:
            self.disk.prune(STALE_MAX_S, time.time())

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                headers={"User-Agent": USER_AGENT, "Accept-Language": "nl-BE,nl;q=0.9"},
                timeout=httpx.Timeout(60.0, connect=15.0),
                follow_redirects=False,  # redirects are followed by hand, only within the site
                transport=self._transport,
            )
        return self._client

    def _lookup(self, key: str) -> tuple[float, str] | None:
        hit = self._cache.get(key)
        if hit is None and self.disk:
            hit = self.disk.get(key)
            if hit:
                self._remember(key, hit)
        return hit

    def _fresh(self, key: str, ttl: float | None = None) -> str | None:
        hit = self._lookup(key)
        if hit and time.time() - hit[0] < (CACHE_TTL_S if ttl is None else ttl):
            return hit[1]
        return None

    def _remember(self, key: str, hit: tuple[float, str]) -> None:
        if key not in self._cache and len(self._cache) >= MAX_CACHE_ENTRIES:
            self._cache.pop(next(iter(self._cache)))
        self._cache[key] = hit

    async def get_text(self, path: str, params: dict[str, str] | None = None, ttl: float | None = None) -> str:
        # An empty params dict would drop a query already in the path ("/?p=123").
        url = httpx.URL(path, params=params) if params else httpx.URL(path)
        key = str(url)
        if (hit := self._fresh(key, ttl)) is not None:
            return hit
        async with self._lock:
            if (hit := self._fresh(key, ttl)) is not None:
                return hit
            try:
                text = await self._download(url, key)
            except FetchError as e:
                stale = None if str(e).startswith("not found") else self._lookup(key)
                if stale and time.time() - stale[0] < STALE_MAX_S:
                    return stale[1]
                raise
            now = time.time()
            self._remember(key, (now, text))
            if self.disk:
                self.disk.put(key, text, now)
            return text

    async def _download(self, url: httpx.URL, key: str) -> str:
        wait = MIN_INTERVAL_S - (time.monotonic() - self._last)
        if wait > 0:
            await asyncio.sleep(wait)
        site = httpx.URL(self.base_url)
        try:
            for _ in range(MAX_REDIRECTS + 1):
                status, location, body = await self._get_once(url, key)
                if status not in (301, 302, 303, 307, 308) or not location:
                    break
                nxt = site.join(url).join(location)
                if nxt.scheme != site.scheme or nxt.host != site.host:
                    raise FetchError(f"refused redirect for {key} to another site: {nxt.host or location}")
                url = nxt
            else:
                raise FetchError(f"too many redirects for {key}")
        finally:
            self._last = time.monotonic()
        if status == 404:
            raise FetchError(f"not found: {key}")
        if status in (403, 429):
            raise FetchError(f"HTTP {status} for {key}: the site is rate-limiting or blocking; wait before retrying")
        if status != 200:
            raise FetchError(f"HTTP {status} for {key}")
        return body

    async def _get_once(self, url: httpx.URL, key: str) -> tuple[int, str | None, str]:
        """One request; the body is read in chunks and abandoned past MAX_BYTES."""
        try:
            async with self._get_client().stream("GET", url) as resp:
                data = bytearray()
                async for chunk in resp.aiter_bytes():
                    data += chunk
                    if len(data) > MAX_BYTES:
                        raise FetchError(f"response too large for {key}")
                return resp.status_code, resp.headers.get("location"), data.decode(resp.encoding or "utf-8", "replace")
        except httpx.HTTPError as e:
            raise FetchError(f"network error for {key}: {e}") from None
