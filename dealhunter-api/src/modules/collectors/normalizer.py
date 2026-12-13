"""Normalize AccessTrade offers into DealHunter voucher payloads."""

from __future__ import annotations

import hashlib
import html
import json
import logging
import re
import unicodedata
from collections.abc import Mapping
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import parse_qs, urlencode, urlsplit

logger = logging.getLogger(__name__)

VIETNAM_TZ = timezone(timedelta(hours=7))
CENT = Decimal("0.01")
ACCESSTRADE_SHOPEE_PUBLISHER_ID = "7119084086432360978"

PLATFORM_ALIASES = {
    "tikivn": "tiki",
    "tiki.vn": "tiki",
    "shopeevn": "shopee",
    "shopee.vn": "shopee",
    "lazadavn": "lazada",
    "lazada.vn": "lazada",
}

_AMOUNT = (
    r"(?:[₫đ]\s*)?\d+(?:[.,]\d+)*(?:\s*(?:triệu|tr|k|nghìn|ngàn|vnđ|vnd|đồng|đ))?"
)
_FIXED_DISCOUNT_RE = re.compile(
    rf"(?:giảm(?:\s+ngay)?|hoàn(?:\s*tiền)?)\s*(?P<amount>{_AMOUNT})",
    re.IGNORECASE,
)
_PERCENT_DISCOUNT_RE = re.compile(
    r"giảm\s*(?P<amount>\d+(?:[.,]\d+)?)\s*%", re.IGNORECASE
)
_MIN_ORDER_RE = re.compile(
    rf"(?:đơn(?:\s*hàng)?\s*(?:từ|tối\s*thiểu)|cho\s*đơn(?:\s*hàng)?|tối\s*thiểu|từ)"
    rf"\s*(?P<amount>{_AMOUNT})",
    re.IGNORECASE,
)
_MAX_DISCOUNT_RE = re.compile(
    rf"tối\s*đa\s*(?P<amount>{_AMOUNT})", re.IGNORECASE
)
_FREE_SHIPPING_RE = re.compile(
    r"freeship|free\s*ship|miễn\s*phí\s*vận\s*chuyển", re.IGNORECASE
)
_FREE_SHIPPING_AMOUNT_RE = re.compile(
    rf"(?:ship|vận\s*chuyển)\s*(?:được\s*)?(?P<amount>{_AMOUNT})",
    re.IGNORECASE,
)


class UnsupportedPlatformError(ValueError):
    """Raised when neither merchant nor domain maps to a supported platform."""


def parse_vnd_amount(value: str) -> Decimal:
    """Parse common Vietnamese currency forms and return a two-place Decimal."""
    match = re.fullmatch(
        rf"\s*(?:[₫đ]\s*)?(?P<number>\d+(?:[.,]\d+)*)(?:\s*(?P<unit>triệu|tr|k|nghìn|ngàn|vnđ|vnd|đồng|đ))?\s*",
        value,
        re.IGNORECASE,
    )
    if match is None:
        raise ValueError(f"Unsupported VND amount: {value!r}")

    number_text = match.group("number")
    unit = (match.group("unit") or "").casefold()
    number = _parse_decimal_number(number_text)

    if unit in {"k", "nghìn", "ngàn"}:
        number *= Decimal("1000")
    elif unit in {"tr", "triệu"}:
        number *= Decimal("1000000")

    return number.quantize(CENT)


def _parse_decimal_number(value: str) -> Decimal:
    if "." in value and "," in value:
        if value.rfind(",") > value.rfind("."):
            normalized = value.replace(".", "").replace(",", ".")
        else:
            normalized = value.replace(",", "")
    elif "." in value or "," in value:
        separator = "." if "." in value else ","
        groups = value.split(separator)
        if len(groups) > 1 and all(len(group) == 3 for group in groups[1:]):
            normalized = "".join(groups)
        else:
            normalized = value.replace(",", ".")
    else:
        normalized = value

    try:
        return Decimal(normalized)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid numeric amount: {value!r}") from exc


def _clean_text(value: Any) -> str:
    if value is None:
        return ""
    text_value = html.unescape(str(value))
    text_value = re.sub(r"(?i)<br\s*/?>|</(?:p|div|li)\s*>", "\n", text_value)
    text_value = re.sub(r"<[^>]*>", "", text_value)
    text_value = unicodedata.normalize("NFC", text_value)
    lines = [re.sub(r"[ \t\r\f\v]+", " ", line).strip() for line in text_value.splitlines()]
    return "\n".join(line for line in lines if line)


def _parse_vietnam_datetime(value: Any, *, end_of_day: bool) -> datetime | None:
    if value is None or value == "":
        return None

    try:
        if isinstance(value, datetime):
            parsed = value
        elif isinstance(value, date):
            parsed = datetime.combine(
                value,
                time(23, 59, 59) if end_of_day else time.min,
                tzinfo=VIETNAM_TZ,
            )
        else:
            value_text = str(value).strip()
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value_text):
                parsed_date = date.fromisoformat(value_text)
                parsed = datetime.combine(
                    parsed_date,
                    time(23, 59, 59) if end_of_day else time.min,
                    tzinfo=VIETNAM_TZ,
                )
            else:
                parsed = datetime.fromisoformat(value_text.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=VIETNAM_TZ)
        return parsed.astimezone(timezone.utc)
    except (TypeError, ValueError):
        logger.warning("Ignoring invalid AccessTrade date value %r", value)
        return None


def _first_category(value: Any) -> str | None:
    if not isinstance(value, list) or not value:
        return None
    category = value[0]
    if not isinstance(category, Mapping):
        return None
    return (
        _clean_text(category.get("category_name_show"))
        or _clean_text(category.get("category_name"))
        or None
    )


class VoucherNormalizer:
    """Convert flattened AccessTrade offer rows into Voucher model payloads."""

    def normalize(self, raw: Mapping[str, Any]) -> dict[str, Any]:
        platform_slug = self._platform_slug(raw)
        if platform_slug is None:
            raise UnsupportedPlatformError(
                "AccessTrade offer has no supported merchant or domain: "
                f"merchant={raw.get('merchant')!r}, domain={raw.get('domain')!r}"
            )

        coupon_desc = _clean_text(raw.get("coupon_desc"))
        name = _clean_text(raw.get("name"))
        content = _clean_text(raw.get("content"))
        title = (name or coupon_desc or content).replace("\n", " ")[:255].strip()
        if not title:
            raise ValueError(f"AccessTrade offer {raw.get('id')!r} has no title.")

        code = _clean_text(raw.get("coupon_code")) or None
        normalized_code = (
            re.sub(r"\s+", "", code).upper() if code is not None else None
        )
        offer_id = _clean_text(raw.get("id")) or None
        coupon_count = raw.get(
            "_source_coupon_count", 1 if normalized_code is not None else 0
        )
        source_external_id = offer_id
        if (
            offer_id is not None
            and normalized_code is not None
            and isinstance(coupon_count, int)
            and coupon_count > 1
        ):
            source_external_id = f"{offer_id}_{normalized_code}"

        text_sources = [coupon_desc, name, content]
        discount_type, discount_value = self._extract_discount(text_sources)
        min_order_value = self._extract_amount(_MIN_ORDER_RE, text_sources)
        max_discount = self._extract_optional_amount(_MAX_DISCOUNT_RE, text_sources)

        start_date = _parse_vietnam_datetime(
            raw.get("start_time"), end_of_day=False
        )
        expiry_date = _parse_vietnam_datetime(raw.get("end_time"), end_of_day=True)
        status = (
            "EXPIRED"
            if expiry_date is not None and expiry_date <= datetime.now(timezone.utc)
            else "ACTIVE"
        )

        description_parts = list(dict.fromkeys(part for part in (coupon_desc, content) if part))
        description = "\n".join(description_parts) or None
        source_url = self._source_url(raw.get("aff_link")) or self._source_url(
            raw.get("link")
        )
        if platform_slug == "shopee" and source_url is not None:
            source_url = self._repair_shopee_promotion_link(
                source_url,
                title=title,
                category_name=_first_category(raw.get("categories")),
            )

        payload: dict[str, Any] = {
            "platform_slug": platform_slug,
            "source_external_id": source_external_id,
            "campaign_id": _clean_text(raw.get("campaign_id")) or None,
            "code": code,
            "normalized_code": normalized_code,
            "title": title,
            "description": description,
            "category_name": _first_category(raw.get("categories")),
            "discount_type": discount_type,
            "discount_value": discount_value,
            "min_order_value": min_order_value,
            "max_discount": max_discount,
            "percentage_used": self._optional_int(raw.get("percentage_used")),
            "start_date": start_date,
            "expiry_date": expiry_date,
            "source_url": source_url,
            "image_url": _clean_text(raw.get("image") or raw.get("image_url")) or None,
            "status": status,
        }
        payload["dedup_key"] = self._dedup_key(payload)
        return payload

    @staticmethod
    def _platform_slug(raw: Mapping[str, Any]) -> str | None:
        for field in ("merchant", "domain"):
            alias = _clean_text(raw.get(field)).casefold()
            if alias in PLATFORM_ALIASES:
                return PLATFORM_ALIASES[alias]
        return None

    @staticmethod
    def _extract_discount(text_sources: list[str]) -> tuple[str, Decimal]:
        for text_value in text_sources:
            match = _PERCENT_DISCOUNT_RE.search(text_value)
            if match is not None:
                value = _parse_decimal_number(match.group("amount"))
                return "PERCENTAGE", value.quantize(CENT)

            match = _FIXED_DISCOUNT_RE.search(text_value)
            if match is not None:
                return "FIXED_AMOUNT", parse_vnd_amount(match.group("amount"))

            if _FREE_SHIPPING_RE.search(text_value):
                match = _FREE_SHIPPING_AMOUNT_RE.search(text_value)
                value = (
                    parse_vnd_amount(match.group("amount"))
                    if match is not None
                    else Decimal("0.00")
                )
                return "FREE_SHIPPING", value

        return "FIXED_AMOUNT", Decimal("0.00")

    @staticmethod
    def _extract_amount(pattern: re.Pattern[str], text_sources: list[str]) -> Decimal:
        return VoucherNormalizer._extract_optional_amount(
            pattern, text_sources
        ) or Decimal("0.00")

    @staticmethod
    def _extract_optional_amount(
        pattern: re.Pattern[str], text_sources: list[str]
    ) -> Decimal | None:
        for text_value in text_sources:
            match = pattern.search(text_value)
            if match is not None:
                return parse_vnd_amount(match.group("amount"))
        return None

    @staticmethod
    def _source_url(value: Any) -> str | None:
        url = _clean_text(value)
        if not url:
            return None
        parsed = urlsplit(url)
        if parsed.scheme.casefold() not in {"http", "https"} or not parsed.netloc:
            return None
        return url

    @staticmethod
    def _repair_shopee_promotion_link(
        raw_source_url: str, *, title: str, category_name: str | None
    ) -> str:
        parsed_source = urlsplit(raw_source_url)
        source_host = (parsed_source.hostname or "").casefold()
        if source_host != "isclix.com" and not source_host.endswith(
            ".isclix.com"
        ):
            return raw_source_url
        if not parsed_source.path.startswith("/deep_link/"):
            return raw_source_url

        target_url = parse_qs(parsed_source.query).get("url", [""])[0]
        parsed_target = urlsplit(target_url)
        target_host = (parsed_target.hostname or "").casefold()
        if (
            target_host != "shopee.vn"
            and not target_host.endswith(".shopee.vn")
        ):
            return raw_source_url
        if parsed_target.path.rstrip("/") != "/search":
            return raw_source_url
        if "promotionId" not in parse_qs(parsed_target.query):
            return raw_source_url

        bracket_match = re.search(r"^\[([^\]]+)\]", title)
        if bracket_match:
            keyword = re.sub(r"[^\w\s]", " ", bracket_match.group(1))
            keyword = re.sub(r"\s+", " ", keyword).strip()
        elif category_name and category_name != "Other":
            keyword = category_name
        else:
            keyword = ""

        if keyword:
            target_url = "https://shopee.vn/search?" + urlencode(
                {"keyword": keyword}
            )
        else:
            target_url = "https://shopee.vn/m/ma-giam-gia"

        return (
            "https://go.isclix.com/deep_link/"
            f"{ACCESSTRADE_SHOPEE_PUBLISHER_ID}?"
            f"{urlencode({'url': target_url})}"
        )

    @staticmethod
    def _optional_int(value: Any) -> int | None:
        if value is None or value == "":
            return None
        try:
            return int(value)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _dedup_key(payload: Mapping[str, Any]) -> str:
        external_id = payload.get("source_external_id")
        if external_id:
            return f"ext:{external_id}"

        normalized_code = payload.get("normalized_code")
        if normalized_code:
            return f"code:{normalized_code}"

        fingerprint_data = {
            "platform_slug": payload["platform_slug"],
            "title": re.sub(r"\s+", "", str(payload["title"]).strip()).casefold(),
            "discount_type": payload["discount_type"],
            "discount_value": str(payload["discount_value"]),
            "min_order_value": str(payload["min_order_value"]),
            "source_url": (payload.get("source_url") or "").strip().casefold(),
        }
        fingerprint = hashlib.sha256(
            json.dumps(
                fingerprint_data, ensure_ascii=False, sort_keys=True
            ).encode("utf-8")
        ).hexdigest()
        return f"fp:{fingerprint}"
