"""Verify API v1 and v2 pagination against PostgreSQL."""

import json
from datetime import datetime
from uuid import UUID
from urllib.parse import urlencode
from urllib.request import urlopen


BASE_URL = "http://127.0.0.1:8000"
KEYWORD = "W15CURSORDEMO"
LIMIT = 5
EXPECTED_TOTAL = 12


def request(version, params):
    url = (
        f"{BASE_URL}/api/{version}/vouchers"
        f"?{urlencode(params)}"
    )

    with urlopen(url, timeout=30) as response:
        return json.load(response)


def main():
    print("=== API V1: OFFSET PAGINATION ===")

    v1 = request("v1", {
        "q": KEYWORD,
        "page": 1,
        "page_size": LIMIT,
    })

    total_v1 = v1["meta"]["total"]

    print(json.dumps(v1["meta"], indent=2))

    print("\n=== API V2: CURSOR PAGINATION ===")

    cursor = None
    seen_ids = set()
    seen_codes = set()
    seen_cursors = set()
    positions = []
    page_sizes = []
    page = 1

    while True:
        params = {
            "q": KEYWORD,
            "limit": LIMIT,
        }

        if cursor is not None:
            params["cursor"] = cursor

        result = request("v2", params)

        items = result["data"]
        meta = result["meta"]

        page_sizes.append(len(items))

        print(f"\nPage {page}: {len(items)} vouchers")
        print("-" * 60)

        for item in items:
            voucher_id = item["id"]

            assert voucher_id not in seen_ids, (
                f"Duplicate voucher: {voucher_id}"
            )

            seen_ids.add(voucher_id)
            seen_codes.add(item["code"])

            positions.append((
                datetime.fromisoformat(item["created_at"]),
                UUID(voucher_id),
            ))

            print(
                f"{item['code']} | "
                f"{item['created_at']} | "
                f"{voucher_id[:8]}"
            )

        print(f"has_more: {meta['has_more']}")
        print(
            "next_cursor:",
            "AVAILABLE" if meta["next_cursor"] else "NULL",
        )

        assert len(items) <= LIMIT

        if not meta["has_more"]:
            assert meta["next_cursor"] is None
            break

        cursor = meta["next_cursor"]

        assert cursor
        assert cursor not in seen_cursors

        seen_cursors.add(cursor)
        page += 1

    expected_codes = {
        f"W15CURSORDEMO{i:03d}"
        for i in range(1, EXPECTED_TOTAL + 1)
    }

    assert total_v1 == EXPECTED_TOTAL
    assert len(seen_ids) == EXPECTED_TOTAL
    assert seen_codes == expected_codes
    assert page_sizes == [5, 5, 2]
    assert positions == sorted(positions, reverse=True)

    print("\n" + "=" * 60)
    print("API VERSIONING DEMO RESULT")
    print("=" * 60)

    print(f"V1 total:           {total_v1}")
    print(f"V2 unique records:  {len(seen_ids)}")
    print(f"V2 page sizes:      {page_sizes}")
    print("Pagination:         PASS")
    print("UUID tie-breaker:   PASS")
    print("Duplicate check:    PASS")
    print("Missing records:    PASS")
    print("Cursor termination: PASS")

    print("\nALL DEMO CHECKS PASSED")


if __name__ == "__main__":
    main()