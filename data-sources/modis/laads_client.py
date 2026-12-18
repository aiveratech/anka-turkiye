"""Bounded NASA LAADS API-V2 discovery and download client for MOD35_L2."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import time
from datetime import date
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen


BASE_URL = "https://ladsweb.modaps.eosdis.nasa.gov/api/v2"
PRODUCT = "MOD35_L2"
COLLECTION = "61"
TURKEY_BBOX = "[BBOX]W25 N43 E45 S35"
USER_AGENT = "ANKA-MODIS-ingestor/0.1"


class LaadsError(RuntimeError):
    """Raised for LAADS discovery or download failures."""


def _is_lads_url(url: str, path_prefix: str) -> bool:
    """Accept only HTTPS URLs on the exact LAADS host and expected API path."""
    try:
        parsed = urlsplit(url)
        return (
            parsed.scheme == "https"
            and parsed.hostname == "ladsweb.modaps.eosdis.nasa.gov"
            and parsed.port in (None, 443)
            and parsed.path.startswith(path_prefix)
        )
    except ValueError:
        return False


def _request(url: str, token: str | None = None, timeout: int = 60):
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json",
        "X-Requested-With": "XMLHttpRequest",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = Request(url, headers=headers)
    try:
        return urlopen(request, timeout=timeout)
    except HTTPError as exc:
        if exc.code in (401, 403):
            raise LaadsError("LAADS authorization failed; check ANKA_LAADS_TOKEN") from exc
        raise LaadsError(f"LAADS returned HTTP {exc.code}") from exc
    except (URLError, TimeoutError) as exc:
        raise LaadsError(f"LAADS request failed: {exc}") from exc


def discover_granules(
    start_date: str,
    end_date: str,
    *,
    token: str | None = None,
    max_results: int = 20,
    bbox: str = TURKEY_BBOX,
) -> list[dict]:
    """Discover MOD35_L2 granules intersecting a bounded AOI and UTC date range."""
    try:
        start = date.fromisoformat(start_date)
        end = date.fromisoformat(end_date)
    except ValueError as exc:
        raise LaadsError("Dates must use YYYY-MM-DD format") from exc
    if end < start:
        raise LaadsError("end_date must not precede start_date")
    if not 1 <= max_results <= 100:
        raise LaadsError("max_results must be between 1 and 100")
    if not bbox.startswith(("[BBOX]", "[WKT]", "[POLY]", "[AA]")):
        raise LaadsError("Unsupported LAADS region expression")

    params = urlencode({
        "products": PRODUCT,
        "collections": COLLECTION,
        "temporalRanges": f"{start.isoformat()}..{end.isoformat()}",
        "regions": bbox,
        "fields": "name,downloadsLink,size,md5sum,mtime,start,status,collections,products",
        "page": 1,
    })
    url = f"{BASE_URL}/content/details?{params}"
    results: list[dict] = []
    seen: set[str] = set()
    while url and len(results) < max_results:
        with _request(url, token) as response:
            payload = json.loads(response.read().decode("utf-8"))
        if not isinstance(payload, dict) or not isinstance(payload.get("content"), list):
            raise LaadsError("Unexpected LAADS details response")
        for item in payload["content"]:
            if not isinstance(item, dict):
                continue
            name = item.get("name", "")
            if not isinstance(name, str) or not re.fullmatch(
                r"MOD35_L2\.A\d{7}\.\d{4}\.061\.[A-Za-z0-9]+\.hdf", name
            ):
                continue
            if name in seen:
                continue
            seen.add(name)
            link = item.get("downloadsLink")
            if not isinstance(link, str) or not _is_lads_url(
                link, "/api/v2/content/archives/"
            ):
                raise LaadsError("LAADS returned an unexpected download URL")
            results.append({
                "name": name,
                "url": link,
                "size": item.get("size"),
                "md5": item.get("md5sum"),
                "acquired_at_utc": item.get("start"),
                "status": item.get("status"),
                "collection": COLLECTION,
                "product": PRODUCT,
                "provider": "NASA LAADS DAAC",
            })
            if len(results) >= max_results:
                break
        next_link = payload.get("nextPageLink")
        if isinstance(next_link, str) and len(results) < max_results:
            if not _is_lads_url(next_link, "/api/v2/content/details"):
                raise LaadsError("LAADS returned an unexpected pagination URL")
            url = next_link
        else:
            url = None
    return results


def download_granule(
    granule: dict,
    destination: str | Path,
    *,
    token: str,
    max_bytes: int = 1_000_000_000,
    retries: int = 2,
) -> Path:
    """Download one discovered HDF4 granule and verify its advertised MD5 when present."""
    if not token:
        raise LaadsError("ANKA_LAADS_TOKEN is required for downloads")
    name = granule.get("name")
    url = granule.get("url")
    if not isinstance(name, str) or not re.fullmatch(
        r"MOD35_L2\.A\d{7}\.\d{4}\.061\.[A-Za-z0-9]+\.hdf", name
    ):
        raise LaadsError("Invalid MOD35_L2 granule name")
    if not isinstance(url, str) or not _is_lads_url(
        url, "/api/v2/content/archives/"
    ):
        raise LaadsError("Invalid LAADS archive URL")
    expected_size = granule.get("size")
    if expected_size is not None:
        try:
            expected_size = int(expected_size)
        except (TypeError, ValueError) as exc:
            raise LaadsError("Invalid granule size in LAADS metadata") from exc
        if expected_size <= 0 or expected_size > max_bytes:
            raise LaadsError("Granule size exceeds configured download limit")
    target_dir = Path(destination)
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / name
    temporary = target.with_suffix(target.suffix + ".part")
    last_error: Exception | None = None
    for attempt in range(retries + 1):
        try:
            with _request(url, token, timeout=180) as response, temporary.open("wb") as output:
                digest = hashlib.md5()
                total = 0
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > max_bytes:
                        raise LaadsError("Download exceeded configured byte limit")
                    output.write(chunk)
                    digest.update(chunk)
            if expected_size is not None and total != expected_size:
                raise LaadsError("Downloaded size does not match LAADS metadata")
            expected_md5 = granule.get("md5")
            if expected_md5 and digest.hexdigest().lower() != str(expected_md5).lower():
                raise LaadsError("Downloaded MD5 does not match LAADS metadata")
            temporary.replace(target)
            return target
        except Exception as exc:
            last_error = exc
            temporary.unlink(missing_ok=True)
            if attempt < retries:
                time.sleep(min(2 ** attempt, 4))
    if isinstance(last_error, LaadsError):
        raise last_error
    raise LaadsError(f"Granule download failed: {last_error}") from last_error


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Discover and optionally download bounded MOD35_L2 granules from NASA LAADS.")
    parser.add_argument("--start", required=True, help="UTC start date YYYY-MM-DD")
    parser.add_argument("--end", required=True, help="UTC end date YYYY-MM-DD")
    parser.add_argument("--output-dir", default="data/modis/raw")
    parser.add_argument("--max-results", type=int, default=10)
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args(argv)
    token = os.getenv("ANKA_LAADS_TOKEN")
    try:
        granules = discover_granules(args.start, args.end, token=token, max_results=args.max_results)
        if args.download:
            if not token:
                raise LaadsError("Set ANKA_LAADS_TOKEN before downloading")
            for granule in granules:
                granule["local_file"] = str(download_granule(granule, args.output_dir, token=token))
        print(json.dumps({"count": len(granules), "granules": granules}, ensure_ascii=False, indent=2))
        return 0
    except (LaadsError, OSError, ValueError) as exc:
        print(f"ANKA LAADS error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
