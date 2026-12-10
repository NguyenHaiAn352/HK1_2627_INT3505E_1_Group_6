"""Cached hybrid semantic and feature-based voucher recommender."""

from __future__ import annotations

import hashlib
import importlib
import logging
import os
import re
import threading
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from time import monotonic
from typing import Any, Sequence

import joblib
import numpy as np
from scipy.sparse import csr_matrix
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from api.extensions import db
from api.models import Platform, UserInteraction, Voucher

LOGGER = logging.getLogger(__name__)
CENT = Decimal("0.01")
MAX_CART_TOTAL = Decimal("9999999999.99")
MAX_BUY_MORE_RATIO = Decimal("1.30")
REFERENCE_CART_TOTAL = Decimal("150000.00")
MIN_QUERY_SEMANTIC_SCORE = 0.28
CATEGORY_MATCH_SCORE = 0.35
QUERY_SEMANTIC_WEIGHT = 0.60
INDEX_TTL_SECONDS = 60.0
ARTIFACT_PATH = Path(__file__).with_name("artifacts") / "voucher_ranker.joblib"
EMBEDDING_CACHE_PATH = ARTIFACT_PATH.with_name("voucher_embeddings.joblib")
EMBEDDING_MODEL_NAME = "paraphrase-multilingual-MiniLM-L12-v2"
TRANSFORMER_CACHE_DIR = Path(
    os.getenv(
        "DEALHUNTER_TRANSFORMER_CACHE",
        str(Path.home() / ".cache" / "dealhunter" / "sentence-transformers"),
    )
)
SHOP_NAME_STOPWORDS = {"official", "store", "shop", "mall", "flagship"}
ABBREVIATION_REPLACEMENTS = (
    (re.compile(r"(?<!\w)ko(?!\w)", re.IGNORECASE), "không"),
    (re.compile(r"(?<!\w)k(?!\w)", re.IGNORECASE), "không"),
    (re.compile(r"(?<!\w)đt(?!\w)", re.IGNORECASE), "điện thoại"),
    (re.compile(r"(?<!\w)pk(?!\w)", re.IGNORECASE), "phụ kiện"),
    (re.compile(r"(?<!\w)sp(?!\w)", re.IGNORECASE), "sản phẩm"),
)
QUERY_EXPANSIONS = (
    (
        (
            "tai nghe",
            "cáp sạc",
            "sạc dự phòng",
            "ốp lưng",
            "cường lực",
        ),
        "phụ kiện điện thoại thiết bị điện tử",
    ),
    (
        (
            "quần dài",
            "quần jean",
            "quần kaki",
            "quần nam",
            "áo sơ mi",
            "áo thun",
            "quần",
        ),
        "quần áo thời trang",
    ),
    (
        ("kem chống nắng", "sữa rửa mặt", "son", "serum"),
        "mỹ phẩm chăm sóc da sắc đẹp",
    ),
)
QUERY_RELAXATION_TERMS = (
    "cao cấp",
    "giá rẻ",
    "dài",
    "ngắn",
    "đen",
    "trắng",
    "giá",
    "rẻ",
)

FEATURE_NAMES = (
    "semantic_score",
    "saving_ratio",
    "normalized_saving",
    "urgency_score",
    "availability_score",
    "eligibility_flag",
)

CATEGORY_KEYWORDS = (
    (
        "Toàn sàn",
        ("toàn sàn", "mọi ngành hàng", "tất cả ngành hàng", "toàn bộ ngành hàng"),
    ),
    (
        "Thời trang nam",
        (
            "thời trang nam",
            "quần nam",
            "quần dài nam",
            "quần lót nam",
            "áo thun nam",
            "áo sơ mi nam",
            "đồ nam",
            "boxer",
        ),
    ),
    (
        "Thời trang nữ",
        (
            "thời trang nữ",
            "áo dài",
            "đầm",
            "váy",
            "quần nữ",
            "áo nữ",
            "đồ nữ",
        ),
    ),
    (
        "Phụ kiện điện thoại",
        (
            "phụ kiện điện thoại",
            "ốp lưng",
            "ốp điện thoại",
            "kính cường lực",
            "cáp sạc",
            "tai nghe",
            "sạc",
        ),
    ),
    (
        "Mỹ phẩm",
        ("mỹ phẩm", "son môi", "kem dưỡng", "serum", "skincare", "makeup", "nước hoa"),
    ),
    (
        "Điện tử",
        ("điện tử", "điện thoại", "laptop", "máy tính", "tivi", "máy ảnh", "camera"),
    ),
    (
        "Gia dụng",
        (
            "gia dụng",
            "nồi cơm",
            "máy hút bụi",
            "máy lọc nước",
            "máy giặt",
            "tủ lạnh",
            "chăn ga",
        ),
    ),
    ("Phụ kiện ô tô", ("phụ kiện ô tô", "phụ kiện xe", "ô tô", "xe hơi")),
)

SHOP_PREFIX_PATTERN = re.compile(r"^\s*\[([^\]]+)\]\s*")
GENERIC_CATEGORY_PATTERN = re.compile(r"(?i)(?<!\w)other(?!\w)")


@dataclass(frozen=True)
class VoucherRecord:
    id: str
    title: str
    shop_name: str | None
    description: str | None
    category_name: str | None
    platform_slug: str
    code: str | None
    discount_type: str
    discount_value: Decimal | None
    max_discount: Decimal | None
    min_order_value: Decimal
    percentage_used: int | None
    expiry_date: datetime | None
    source_url: str | None

    @property
    def content(self) -> str:
        title_content = SHOP_PREFIX_PATTERN.sub("", self.title, count=1)
        description = self.description
        if description and self.shop_name:
            bracketed_shop = re.compile(
                rf"\[\s*{re.escape(self.shop_name)}\s*\]", re.IGNORECASE
            )
            description = bracketed_shop.sub(" ", description)
            description = re.sub(
                rf"(?<!\w){re.escape(self.shop_name)}(?!\w)",
                " ",
                description,
                flags=re.IGNORECASE,
            )
        return " ".join(
            clean
            for part in (title_content, description, self.category_name)
            if part
            for clean in (GENERIC_CATEGORY_PATTERN.sub(" ", part).strip(),)
            if clean
        )


def _extract_shop_name(title: str) -> str | None:
    match = SHOP_PREFIX_PATTERN.match(title)
    if not match:
        return None
    return match.group(1).strip() or None


def _infer_category(
    title: str,
    description: str | None,
    category_name: str | None,
) -> str | None:
    existing_category = (category_name or "").strip()
    if existing_category and existing_category.casefold() != "other":
        return existing_category

    text = unicodedata.normalize("NFC", f"{title} {description or ''}").casefold()
    has_male_marker = re.search(r"(?<!\w)nam(?!\w)", text) is not None
    has_clothing_term = any(term in text for term in ("quần", "áo", "boxer"))
    if has_male_marker and has_clothing_term:
        return "Thời trang nam"
    for inferred_category, keywords in CATEGORY_KEYWORDS:
        if any(keyword in text for keyword in keywords):
            return inferred_category
    return None


def _infer_query_category(query: str) -> str | None:
    normalized_query = normalize_and_expand_query(query)
    text = unicodedata.normalize("NFC", normalized_query).casefold()
    has_clothing_term = any(term in text for term in ("quần", "áo", "boxer"))
    has_female_marker = re.search(r"(?<!\w)nữ(?!\w)", text) is not None
    has_male_marker = re.search(r"(?<!\w)nam(?!\w)", text) is not None
    if has_clothing_term and has_female_marker:
        return "Thời trang nữ"
    if has_clothing_term and (has_male_marker or "quần" in text):
        return "Thời trang nam"
    return _infer_category(query, None, None)


@dataclass(frozen=True)
class VoucherIndex:
    records: tuple[VoucherRecord, ...]
    vectorizer: TfidfVectorizer | None
    tfidf_matrix: csr_matrix
    embedding_model: Any | None
    embedding_matrix: np.ndarray | None


def _decimal(value: Any, default: Decimal = Decimal("0.00")) -> Decimal:
    if value is None:
        return default
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return default
    return parsed if parsed.is_finite() else default


def estimate_saving(
    discount_type: str,
    discount_value: Decimal | None,
    max_discount: Decimal | None,
    cart_total: Decimal,
) -> Decimal:
    if cart_total <= 0:
        return Decimal("0.00")
    saving = discount_value or Decimal("0.00")
    if discount_type == "PERCENTAGE":
        saving = (cart_total * saving / Decimal("100")).quantize(
            CENT, rounding=ROUND_HALF_UP
        )
        if max_discount is not None and max_discount > 0:
            saving = min(saving, max_discount)
    elif discount_type == "FREE_SHIPPING":
        # Shipping costs are unavailable in the cart context.
        return Decimal("0.00")
    return min(saving, cart_total).quantize(CENT, rounding=ROUND_HALF_UP)


def _text_tokens(value: str | None) -> set[str]:
    if not value:
        return set()
    normalized = unicodedata.normalize("NFC", value.casefold())
    return {
        token
        for token in re.findall(r"[\w]+", normalized, flags=re.UNICODE)
        if len(token) > 1
    }


def normalize_and_expand_query(query: str) -> str:
    normalized = unicodedata.normalize("NFC", query).casefold().strip()
    for pattern, replacement in ABBREVIATION_REPLACEMENTS:
        normalized = pattern.sub(replacement, normalized)
    normalized = re.sub(r"\s+", " ", normalized)

    expansions = [
        expansion
        for phrases, expansion in QUERY_EXPANSIONS
        if any(
            re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", normalized)
            for phrase in phrases
        )
    ]
    return " ".join((normalized, *expansions))


def _relax_query(query: str) -> str:
    normalized = unicodedata.normalize("NFC", query).casefold().strip()
    for pattern, replacement in ABBREVIATION_REPLACEMENTS:
        normalized = pattern.sub(replacement, normalized)

    protected_phrases = {}

    def protect(match: re.Match[str]) -> str:
        placeholder = f"__protected_phrase_{len(protected_phrases)}__"
        protected_phrases[placeholder] = match.group(0)
        return placeholder

    normalized = re.sub(
        r"(?<!\w)áo\s+dài(?!\w)",
        protect,
        normalized,
    )
    for term in sorted(QUERY_RELAXATION_TERMS, key=len, reverse=True):
        normalized = re.sub(
            rf"(?<!\w){re.escape(term)}(?!\w)",
            " ",
            normalized,
        )
    for placeholder, phrase in protected_phrases.items():
        normalized = normalized.replace(placeholder, phrase)
    return re.sub(r"\s+", " ", normalized).strip()


def feature_vector(
    *,
    semantic_score: float,
    saving: Decimal,
    cart_total: Decimal,
    normalized_saving: float,
    expiry_date: datetime | None,
    percentage_used: int | None,
    min_order_value: Decimal,
    now: datetime,
) -> list[float]:
    saving_ratio = (
        float(saving / cart_total) if cart_total > 0 else 0.0
    )
    if expiry_date is None:
        urgency_score = 0.0
    else:
        expiry = expiry_date
        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)
        hours_remaining = max((expiry - now).total_seconds() / 3600, 0.0)
        urgency_score = (
            1.0
            if hours_remaining <= 24
            else max(0.0, 1.0 - hours_remaining / (24 * 30))
        )
    availability_score = (
        0.8
        if percentage_used is None
        else max(0.0, min(1.0, (100.0 - float(percentage_used)) / 100.0))
    )
    if cart_total > 0 and min_order_value <= cart_total:
        eligibility_flag = 1.0
    elif cart_total > 0 and min_order_value <= cart_total * MAX_BUY_MORE_RATIO:
        eligibility_flag = 0.3
    else:
        eligibility_flag = 0.0
    return [
        max(0.0, min(1.0, semantic_score)),
        max(0.0, min(1.0, saving_ratio)),
        max(0.0, min(1.0, normalized_saving)),
        urgency_score,
        availability_score,
        eligibility_flag,
    ]


class VoucherRecommender:
    """Build the voucher text matrix once and reuse it across requests."""

    def __init__(
        self,
        *,
        artifact_path: Path = ARTIFACT_PATH,
        embedding_cache_path: Path = EMBEDDING_CACHE_PATH,
        index_ttl_seconds: float = INDEX_TTL_SECONDS,
        semantic_backend: str | None = None,
    ) -> None:
        self.artifact_path = artifact_path
        self.embedding_cache_path = embedding_cache_path
        self.index_ttl_seconds = index_ttl_seconds
        self.semantic_backend = (
            semantic_backend
            or os.getenv("DEALHUNTER_SEMANTIC_BACKEND", "sentence-transformers")
        )
        if self.semantic_backend not in {
            "auto",
            "tfidf",
            "sentence-transformers",
        }:
            raise ValueError(
                "DEALHUNTER_SEMANTIC_BACKEND must be auto, tfidf, or "
                "sentence-transformers."
            )
        self._index: VoucherIndex | None = None
        self._index_built_at = 0.0
        self._index_lock = threading.RLock()
        self._embedding_model: Any | None = None
        self._embedding_model_loaded = self.semantic_backend == "tfidf"
        self._ranker: Any | None = None
        self._ranker_loaded = False
        self._ranker_mtime_ns: int | None = None

    def _active_records(self) -> tuple[VoucherRecord, ...]:
        with Session(db.engine) as session:
            rows = session.execute(
                select(Voucher, Platform.slug)
                .join(Platform, Voucher.platform_id == Platform.id)
                .where(
                    Voucher.status == "ACTIVE",
                    or_(
                        Voucher.expiry_date.is_(None),
                        Voucher.expiry_date > datetime.now(timezone.utc),
                    ),
                    Platform.status == "ACTIVE",
                )
                .order_by(Voucher.id)
            ).all()
            return tuple(
                VoucherRecord(
                    id=str(voucher.id),
                    title=voucher.title,
                    shop_name=_extract_shop_name(voucher.title),
                    description=voucher.description,
                    category_name=_infer_category(
                        voucher.title,
                        voucher.description,
                        voucher.category_name,
                    ),
                    platform_slug=platform_slug,
                    code=voucher.code,
                    discount_type=voucher.discount_type,
                    discount_value=_decimal(voucher.discount_value)
                    if voucher.discount_value is not None
                    else None,
                    max_discount=_decimal(voucher.max_discount)
                    if voucher.max_discount is not None
                    else None,
                    min_order_value=_decimal(voucher.min_order_value),
                    percentage_used=voucher.percentage_used,
                    expiry_date=voucher.expiry_date,
                    source_url=voucher.source_url,
                )
                for voucher, platform_slug in rows
            )

    def rebuild_index(self) -> int:
        """Refresh eligible voucher snapshots and their cached text vectors."""
        with self._index_lock:
            records = self._active_records()
            documents = [
                unicodedata.normalize("NFC", record.content)
                for record in records
            ]
            vectorizer: TfidfVectorizer | None = None
            matrix = csr_matrix((0, 0), dtype=np.float64)
            if documents:
                vectorizer = TfidfVectorizer(
                    ngram_range=(1, 3),
                    min_df=1,
                    max_features=100_000,
                    sublinear_tf=True,
                    token_pattern=r"(?u)\b\w\w+\b",
                )
                try:
                    matrix = vectorizer.fit_transform(documents).tocsr()
                except ValueError as exc:
                    if "empty vocabulary" not in str(exc):
                        raise
                    vectorizer = None

            embedding_model = self._get_embedding_model() if documents else None
            embedding_matrix = None
            if embedding_model is not None:
                fingerprint = self._embedding_fingerprint(records, documents)
                embedding_matrix = self._load_embedding_cache(
                    fingerprint, len(documents)
                )
                if embedding_matrix is None:
                    LOGGER.info(
                        "Building %s embeddings for %d active vouchers.",
                        EMBEDDING_MODEL_NAME,
                        len(documents),
                    )
                    embedding_matrix = np.asarray(
                        embedding_model.encode(
                            documents,
                            batch_size=64,
                            show_progress_bar=False,
                            normalize_embeddings=True,
                            convert_to_numpy=True,
                        ),
                        dtype=np.float32,
                    )
                    self._save_embedding_cache(fingerprint, embedding_matrix)

            self._index = VoucherIndex(
                records=records,
                vectorizer=vectorizer,
                tfidf_matrix=matrix,
                embedding_model=embedding_model,
                embedding_matrix=embedding_matrix,
            )
            self._index_built_at = monotonic()
            self._load_ranker()
            return len(records)

    @property
    def active_semantic_backend(self) -> str:
        if self._index and self._index.embedding_model is not None:
            return "sentence-transformers"
        return "tfidf"

    def _get_embedding_model(self) -> Any | None:
        if self.semantic_backend == "tfidf":
            return None
        if self._embedding_model_loaded:
            return self._embedding_model

        self._embedding_model_loaded = True
        try:
            sentence_transformers = importlib.import_module(
                "sentence_transformers"
            )
            TRANSFORMER_CACHE_DIR.mkdir(parents=True, exist_ok=True)
            self._embedding_model = sentence_transformers.SentenceTransformer(
                EMBEDDING_MODEL_NAME,
                cache_folder=str(TRANSFORMER_CACHE_DIR),
                device="cpu",
            )
        except (ImportError, OSError) as exc:
            LOGGER.warning(
                "SentenceTransformer backend unavailable (%s); falling back to TF-IDF.",
                exc,
            )
            self._embedding_model = None
        return self._embedding_model

    @staticmethod
    def _embedding_fingerprint(
        records: Sequence[VoucherRecord],
        documents: Sequence[str],
    ) -> str:
        digest = hashlib.sha256(EMBEDDING_MODEL_NAME.encode("utf-8"))
        for record, document in zip(records, documents):
            digest.update(record.id.encode("utf-8"))
            digest.update(b"\0")
            digest.update(document.encode("utf-8"))
            digest.update(b"\0")
        return digest.hexdigest()

    def _load_embedding_cache(
        self,
        fingerprint: str,
        expected_rows: int,
    ) -> np.ndarray | None:
        try:
            cached = joblib.load(self.embedding_cache_path)
        except FileNotFoundError:
            return None
        if (
            not isinstance(cached, dict)
            or cached.get("model_name") != EMBEDDING_MODEL_NAME
            or cached.get("fingerprint") != fingerprint
        ):
            return None
        matrix = np.asarray(cached.get("matrix"), dtype=np.float32)
        if matrix.ndim != 2 or matrix.shape[0] != expected_rows:
            LOGGER.warning(
                "Ignoring invalid voucher embedding cache at %s.",
                self.embedding_cache_path,
            )
            return None
        return matrix

    def _save_embedding_cache(
        self,
        fingerprint: str,
        matrix: np.ndarray,
    ) -> None:
        self.embedding_cache_path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = self.embedding_cache_path.with_suffix(".joblib.tmp")
        joblib.dump(
            {
                "model_name": EMBEDDING_MODEL_NAME,
                "fingerprint": fingerprint,
                "matrix": matrix,
            },
            temporary_path,
        )
        temporary_path.replace(self.embedding_cache_path)

    def _get_index(self) -> VoucherIndex:
        if (
            self._index is not None
            and monotonic() - self._index_built_at < self.index_ttl_seconds
        ):
            return self._index
        self.rebuild_index()
        assert self._index is not None
        return self._index

    def _load_ranker(self) -> None:
        try:
            artifact_mtime = self.artifact_path.stat().st_mtime_ns
        except FileNotFoundError:
            self._ranker = None
            self._ranker_mtime_ns = None
            self._ranker_loaded = True
            LOGGER.info(
                "Voucher ranker artifact not found at %s; using hybrid fallback.",
                self.artifact_path,
            )
            return
        if self._ranker_loaded and artifact_mtime == self._ranker_mtime_ns:
            return
        artifact = joblib.load(self.artifact_path)
        if (
            isinstance(artifact, dict)
            and tuple(artifact.get("feature_names", ())) == FEATURE_NAMES
            and hasattr(artifact.get("model"), "predict_proba")
        ):
            self._ranker = artifact["model"]
            self._ranker_mtime_ns = artifact_mtime
            self._ranker_loaded = True
        else:
            raise ValueError("Voucher ranker artifact has an incompatible format.")

    @staticmethod
    def _semantic_scores(index: VoucherIndex, query: str) -> np.ndarray:
        if not index.records or not query.strip():
            return np.zeros(len(index.records), dtype=np.float64)
        normalized_query = normalize_and_expand_query(query)
        if index.vectorizer is None:
            tfidf_scores = np.zeros(len(index.records), dtype=np.float64)
        else:
            query_vector = index.vectorizer.transform([normalized_query])
            tfidf_scores = cosine_similarity(
                query_vector, index.tfidf_matrix
            ).ravel()
        if index.embedding_model is None or index.embedding_matrix is None:
            return np.clip(tfidf_scores, 0.0, 1.0)
        query_embedding = index.embedding_model.encode(
            [normalized_query],
            batch_size=64,
            show_progress_bar=False,
            normalize_embeddings=True,
            convert_to_numpy=True,
        )
        embedding_scores = cosine_similarity(
            query_embedding, index.embedding_matrix
        ).ravel()
        return np.clip(0.5 * tfidf_scores + 0.5 * embedding_scores, 0.0, 1.0)

    @classmethod
    def _search_semantic_scores(
        cls,
        index: VoucherIndex,
        query: str,
    ) -> np.ndarray:
        scores = cls._semantic_scores(index, query)
        query_category = _infer_query_category(query)
        if query_category:
            opposite_category = {
                "Thời trang nam": "Thời trang nữ",
                "Thời trang nữ": "Thời trang nam",
            }.get(query_category)
            for position, record in enumerate(index.records):
                if record.category_name == opposite_category:
                    scores[position] = 0.0
                elif record.category_name == query_category:
                    scores[position] = max(
                        scores[position], CATEGORY_MATCH_SCORE
                    )

        query_tokens = _text_tokens(query) - SHOP_NAME_STOPWORDS
        if len(query_tokens) >= 2:
            for position, record in enumerate(index.records):
                if query_tokens.issubset(_text_tokens(record.shop_name)):
                    scores[position] = max(scores[position], 1.0)
        return scores

    @staticmethod
    def _semantic_scores_for_pairs(
        index: VoucherIndex,
        queries: Sequence[str],
        positions: Sequence[int],
    ) -> np.ndarray:
        if len(queries) != len(positions):
            raise ValueError("Queries and voucher positions must have equal lengths.")
        if not queries:
            return np.zeros(0, dtype=np.float64)

        normalized_queries = [
            normalize_and_expand_query(query) for query in queries
        ]
        tfidf_scores = np.zeros(len(queries), dtype=np.float64)
        if index.vectorizer is not None:
            query_vectors = index.vectorizer.transform(normalized_queries)
            document_vectors = index.tfidf_matrix[np.asarray(positions)]
            tfidf_scores = np.asarray(
                query_vectors.multiply(document_vectors).sum(axis=1)
            ).ravel()

        if index.embedding_model is None or index.embedding_matrix is None:
            return np.clip(tfidf_scores, 0.0, 1.0)
        unique_queries, query_positions = np.unique(
            normalized_queries, return_inverse=True
        )
        unique_embeddings = index.embedding_model.encode(
            unique_queries.tolist(),
            batch_size=64,
            show_progress_bar=False,
            normalize_embeddings=True,
            convert_to_numpy=True,
        )
        query_embeddings = np.asarray(unique_embeddings)[query_positions]
        document_embeddings = index.embedding_matrix[np.asarray(positions)]
        embedding_scores = np.einsum(
            "ij,ij->i", query_embeddings, document_embeddings
        )
        return np.clip(0.5 * tfidf_scores + 0.5 * embedding_scores, 0.0, 1.0)

    @staticmethod
    def _single_semantic_score(
        index: VoucherIndex, query: str, position: int
    ) -> float:
        return float(
            VoucherRecommender._semantic_scores_for_pairs(
                index, [query], [position]
            )[0]
        )

    @staticmethod
    def _fallback_score(features: Sequence[float]) -> float:
        semantic, saving_ratio, normalized_saving, urgency, availability, eligibility = features
        return (
            0.35 * semantic
            + 0.10 * saving_ratio
            + 0.15 * normalized_saving
            + 0.10 * urgency
            + 0.05 * availability
            + 0.25 * eligibility
        )

    @staticmethod
    def _match_reason(record: VoucherRecord, saving: Decimal) -> str:
        reason = (
            f"Khớp ngành hàng {record.category_name}"
            if record.category_name
            else "Khớp nội dung sản phẩm"
        )
        if saving > 0:
            reason += f" · Tiết kiệm {saving:,.0f} đ"
        return reason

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
        now: datetime | None = None,
    ) -> dict[str, Any]:
        if page_type not in {"PRODUCT", "CART", "CHECKOUT", "OTHER"}:
            raise ValueError("page_type must be PRODUCT, CART, CHECKOUT, or OTHER.")
        if product_title is not None and not isinstance(product_title, str):
            raise ValueError("product_title must be a string or null.")
        if shop_name is not None and not isinstance(shop_name, str):
            raise ValueError("shop_name must be a string or null.")
        if query is not None and not isinstance(query, str):
            raise ValueError("query must be a string or null.")
        if platform_slug is not None and not isinstance(platform_slug, str):
            raise ValueError("platform_slug must be a string or null.")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 50:
            raise ValueError("limit must be an integer between 1 and 50.")
        if isinstance(offset, bool) or not isinstance(offset, int) or not 0 <= offset <= 1_000_000:
            raise ValueError("offset must be an integer between 0 and 1000000.")
        try:
            total = Decimal(str(cart_total))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise ValueError("cart_total must be a finite non-negative number.") from exc
        if not total.is_finite() or total < 0 or total > MAX_CART_TOTAL:
            raise ValueError("cart_total must be a finite non-negative number.")
        try:
            total = total.quantize(CENT, rounding=ROUND_HALF_UP)
        except InvalidOperation as exc:
            raise ValueError("cart_total exceeds the supported precision.") from exc
        request_time = now or datetime.now(timezone.utc)

        search_parts = [
            part.strip()
            for part in (query, product_title)
            if part and part.strip()
        ]
        has_search_query = bool(query and query.strip()) or (
            bool(product_title and product_title.strip())
            and page_type not in {"CART", "CHECKOUT"}
        )
        search_query = " ".join(search_parts)
        query_text = search_query or (shop_name or "").strip()
        shop_tokens = _text_tokens(shop_name) - SHOP_NAME_STOPWORDS
        index = self._get_index()
        candidates = [
            (position, record)
            for position, record in enumerate(index.records)
            if platform_slug is None or record.platform_slug == platform_slug
        ]
        if not query_text or (
            page_type in {"CART", "CHECKOUT"} and not shop_tokens
        ):
            candidates = []

        if shop_tokens and (
            page_type in {"CART", "CHECKOUT"} or not has_search_query
        ):
            candidates = [
                (position, record)
                for position, record in candidates
                if shop_tokens.issubset(_text_tokens(record.shop_name))
            ]

        base_candidates = list(candidates)
        relaxed_match_positions: set[int] = set()
        if has_search_query:
            semantic = self._search_semantic_scores(index, search_query)
            candidates = [
                (position, record)
                for position, record in base_candidates
                if semantic[position] >= MIN_QUERY_SEMANTIC_SCORE
            ]
            if len(candidates) < 3:
                relaxed_query = _relax_query(search_query)
                if (
                    relaxed_query
                    and normalize_and_expand_query(relaxed_query)
                    != normalize_and_expand_query(search_query)
                ):
                    relaxed_semantic = self._search_semantic_scores(
                        index, relaxed_query
                    )
                    primary_positions = {position for position, _ in candidates}
                    for position, record in base_candidates:
                        if (
                            position not in primary_positions
                            and relaxed_semantic[position]
                            >= MIN_QUERY_SEMANTIC_SCORE
                        ):
                            candidates.append((position, record))
                            semantic[position] = relaxed_semantic[position]
                            relaxed_match_positions.add(position)
        else:
            semantic = self._semantic_scores(index, query_text)

        raw_savings = [
            estimate_saving(
                record.discount_type,
                record.discount_value,
                record.max_discount,
                (
                    total
                    if total > 0
                    else max(record.min_order_value, REFERENCE_CART_TOTAL)
                ),
            )
            for _, record in candidates
        ]
        lowest = min(raw_savings, default=Decimal("0"))
        highest = max(raw_savings, default=Decimal("0"))
        items: list[dict[str, Any]] = []
        feature_rows: list[list[float]] = []
        for (position, record), saving in zip(candidates, raw_savings):
            normalized_saving = (
                float((saving - lowest) / (highest - lowest))
                if highest > lowest
                else (1.0 if highest > 0 else 0.0)
            )
            features = feature_vector(
                semantic_score=float(semantic[position]),
                saving=saving,
                cart_total=total,
                normalized_saving=normalized_saving,
                expiry_date=record.expiry_date,
                percentage_used=record.percentage_used,
                min_order_value=record.min_order_value,
                now=request_time,
            )
            feature_rows.append(features)
            items.append(
                {
                    "id": record.id,
                    "code": record.code,
                    "title": record.title,
                    "description": record.description,
                    "discount_type": record.discount_type,
                    "discount_value": record.discount_value,
                    "max_discount": record.max_discount,
                    "min_order_value": record.min_order_value,
                    "category_name": record.category_name,
                    "expiry_date": record.expiry_date,
                    "source_url": record.source_url,
                    "estimated_saving": saving,
                    "is_eligible": features[5] == 1.0,
                    "missing_amount": max(record.min_order_value - total, Decimal("0")),
                    "match_score": int(round(float(semantic[position]) * 100)),
                    "semantic_score": float(semantic[position]),
                    "relevance_score": 0.0,
                    "match_reason": (
                        f"{self._match_reason(record, saving)} · "
                        "Khớp qua truy vấn mở rộng"
                        if position in relaxed_match_positions
                        else self._match_reason(record, saving)
                    ),
                    "features": features,
                }
            )

        if items:
            if self._ranker is not None:
                model_scores = self._ranker.predict_proba(
                    np.asarray(feature_rows, dtype=np.float64)
                )[:, 1]
            else:
                model_scores = np.asarray(
                    [self._fallback_score(row) for row in feature_rows],
                    dtype=np.float64,
                )
            if has_search_query:
                semantic_scores = np.asarray(
                    [semantic[position] for position, _ in candidates],
                    dtype=np.float64,
                )
                relevance_scores = (
                    QUERY_SEMANTIC_WEIGHT * semantic_scores
                    + (1.0 - QUERY_SEMANTIC_WEIGHT) * model_scores
                )
            else:
                relevance_scores = model_scores
            for item, score in zip(items, relevance_scores):
                item["relevance_score"] = float(score)

        items.sort(
            key=lambda item: (
                -item["relevance_score"],
                -item["estimated_saving"],
                item["title"].casefold(),
            )
        )
        for item in items:
            item.pop("features")
        eligible = [item for item in items if item["is_eligible"]]
        buy_more = [
            item
            for item in items
            if not item["is_eligible"]
            and total > 0
            and item["min_order_value"] <= total * MAX_BUY_MORE_RATIO
        ]
        return {
            "page_type": page_type,
            "cart_total": total,
            "total_matches": len(items),
            "eligible_count": len(eligible),
            "buy_more_count": len(buy_more),
            "matches": items[offset : offset + limit],
            "eligible_vouchers": eligible[:limit],
            "buy_more_vouchers": buy_more[:limit],
        }

    def bootstrap_training_data(self) -> tuple[np.ndarray, np.ndarray]:
        """Create labeled examples from real voucher fields for cold start."""
        index = self._get_index()
        if not index.records or (
            index.vectorizer is None and index.embedding_model is None
        ):
            raise RuntimeError("Cannot bootstrap a ranker without active vouchers.")

        training_pairs = [
            (position, query)
            for position, record in enumerate(index.records)
            for query in (record.content, record.category_name or record.content)
        ]
        semantic_scores = self._semantic_scores_for_pairs(
            index,
            [query for _, query in training_pairs],
            [position for position, _ in training_pairs],
        )
        examples: list[list[float]] = []
        labels: list[int] = []
        score_index = 0
        for position, record in enumerate(index.records):
            queries = (record.content, record.category_name or record.content)
            for query_text in queries:
                semantic_score = float(semantic_scores[score_index])
                score_index += 1
                totals = (
                    max(record.min_order_value, Decimal("100000")),
                    max(record.min_order_value * Decimal("0.8"), Decimal("1")),
                )
                for total in totals:
                    saving = estimate_saving(
                        record.discount_type,
                        record.discount_value,
                        record.max_discount,
                        total,
                    )
                    features = feature_vector(
                        semantic_score=semantic_score,
                        saving=saving,
                        cart_total=total,
                        normalized_saving=(
                            min(float(saving / total), 1.0) if total > 0 else 0.0
                        ),
                        expiry_date=record.expiry_date,
                        percentage_used=record.percentage_used,
                        min_order_value=record.min_order_value,
                        now=datetime.now(timezone.utc),
                    )
                    examples.append(features)
                    positive = (
                        semantic_score >= MIN_QUERY_SEMANTIC_SCORE
                        and features[5] >= 0.3
                        and (features[1] >= 0.01 or record.discount_type == "FREE_SHIPPING")
                    )
                    labels.append(int(positive))
                examples.append(
                    feature_vector(
                        semantic_score=0.0,
                        saving=Decimal("0.00"),
                        cart_total=Decimal("0.00"),
                        normalized_saving=0.0,
                        expiry_date=record.expiry_date,
                        percentage_used=record.percentage_used,
                        min_order_value=record.min_order_value,
                        now=datetime.now(timezone.utc),
                    )
                )
                labels.append(0)
        return np.asarray(examples, dtype=np.float64), np.asarray(labels, dtype=np.int64)

    def interaction_training_data(
        self, interactions: Sequence[UserInteraction]
    ) -> tuple[np.ndarray, np.ndarray]:
        index = self._get_index()
        by_id = {
            record.id: (position, record)
            for position, record in enumerate(index.records)
        }
        selected = []
        for interaction in interactions:
            target = by_id.get(str(interaction.voucher_id))
            if target is None:
                continue
            position, record = target
            selected.append(
                (
                    interaction,
                    position,
                    record,
                    interaction.product_title or record.content,
                )
            )

        semantic_scores = self._semantic_scores_for_pairs(
            index,
            [query for _, _, _, query in selected],
            [position for _, position, _, _ in selected],
        )
        examples: list[list[float]] = []
        labels: list[int] = []
        now = datetime.now(timezone.utc)
        for (
            (interaction, position, record, _),
            semantic_score,
        ) in zip(selected, semantic_scores):
            total = _decimal(interaction.cart_total)
            savings = [
                estimate_saving(
                    candidate.discount_type,
                    candidate.discount_value,
                    candidate.max_discount,
                    total,
                )
                for candidate in index.records
            ]
            minimum, maximum = min(savings), max(savings)
            saving = savings[position]
            normalized_saving = (
                float((saving - minimum) / (maximum - minimum))
                if maximum > minimum
                else (1.0 if maximum > 0 else 0.0)
            )
            examples.append(
                feature_vector(
                    semantic_score=semantic_score,
                    saving=saving,
                    cart_total=total,
                    normalized_saving=normalized_saving,
                    expiry_date=record.expiry_date,
                    percentage_used=record.percentage_used,
                    min_order_value=record.min_order_value,
                    now=now,
                )
            )
            labels.append(
                int(interaction.action_type in {"COPY_CODE", "CLICK_LINK"})
            )
        return np.asarray(examples, dtype=np.float64), np.asarray(labels, dtype=np.int64)


def train_ranker(
    examples: np.ndarray,
    labels: np.ndarray,
    artifact_path: Path = ARTIFACT_PATH,
) -> int:
    """Fit and atomically persist a LogisticRegression ranker."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    if examples.ndim != 2 or examples.shape[1] != len(FEATURE_NAMES):
        raise ValueError("Training examples do not match the feature schema.")
    if len(labels) != len(examples) or len(set(labels.tolist())) < 2:
        raise ValueError("Training requires aligned examples with both label classes.")
    model = make_pipeline(
        StandardScaler(),
        LogisticRegression(
            class_weight="balanced",
            max_iter=1000,
            random_state=42,
        ),
    )
    model.fit(examples, labels)
    artifact_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = artifact_path.with_suffix(".joblib.tmp")
    joblib.dump(
        {
            "model": model,
            "feature_names": FEATURE_NAMES,
            "trained_at": datetime.now(timezone.utc).isoformat(),
            "training_rows": int(len(labels)),
        },
        temporary_path,
    )
    temporary_path.replace(artifact_path)
    return int(len(labels))
