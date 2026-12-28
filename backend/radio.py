from __future__ import annotations

import logging
from typing import Any

import httpx

log = logging.getLogger("purestream.radio")

RADIO_BROWSER_MIRRORS = (
    "https://de1.api.radio-browser.info",
    "https://at1.api.radio-browser.info",
    "https://nl1.api.radio-browser.info",
)


class RadioService:
    """Async Radio Browser directory client with mirror fallback."""

    def __init__(self) -> None:
        self._http = httpx.AsyncClient(
            timeout=8.0,
            follow_redirects=True,
            headers={"User-Agent": "PureStream/1.0"},
        )

    async def close(self) -> None:
        await self._http.aclose()

    async def _query_mirrors(self, params: dict[str, str]) -> tuple[list[dict[str, Any]], str]:
        last_exc: Exception | None = None
        for base in RADIO_BROWSER_MIRRORS:
            url = f"{base}/json/stations/search"
            try:
                resp = await self._http.get(url, params=params)
                resp.raise_for_status()
                data = resp.json()
                if isinstance(data, list):
                    return data, base
                raise ValueError(f"Unexpected response payload from {base}")
            except Exception as exc:
                last_exc = exc
                log.debug("Radio Browser mirror %s failed: %s", base, exc)
        assert last_exc is not None
        raise last_exc

    @staticmethod
    def _normalize_station(item: dict[str, Any]) -> dict[str, Any] | None:
        url = str(item.get("url_resolved") or item.get("url") or "").strip()
        if not url.startswith(("http://", "https://")):
            return None
        raw_tags = str(item.get("tags") or "")
        tags_list = [t.strip() for t in raw_tags.split(",") if t.strip()][:5]
        codec = str(item.get("codec") or "").strip().upper()
        try:
            bitrate = int(item.get("bitrate") or 0)
        except Exception:
            bitrate = 0
        try:
            votes = int(item.get("votes") or 0)
        except Exception:
            votes = 0
        try:
            clickcount = int(item.get("clickcount") or 0)
        except Exception:
            clickcount = 0
        return {
            "stationuuid": str(item.get("stationuuid") or "").strip(),
            "name": str(item.get("name") or "").strip() or url,
            "url": url,
            "favicon": str(item.get("favicon") or "").strip(),
            "country": str(item.get("country") or "").strip(),
            "countrycode": str(item.get("countrycode") or "").strip().upper(),
            "tags": ", ".join(tags_list),
            "codec": codec,
            "bitrate": bitrate,
            "homepage": str(item.get("homepage") or "").strip(),
            "votes": votes,
            "clickcount": clickcount,
        }

    async def search_stations(
        self,
        q: str = "",
        country: str = "",
        tag: str = "",
        codec: str = "",
        min_bitrate: int = 0,
        preset: str = "",
        limit: int = 30,
    ) -> dict[str, Any]:
        safe_limit = max(1, min(60, int(limit or 30)))
        params: dict[str, str] = {
            "hidebroken": "true",
            "order": "clickcount",
            "reverse": "true",
            "limit": str(safe_limit),
        }

        preset_clean = preset.strip().lower()
        country_clean = country.strip().upper()
        tag_clean = tag.strip().lower()
        codec_clean = codec.strip().upper()
        q_clean = q.strip()

        if preset_clean == "hu" and not country_clean:
            country_clean = "HU"
        elif preset_clean == "flac" and not codec_clean:
            codec_clean = "FLAC"

        if q_clean:
            params["name"] = q_clean
        if country_clean:
            params["countrycode"] = country_clean
        if tag_clean:
            params["tag"] = tag_clean
        if codec_clean:
            params["codec"] = codec_clean
        if min_bitrate and int(min_bitrate) > 0:
            params["bitrateMin"] = str(int(min_bitrate))

        try:
            raw_list, mirror = await self._query_mirrors(params)
            if not raw_list and q_clean and not tag_clean:
                tag_params = {k: v for k, v in params.items() if k != "name"}
                tag_params["tag"] = q_clean.lower()
                raw_list, mirror = await self._query_mirrors(tag_params)
        except Exception as exc:
            log.warning("All Radio Browser mirrors failed: %s", exc)
            return {
                "stations": [],
                "total": 0,
                "mirror": "",
                "error": "A Radio Browser szerver jelenleg nem elérhető.",
            }

        seen_urls: set[str] = set()
        stations: list[dict[str, Any]] = []
        for item in raw_list:
            if not isinstance(item, dict):
                continue
            norm = self._normalize_station(item)
            if not norm:
                continue
            key = norm["url"].lower()
            if key in seen_urls:
                continue
            seen_urls.add(key)
            stations.append(norm)
            if len(stations) >= safe_limit:
                break

        return {
            "stations": stations,
            "total": len(stations),
            "mirror": mirror,
            "error": "",
        }
