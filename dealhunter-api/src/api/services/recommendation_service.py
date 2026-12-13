"""Application-facing validation and adapter for voucher recommendations."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from api.ml.recommender import VoucherRecommender


class RecommendationService:
    def __init__(self, recommender: VoucherRecommender | None = None) -> None:
        self.recommender = recommender or VoucherRecommender()

    def recommend(
        self,
        *,
        product_title: str | None = None,
        shop_name: str | None = None,
        cart_total: int | float | Decimal = 0,
        query: str | None = None,
        page_type: str = "OTHER",
        platform_slug: str | None = None,
        limit: int = 10,
        offset: int = 0,
    ) -> dict[str, Any]:
        return self.recommender.recommend(
            product_title=product_title,
            shop_name=shop_name,
            cart_total=cart_total,
            query=query,
            page_type=page_type,
            platform_slug=platform_slug,
            limit=limit,
            offset=offset,
        )

    def rebuild_index(self) -> int:
        return self.recommender.rebuild_index()
