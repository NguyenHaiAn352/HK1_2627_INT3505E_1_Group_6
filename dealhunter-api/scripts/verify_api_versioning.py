"""Verify API versioning and cursor validation against local backend."""

import json
from urllib.parse import urlencode
from urllib.request import urlopen
from urllib.error import HTTPError


BASE_URL = "http://127.0.0.1:8000"
PATH = "/api/v2/vouchers"
KEYWORD = "W15CURSORDEMO"


def request(params):
    url = f"{BASE_URL}{PATH}?{urlencode(params)}"

    try:
        with urlopen(url, timeout=30) as response:
            return response.status, json.load(response)

    except HTTPError as exc:
        return exc.code, json.load(exc)


def check(name, actual, expected):
    assert actual == expected, (
        f"{name}: expected {expected}, got {actual}"
    )
    print(f"[PASS] {name}")


def main():
    params = {"q": KEYWORD, "limit": 5}

    status, body = request(params)

    check("First page HTTP status", status, 200)
    check("First page size", len(body["data"]), 5)
    check("First page has_more", body["meta"]["has_more"], True)

    cursor = body["meta"]["next_cursor"]
    assert cursor

    # Invalid cursor
    status, body = request({
        **params,
        "cursor": "invalid",
    })
    check("Invalid cursor", status, 400)

    # Tampered cursor signature
    payload, signature = cursor.rsplit(".", 1)
    modified = "A" if signature[0] != "A" else "B"
    tampered = f"{payload}.{modified}{signature[1:]}"

    status, body = request({
        **params,
        "cursor": tampered,
    })
    check("Tampered cursor", status, 400)

    # Cursor used with different filters
    status, body = request({
        **params,
        "cursor": cursor,
        "status": "ALL",
    })
    check("Cursor filter mismatch", status, 400)

    # Legacy v1 parameters
    status, body = request({
        "page": 1,
        "page_size": 5,
    })
    check("Legacy pagination parameters", status, 422)

    # Invalid limit
    status, body = request({"limit": 101})
    check("Limit above maximum", status, 400)

    status, body = request({"limit": 0})
    check("Limit below minimum", status, 400)

    # Empty result
    status, body = request({
        "q": "W15_NO_MATCH_987654321",
        "limit": 5,
    })

    check("Empty result HTTP status", status, 200)
    check("Empty result size", len(body["data"]), 0)
    check("Empty result has_more", body["meta"]["has_more"], False)
    check("Empty result next_cursor", body["meta"]["next_cursor"], None)

    print("\nALL API VALIDATION CHECKS PASSED")


if __name__ == "__main__":
    main()