"""AccessTrade Offers Information API collector."""

from __future__ import annotations

import logging
import os
import time
from collections.abc import Iterator, Mapping, Sequence
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any

import requests


class AccessTradeAPIError(RuntimeError):
    """Raised when AccessTrade returns a response the collector cannot use."""


logger = logging.getLogger(__name__)


class AccesstradeAPICollector:
    API_URL = "https://api.accesstrade.vn/v1/offers_informations"
    RATE_LIMIT_RETRIES = 3
    MAX_RETRY_WAIT_SECONDS = 60

    def __init__(
        self,
        access_key: str | None = None,
        *,
        session: requests.Session | None = None,
        limit: int = 100,
        max_pages: int | None = None,
        timeout: tuple[float, float] = (5.0, 30.0),
    ) -> None:
        key = access_key or os.getenv("ACCESSTRADE_ACCESS_KEY")
        if not key or not key.strip():
            raise ValueError("ACCESSTRADE_ACCESS_KEY must be configured.")
        if limit < 1:
            raise ValueError("limit must be greater than zero.")
        if max_pages is not None and max_pages < 1:
            raise ValueError("max_pages must be greater than zero.")

        self.access_key = key.strip()
        self.session = session or requests.Session()
        self.limit = limit
        self.max_pages = max_pages
        self.timeout = timeout

    def iter_flattened(self) -> Iterator[dict[str, Any]]:
        """Fetch all configured pages and yield one row per coupon/deal."""
        page = 1
        while self.max_pages is None or page <= self.max_pages:
            retry_count = 0
            while True:
                response = self.session.get(
                    self.API_URL,
                    headers={"Authorization": f"Token {self.access_key}"},
                    params={"page": page, "limit": self.limit},
                    timeout=self.timeout,
                )
                if response.status_code != 429:
                    break
                if retry_count >= self.RATE_LIMIT_RETRIES:
                    response.raise_for_status()
                delay = self._retry_delay_seconds(response, retry_count)
                if delay > self.MAX_RETRY_WAIT_SECONDS:
                    raise AccessTradeAPIError(
                        "AccessTrade rate limit requires a longer wait; retry synchronization later."
                    )
                logger.warning(
                    "AccessTrade rate limited page %s; retrying in %.1f seconds.",
                    page,
                    delay,
                )
                time.sleep(delay)
                retry_count += 1

            response.raise_for_status()
            try:
                payload = response.json()
            except ValueError as exc:
                raise AccessTradeAPIError(
                    f"AccessTrade returned invalid JSON on page {page}."
                ) from exc

            offers = self._extract_offers(payload, page)
            for row in self.flatten_offers(offers):
                yield row

            if len(offers) < self.limit:
                return
            page += 1

    def fetch_flattened(self) -> list[dict[str, Any]]:
        """Fetch and flatten every page into a list."""
        return list(self.iter_flattened())

    @staticmethod
    def flatten_offers(offers: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
        """Expand each offer's coupons array while retaining offer-level fields."""
        flattened: list[dict[str, Any]] = []
        for offer in offers:
            coupons = offer.get("coupons") or []
            if not isinstance(coupons, list):
                raise AccessTradeAPIError(
                    f"Offer {offer.get('id', '<unknown>')} has a non-list coupons value."
                )

            if not coupons:
                row = dict(offer)
                row["coupon_code"] = None
                row["coupon_desc"] = None
                row["_source_coupon_count"] = 0
                flattened.append(row)
                continue

            for coupon in coupons:
                if not isinstance(coupon, Mapping):
                    raise AccessTradeAPIError(
                        f"Offer {offer.get('id', '<unknown>')} contains an invalid coupon."
                    )
                row = {**offer, **coupon}
                row["_source_coupon_count"] = len(coupons)
                flattened.append(row)

        return flattened

    @staticmethod
    def _retry_delay_seconds(response: requests.Response, retry_count: int) -> float:
        retry_after = response.headers.get("Retry-After")
        if retry_after:
            try:
                return max(float(retry_after), 0.0)
            except ValueError:
                try:
                    retry_at = parsedate_to_datetime(retry_after)
                    if retry_at.tzinfo is None:
                        retry_at = retry_at.replace(tzinfo=timezone.utc)
                    return max(
                        (retry_at - datetime.now(timezone.utc)).total_seconds(),
                        0.0,
                    )
                except (TypeError, ValueError, OverflowError):
                    pass
        return float(2**retry_count)

    @staticmethod
    def _extract_offers(payload: Any, page: int) -> list[Mapping[str, Any]]:
        if not isinstance(payload, Mapping):
            raise AccessTradeAPIError(
                f"AccessTrade returned an invalid response envelope on page {page}."
            )
        if payload.get("success") is False:
            raise AccessTradeAPIError(
                f"AccessTrade rejected page {page}: {payload.get('error', 'unknown error')}"
            )

        offers = payload.get("data")
        if not isinstance(offers, list):
            raise AccessTradeAPIError(
                f"AccessTrade response page {page} does not contain a data list."
            )
        if any(not isinstance(offer, Mapping) for offer in offers):
            raise AccessTradeAPIError(
                f"AccessTrade response page {page} contains an invalid offer."
            )
        return offers
