"""Opt-in Crossref public metadata poll. No publisher link is followed."""

import argparse
import json
import os
import ssl
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx

from infrastructure.discovery import SOURCE, compare, freeze, from_crossref, snapshot


def _page(client, cursor, size):
    with client.stream("GET", SOURCE, params={"cursor": cursor, "rows": size}) as response:
        response.raise_for_status()
        if response.headers.get("content-type", "").split(";")[0] != "application/json":
            raise ValueError("Expected a JSON metadata response")
        body = bytearray()
        for data in response.iter_bytes(chunk_size=65536):
            if len(body) + len(data) > 8 * 1024**2:
                raise ValueError("Metadata page too large")
            body.extend(data)
    data = json.loads(body)
    if data["status"] != "ok":
        raise ValueError("Metadata query failed")
    page = data["message"]
    return page["total-results"], [from_crossref(i) for i in page["items"]], page.get("next-cursor")


def refresh(client, directory, *, size=250, page_limit=100, delay=2):
    if not 1 <= size <= 250 or not 1 <= page_limit <= 1000 or directory.exists():
        raise ValueError("Use a new output directory and bounded page sizes")
    cursor, expected = "*", None
    rows = []
    for index in range(page_limit):
        if index:
            time.sleep(delay)
        total, batch, cursor = _page(client, cursor, size)
        if expected is None:
            expected = total
        if type(total) is not int or total < 1 or total != expected or len(batch) > size:
            raise ValueError("Unstable catalogue. Keep the prior snapshot and retry later.")
        rows.extend(batch)
        if len(rows) == expected:
            return freeze(directory, rows, expected=total, observed=datetime.now(UTC).date().isoformat())
        if len(batch) < size or type(cursor) is not str or not 0 < len(cursor) < 8192:
            raise ValueError("Incomplete metadata response")
    raise ValueError("Metadata page budget exceeded")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--previous", type=Path, required=True)
    parser.add_argument("--allow-crossref-metadata", action="store_true", required=True)
    parser.add_argument("--use-system-network", action="store_true", help="Use configured proxy and trust roots")
    args = parser.parse_args()
    old = snapshot(args.previous)[1]
    network = {}
    if args.use_system_network:
        network = {"verify": ssl.create_default_context(),
                   "proxy": os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")}
    with httpx.Client(follow_redirects=False, trust_env=False, timeout=60, **network,
                      headers={"User-Agent": "NROKS-metadata/1 (https://github.com/aliakgoz/IAEA_concept_space)",
                               "Accept-Encoding": "identity"}) as client:
        info = refresh(client, args.output)
    print(json.dumps(dict(**info, changes=compare(old, snapshot(args.output)[1])), indent=2))


if __name__ == "__main__":
    main()
