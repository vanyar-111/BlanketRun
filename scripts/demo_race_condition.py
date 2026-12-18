"""Demonstrates DynamoDB conditional-write double-claim prevention against the local API.

Run while `blanket_run.local_server` is listening on http://127.0.0.1:8000.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

API_BASE = os.getenv("BLANKET_RUN_API", "http://127.0.0.1:8000").rstrip("/")
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _request(method: str, path: str, payload: dict | None = None) -> tuple[int, dict]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        f"{API_BASE}{path}",
        data=data,
        headers={"Content-Type": "application/json"},
        method=method,
    )
    try:
        with _OPENER.open(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read().decode("utf-8"))


def main() -> None:
    status, data = _request("GET", "/pickups?status=AVAILABLE")
    pickups = data.get("pickups", [])
    if status != 200 or not pickups:
        print("No AVAILABLE pickups found. Start local_server.py first.")
        return

    target = pickups[0]
    pickup_id = target["pickup_id"]
    print(
        f"Target pickup: {pickup_id} "
        f"({target['centre_name']} -> {target['shelter_name']}, {target['total_units']} items)"
    )

    s1, r1 = _request(
        "POST",
        f"/pickups/{pickup_id}/claim",
        {"volunteer_id": "vol_asha", "volunteer_name": "Asha Verma"},
    )
    print(f"Volunteer 1 (Asha)   -> HTTP {s1}: status={r1.get('pickup', {}).get('status')}")

    s2, r2 = _request(
        "POST",
        f"/pickups/{pickup_id}/claim",
        {"volunteer_id": "vol_bikram", "volunteer_name": "Bikram Patel"},
    )
    print(f"Volunteer 2 (Bikram) -> HTTP {s2}: {r2.get('error')}")


if __name__ == "__main__":
    main()
