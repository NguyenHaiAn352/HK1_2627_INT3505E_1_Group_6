"""Generate the initial DealHunter v2 API specification."""

from copy import deepcopy
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "openapi" / "openapi.yaml"
TARGET = ROOT / "openapi" / "openapi_v2.yaml"


def main():
    v1 = yaml.safe_load(
        SOURCE.read_text(encoding="utf-8")
    )

    operation = deepcopy(
        v1["paths"]["/vouchers"]["get"]
    )

    operation["operationId"] = (
        "api.controllers.vouchers_v2.list_vouchers"
    )

    operation["summary"] = (
        "Search vouchers using cursor pagination"
    )

    operation["description"] = (
        "Keyset pagination ordered by "
        "created_at DESC, id DESC. "
        "Reuse next_cursor with the same filters."
    )

    excluded = {
        "page",
        "page_size",
        "sort_by",
        "sort_order",
    }

    operation["parameters"] = [
        parameter
        for parameter in operation["parameters"]
        if parameter.get("name") not in excluded
    ]

    operation["parameters"].extend([
        {
            "name": "cursor",
            "in": "query",
            "required": False,
            "schema": {
                "type": "string",
                "minLength": 1,
                "maxLength": 4096,
            },
            "description": (
                "Signed cursor from the previous response."
            ),
        },
        {
            "name": "limit",
            "in": "query",
            "required": False,
            "schema": {
                "type": "integer",
                "minimum": 1,
                "maximum": 100,
                "default": 20,
            },
        },
    ])

    operation["responses"]["200"] = {
        "description": "Voucher cursor page.",
        "content": {
            "application/json": {
                "schema": {
                    "$ref": (
                        "#/components/schemas/"
                        "VoucherCursorEnvelope"
                    )
                }
            }
        },
    }

    operation["responses"]["429"] = {
        "description": "Rate limit exceeded.",
        "content": {
            "application/json": {
                "schema": {
                    "type": "object"
                }
            },
            "application/problem+json": {
                "schema": {
                    "$ref": (
                        "#/components/schemas/ProblemDetails"
                    )
                }
            },
        },
    }

    schemas = {
        name: deepcopy(
            v1["components"]["schemas"][name]
        )
        for name in (
            "Voucher",
            "ProblemDetails",
        )
    }

    schemas["CursorMeta"] = {
        "type": "object",
        "required": [
            "timestamp",
            "limit",
            "has_more",
            "next_cursor",
        ],
        "properties": {
            "timestamp": {
                "type": "string",
                "format": "date-time",
            },
            "limit": {
                "type": "integer",
                "minimum": 1,
                "maximum": 100,
            },
            "has_more": {
                "type": "boolean",
            },
            "next_cursor": {
                "type": "string",
                "nullable": True,
            },
        },
        "additionalProperties": False,
    }

    schemas["VoucherCursorEnvelope"] = {
        "type": "object",
        "required": [
            "success",
            "data",
            "error",
            "meta",
        ],
        "properties": {
            "success": {
                "type": "boolean",
                "enum": [True],
            },
            "data": {
                "type": "array",
                "items": {
                    "$ref": (
                        "#/components/schemas/Voucher"
                    )
                },
            },
            "error": {
                "type": "object",
                "nullable": True,
            },
            "meta": {
                "$ref": (
                    "#/components/schemas/CursorMeta"
                )
            },
        },
        "additionalProperties": False,
    }

    responses = {
        name: deepcopy(
            v1["components"]["responses"][name]
        )
        for name in (
            "ApiError",
            "UnprocessableContent",
        )
    }

    v2 = {
        "openapi": "3.0.3",
        "info": {
            "title": "DealHunter API v2",
            "version": "2.0.0",
            "description": (
                "Version 2 voucher search API "
                "with cursor-based pagination."
            ),
        },
        "servers": [
            {"url": "/api/v2"}
        ],
        "tags": [
            {
                "name": "Vouchers",
                "description": "Voucher search.",
            }
        ],
        "paths": {
            "/vouchers": {
                "get": operation
            }
        },
        "components": {
            "schemas": schemas,
            "responses": responses,
        },
    }

    if TARGET.exists():
        raise FileExistsError(
            f"Refusing to overwrite {TARGET}"
        )

    TARGET.write_text(
        yaml.safe_dump(
            v2,
            sort_keys=False,
            allow_unicode=True,
        ),
        encoding="utf-8",
    )

    print(f"Generated: {TARGET}")


if __name__ == "__main__":
    main()