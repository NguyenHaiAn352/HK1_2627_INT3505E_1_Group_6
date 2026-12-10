"""Compatibility adapter for the Shopee extension recommendation endpoint."""

from __future__ import annotations

from decimal import Decimal
from typing import Any
from urllib.parse import urlsplit

from api.ml.recommender import VoucherRecommender


class ExtensionMatchService:
    def __init__(self, recommender: VoucherRecommender | None = None) -> None:
        self.recommender = recommender or VoucherRecommender()

    def match_vouchers(
        self,
        *,
        url: str,
        page_type: str,
        product_title: str | None,
        shop_name: str | None,
        cart_total: int | float | Decimal,
        query: str | None = None,
    ) -> dict[str, Any]:
        if not isinstance(url, str):
            raise ValueError("url must be an HTTP(S) URL on shopee.vn.")
        try:
            parsed_url = urlsplit(url)
        except ValueError as exc:
            raise ValueError("url must be a valid HTTP(S) URL on shopee.vn.") from exc
        hostname = (parsed_url.hostname or "").casefold()
        if (
            parsed_url.scheme.casefold() not in {"http", "https"}
            or not hostname
            or (hostname != "shopee.vn" and not hostname.endswith(".shopee.vn"))
        ):
            raise ValueError("url must be an HTTP(S) URL on shopee.vn.")

        return self.recommender.recommend(
            product_title=product_title,
            shop_name=shop_name,
            cart_total=cart_total,
            query=query,
            page_type=page_type,
            platform_slug="shopee",
        )

    def rebuild_index(self) -> int:
        return self.recommender.rebuild_index()
