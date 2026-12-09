"""Voucher matching for the Shopee browser extension."""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import select

from api.extensions import db
from api.models import Platform, Voucher

_CENT = Decimal("0.01")
_MAX_CART_TOTAL = Decimal("9999999999.99")
_MAX_BUY_MORE_RATIO = Decimal("1.30")
_SHOP_NAME_STOPWORDS = {"official", "store", "shop", "mall", "flagship"}


class ExtensionMatchService:
    def match_vouchers(
        self,
        *,
        url: str,
        page_type: str,
        product_title: str | None,
        shop_name: str | None,
        cart_total: int | float | Decimal,
    ) -> dict[str, Any]:
        if not isinstance(url, str):
            raise ValueError("url must be an HTTP(S) URL on shopee.vn.")
        if not isinstance(page_type, str):
            raise ValueError("page_type must be PRODUCT, CART, CHECKOUT, or OTHER.")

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

        if page_type not in {"PRODUCT", "CART", "CHECKOUT", "OTHER"}:
            raise ValueError("page_type must be PRODUCT, CART, CHECKOUT, or OTHER.")

        if product_title is not None and not isinstance(product_title, str):
            raise ValueError("product_title must be a string or null.")
        if shop_name is not None and not isinstance(shop_name, str):
            raise ValueError("shop_name must be a string or null.")

        try:
            total = Decimal(str(cart_total))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise ValueError("cart_total must be a finite non-negative number.") from exc
        if not total.is_finite() or total < 0 or total > _MAX_CART_TOTAL:
            raise ValueError("cart_total must be a finite non-negative number.")
        try:
            total = total.quantize(_CENT, rounding=ROUND_HALF_UP)
        except InvalidOperation as exc:
            raise ValueError("cart_total exceeds the supported precision.") from exc

        product_tokens = (
            set()
            if page_type in {"CART", "CHECKOUT"}
            else self._tokens(product_title)
        )
        shop_tokens = self._tokens(shop_name) - _SHOP_NAME_STOPWORDS
        has_keywords = bool(product_tokens or shop_tokens)
        if not has_keywords and page_type != "OTHER":
            return {
                "page_type": page_type,
                "cart_total": total,
                "total_matches": 0,
                "eligible_count": 0,
                "buy_more_count": 0,
                "matches": [],
                "eligible_vouchers": [],
                "buy_more_vouchers": [],
            }

        now = datetime.now(timezone.utc)
        vouchers = db.session.scalars(
            select(Voucher)
            .join(Platform, Voucher.platform_id == Platform.id)
            .where(
                Platform.slug == "shopee",
                Platform.status == "ACTIVE",
                Voucher.status == "ACTIVE",
                Voucher.expiry_date.is_not(None),
                Voucher.expiry_date > now,
            )
        ).all()

        ranked: list[dict[str, Any]] = []
        buy_more: list[dict[str, Any]] = []

        for voucher in vouchers:
            voucher_tokens = self._tokens(
                " ".join(
                    part
                    for part in (
                        voucher.title,
                        voucher.description,
                        voucher.category_name,
                    )
                    if part
                )
            )
            product_matches = len(product_tokens & voucher_tokens)
            shop_name_matches = bool(shop_tokens) and shop_tokens.issubset(
                voucher_tokens
            )
            match_score = product_matches * 2 + (
                len(shop_tokens) if shop_name_matches else 0
            )
            if page_type in {"CART", "CHECKOUT"} and not shop_name_matches:
                continue
            if (
                page_type not in {"CART", "CHECKOUT"}
                and has_keywords
                and product_matches == 0
                and not shop_name_matches
            ):
                continue

            minimum = voucher.min_order_value or Decimal("0.00")
            is_eligible = minimum <= total
            missing_amount = max(minimum - total, Decimal("0.00"))
            item = {
                "id": voucher.id,
                "code": voucher.code,
                "title": voucher.title,
                "description": voucher.description,
                "discount_type": voucher.discount_type,
                "discount_value": voucher.discount_value,
                "max_discount": voucher.max_discount,
                "min_order_value": minimum,
                "category_name": voucher.category_name,
                "expiry_date": voucher.expiry_date,
                "source_url": voucher.source_url,
                "estimated_saving": self._estimated_saving(voucher, total),
                "is_eligible": is_eligible,
                "missing_amount": missing_amount,
                "match_score": match_score,
            }
            ranked.append(item)

            if (
                total > 0
                and not is_eligible
                and minimum <= total * _MAX_BUY_MORE_RATIO
            ):
                buy_more.append(item)

        ranked.sort(key=self._sort_key)
        eligible = [item for item in ranked if item["is_eligible"]]
        buy_more.sort(key=self._sort_key)

        return {
            "page_type": page_type,
            "cart_total": total,
            "total_matches": len(ranked),
            "eligible_count": len(eligible),
            "buy_more_count": len(buy_more),
            "matches": ranked[:10],
            "eligible_vouchers": eligible[:10],
            "buy_more_vouchers": buy_more[:10],
        }

    @staticmethod
    def _tokens(value: str | None) -> set[str]:
        if not value:
            return set()
        normalized = unicodedata.normalize("NFC", value.casefold())
        return {
            token
            for token in re.findall(r"[\w]+", normalized, flags=re.UNICODE)
            if len(token) > 1
        }

    @staticmethod
    def _estimated_saving(voucher: Voucher, total: Decimal) -> Decimal:
        value = voucher.discount_value or Decimal("0.00")
        if total <= 0:
            return Decimal("0.00")

        if voucher.discount_type == "PERCENTAGE":
            value = (total * value / Decimal("100")).quantize(
                _CENT, rounding=ROUND_HALF_UP
            )
            if voucher.max_discount is not None:
                value = min(value, voucher.max_discount)
        return min(value, total).quantize(_CENT, rounding=ROUND_HALF_UP)

    @staticmethod
    def _sort_key(item: dict[str, Any]) -> tuple[Decimal, int, str]:
        return (
            -item["estimated_saving"],
            -item["match_score"],
            item["title"].casefold(),
        )
