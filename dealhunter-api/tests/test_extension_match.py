"""Tests for the public Chrome-extension voucher matching endpoint."""

import unittest
import unicodedata
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from tempfile import TemporaryDirectory
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from api.extensions import db
from api.factory import create_app
from api.ml.recommender import (
    VoucherRecommender,
    _infer_category,
    _relax_query,
    normalize_and_expand_query,
    train_ranker,
)
from api.models import Platform, Voucher
from sqlalchemy.pool import StaticPool


class ExtensionMatchTests(unittest.TestCase):
    def setUp(self):
        self.backend_env = patch.dict(
            "os.environ",
            {"DEALHUNTER_SEMANTIC_BACKEND": "tfidf"},
        )
        self.backend_env.start()
        self.api = create_app(
            {
                "TESTING": True,
                "AUTO_CREATE_DB": False,
                "JWT_SECRET_KEY": "test-only-signing-key-that-is-at-least-32-bytes-long",
                "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
                "SQLALCHEMY_ENGINE_OPTIONS": {
                    "connect_args": {"check_same_thread": False},
                    "poolclass": StaticPool,
                },
                "CHROME_EXTENSION_ORIGINS": [
                    "chrome-extension://productionextensionid123456789012",
                ],
            }
        )
        self.app = self.api.app
        self.client = self.api.test_client()
        with self.app.app_context():
            db.create_all()
            self.shopee = Platform(name="Shopee", slug="shopee", status="ACTIVE")
            self.tiki = Platform(name="Tiki", slug="tiki", status="ACTIVE")
            db.session.add_all([self.shopee, self.tiki])
            db.session.flush()
            self.shopee_id = self.shopee.id
            self.tiki_id = self.tiki.id
            db.session.commit()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()
            db.engine.dispose()
        self.backend_env.stop()

    def _voucher(
        self,
        key,
        title,
        *,
        platform_id=None,
        discount_type="FIXED_AMOUNT",
        discount_value="10000",
        minimum="0",
        max_discount=None,
        status="ACTIVE",
        expiry_delta=timedelta(days=2),
        description="Ốp iphone Haigo",
    ):
        return Voucher(
            platform_id=platform_id or self.shopee_id,
            dedup_key=key,
            title=title,
            description=description,
            category_name="Ốp điện thoại",
            discount_type=discount_type,
            discount_value=Decimal(discount_value),
            min_order_value=Decimal(minimum),
            max_discount=(
                Decimal(max_discount) if max_discount is not None else None
            ),
            status=status,
            expiry_date=datetime.now(timezone.utc) + expiry_delta,
        )

    def _request_body(self, **overrides):
        body = {
            "url": "https://shopee.vn/product/123/456",
            "page_type": "PRODUCT",
            "product_title": "Ốp lưng Haigo Case cho iPhone",
            "shop_name": "Haigo Store",
            "cart_total": 200000,
        }
        body.update(overrides)
        return body

    def test_returns_eligible_and_near_minimum_vouchers_ranked_by_savings(self):
        with self.app.app_context():
            db.session.add_all(
                [
                    self._voucher(
                        "haigo-percent",
                        "Haigo Case giảm 20%",
                        discount_type="PERCENTAGE",
                        discount_value="20",
                        minimum="100000",
                        max_discount="50000",
                    ),
                    self._voucher(
                        "haigo-fixed",
                        "Haigo Case giảm 30.000đ",
                        discount_value="30000",
                        minimum="100000",
                    ),
                    self._voucher(
                        "haigo-near",
                        "Haigo Case giảm 30%",
                        discount_type="PERCENTAGE",
                        discount_value="30",
                        minimum="240000",
                    ),
                    self._voucher(
                        "haigo-too-far",
                        "Haigo Case giảm 50%",
                        discount_type="PERCENTAGE",
                        discount_value="50",
                        minimum="270000",
                    ),
                    self._voucher(
                        "haigo-expired",
                        "Haigo Case voucher hết hạn",
                        expiry_delta=timedelta(seconds=-1),
                    ),
                    self._voucher(
                        "haigo-inactive",
                        "Haigo Case voucher ngừng hoạt động",
                        status="INACTIVE",
                    ),
                    self._voucher(
                        "tiki-haigo",
                        "Haigo Case Tiki",
                        platform_id=self.tiki_id,
                    ),
                ]
            )
            db.session.commit()

        response = self.client.post(
            "/api/v1/extension/match-vouchers",
            json=self._request_body(),
        )

        self.assertEqual(response.status_code, 200, response.json())
        payload = response.json()
        self.assertTrue(payload["success"])
        data = payload["data"]
        self.assertEqual(data["page_type"], "PRODUCT")
        self.assertEqual(
            [item["title"] for item in data["eligible_vouchers"]],
            ["Haigo Case giảm 20%", "Haigo Case giảm 30.000đ"],
        )
        self.assertEqual(data["eligible_vouchers"][0]["estimated_saving"], 40000.0)
        self.assertEqual(
            [item["title"] for item in data["buy_more_vouchers"]],
            ["Haigo Case giảm 30%"],
        )
        self.assertEqual(data["buy_more_vouchers"][0]["missing_amount"], 40000.0)
        self.assertIn("Haigo Case giảm 50%", [item["title"] for item in data["matches"]])
        self.assertNotIn(
            "Haigo Case voucher hết hạn",
            [item["title"] for item in data["matches"]],
        )
        self.assertNotIn(
            "Haigo Case Tiki", [item["title"] for item in data["matches"]]
        )

    def test_percentage_saving_respects_max_discount(self):
        with self.app.app_context():
            db.session.add(
                self._voucher(
                    "haigo-capped",
                    "Haigo Case giảm 50%",
                    discount_type="PERCENTAGE",
                    discount_value="50",
                    minimum="0",
                    max_discount="25000",
                )
            )
            db.session.commit()

        response = self.client.post(
            "/api/v1/extension/match-vouchers",
            json=self._request_body(),
        )

        self.assertEqual(response.status_code, 200, response.json())
        self.assertEqual(
            response.json()["data"]["matches"][0]["estimated_saving"], 25000.0
        )

    def test_cart_without_shop_name_does_not_match_using_product_title(self):
        with self.app.app_context():
            db.session.add(
                self._voucher(
                    "unrelated",
                    "[FEMARI Phụ Kiện Ô TÔ Cao Cấp] Giảm 16%",
                    description="Phụ kiện xe hơi cao cấp",
                )
            )
            db.session.commit()

        response = self.client.post(
            "/api/v1/extension/match-vouchers",
            json=self._request_body(
                url="https://shopee.vn/cart",
                page_type="CART",
                product_title="Ô TÔ Cao Cấp",
                shop_name=None,
                cart_total=330650,
            ),
        )

        self.assertEqual(response.status_code, 200, response.json())
        data = response.json()["data"]
        self.assertEqual(data["total_matches"], 0)
        self.assertEqual(data["matches"], [])
        self.assertEqual(data["eligible_vouchers"], [])

    def test_cart_context_matches_the_cart_shop_not_an_unrelated_shop(self):
        with self.app.app_context():
            db.session.add_all(
                [
                    self._voucher(
                        "sandbox",
                        "[SandBox Official] Giảm 15%",
                        discount_type="PERCENTAGE",
                        discount_value="15",
                        minimum="150000",
                        max_discount="60000",
                        description="Đơn tối thiểu 150.000 VNĐ",
                    ),
                    self._voucher(
                        "sandbox-second",
                        "[SandBox Official] Giảm 100.000 VNĐ",
                    ),
                    self._voucher(
                        "femari",
                        "[FEMARI Phụ Kiện Ô TÔ Cao Cấp] Giảm 16%",
                        description="Phụ kiện xe hơi cao cấp",
                    ),
                    self._voucher(
                        "angels-liquid",
                        "[Angel's Liquid Official Store] Giảm 150.000 VNĐ",
                    ),
                    self._voucher(
                        "bom-cosmetics",
                        "[B.O.M Cosmetics Official Store] Giảm 5%",
                        discount_type="PERCENTAGE",
                        discount_value="5",
                    ),
                ]
            )
            db.session.commit()

        response = self.client.post(
            "/api/v1/extension/match-vouchers",
            json=self._request_body(
                url="https://shopee.vn/cart",
                page_type="CART",
                product_title=(
                    "product image Đồ bộ nữ SANDBOX bộ pijama nữ "
                    "chất liệu Tuyết Nhung cao cấp"
                ),
                shop_name="SandBox Official",
                cart_total=330650,
            ),
        )

        self.assertEqual(response.status_code, 200, response.json())
        data = response.json()["data"]
        self.assertEqual(data["total_matches"], 2)
        self.assertEqual(
            {item["title"] for item in data["matches"]},
            {
                "[SandBox Official] Giảm 100.000 VNĐ",
                "[SandBox Official] Giảm 15%",
            },
        )

    def test_vietnamese_shop_name_matches_voucher(self):
        with self.app.app_context():
            db.session.add(
                self._voucher(
                    "nhac-cu-tien-dat",
                    "[Nhạc cụ Tiến Đạt] Giảm 5%",
                    discount_type="PERCENTAGE",
                    discount_value="5",
                )
            )
            db.session.commit()

        response = self.client.post(
            "/api/v1/extension/match-vouchers",
            json=self._request_body(
                url="https://shopee.vn/cart",
                page_type="CART",
                product_title=None,
                shop_name=unicodedata.normalize("NFD", "Nhạc cụ Tiến Đạt"),
                cart_total=899000,
            ),
        )

        self.assertEqual(response.status_code, 200, response.json())
        data = response.json()["data"]
        self.assertEqual(data["total_matches"], 1)
        self.assertEqual(
            data["matches"][0]["title"],
            "[Nhạc cụ Tiến Đạt] Giảm 5%",
        )

    def test_recommend_endpoint_returns_semantic_and_hybrid_scores(self):
        with self.app.app_context():
            db.session.add(
                self._voucher(
                    "haigo-recommend",
                    "Mã giảm giá ốp lưng Haigo cho iPhone",
                    description="Ưu đãi ốp điện thoại",
                )
            )
            db.session.commit()

        response = self.client.post(
            "/api/v1/recommend",
            json={
                "query": "ốp điện thoại Haigo",
                "cart_total": 200000,
                "page_type": "PRODUCT",
                "platform_slug": "shopee",
            },
        )

        self.assertEqual(response.status_code, 200, response.json())
        data = response.json()["data"]
        self.assertEqual(data["total_matches"], 1)
        item = data["matches"][0]
        self.assertGreater(item["semantic_score"], 0)
        self.assertGreaterEqual(item["relevance_score"], 0)
        self.assertLessEqual(item["relevance_score"], 1)
        self.assertTrue(item["match_reason"])

    def test_query_filters_weak_matches_and_reclassifies_other_categories(self):
        with self.app.app_context():
            menswear = self._voucher(
                "menswear",
                "[Quần lót nam boxer - Primus] Giảm 25.000 VNĐ",
                description="Ưu đãi voucher",
                discount_value="25000",
            )
            menswear.category_name = "Other"
            ao_dai = self._voucher(
                "ao-dai",
                "[Áo dài ECONICE] Giảm 10%",
                description=(
                    "Ưu đãi voucher [Áo dài ECONICE] "
                    "[Áo dài ECONICE] Giảm 10%"
                ),
                discount_type="PERCENTAGE",
                discount_value="10",
            )
            ao_dai.category_name = "Other"
            db.session.add_all([menswear, ao_dai])
            db.session.commit()

        response = self.client.post(
            "/api/v1/recommend",
            json={"query": "quần dài nam", "cart_total": 0, "limit": 10},
        )

        self.assertEqual(response.status_code, 200, response.json())
        data = response.json()["data"]
        self.assertEqual(data["total_matches"], 1)
        item = data["matches"][0]
        self.assertEqual(item["title"], "[Quần lót nam boxer - Primus] Giảm 25.000 VNĐ")
        self.assertEqual(item["category_name"], "Thời trang nam")
        self.assertIn("Khớp ngành hàng Thời trang nam", item["match_reason"])
        self.assertGreaterEqual(item["semantic_score"], 0.28)
        self.assertGreater(item["relevance_score"], 0)
        self.assertEqual(item["estimated_saving"], 25000.0)

        with self.app.app_context():
            index = self.app.extensions["voucher_recommender"]._get_index()
            self.assertEqual(index.vectorizer.ngram_range, (1, 3))
            self.assertNotIn("other", index.vectorizer.vocabulary_)

    def test_zero_cart_uses_reference_total_and_zero_cap_means_unlimited(self):
        with self.app.app_context():
            db.session.add_all(
                [
                    self._voucher(
                        "uncapped-percent",
                        "Ốp điện thoại giảm 10%",
                        discount_type="PERCENTAGE",
                        discount_value="10",
                        max_discount="0",
                        minimum="0",
                    ),
                    self._voucher(
                        "uncapped-percent-minimum",
                        "Ốp điện thoại giảm 10% đơn lớn",
                        discount_type="PERCENTAGE",
                        discount_value="10",
                        max_discount="0",
                        minimum="500000",
                    ),
                ]
            )
            db.session.commit()

        response = self.client.post(
            "/api/v1/recommend",
            json={"query": "ốp điện thoại", "cart_total": 0, "limit": 10},
        )

        self.assertEqual(response.status_code, 200, response.json())
        items = {
            item["title"]: item for item in response.json()["data"]["matches"]
        }
        self.assertEqual(
            items["Ốp điện thoại giảm 10%"]["estimated_saving"], 15000.0
        )
        self.assertEqual(
            items["Ốp điện thoại giảm 10% đơn lớn"]["estimated_saving"],
            50000.0,
        )
        self.assertFalse(items["Ốp điện thoại giảm 10%"]["is_eligible"])

    def test_semantic_score_outweighs_discount_when_searching(self):
        class EqualProbabilityRanker:
            def predict_proba(self, features):
                return np.tile([[0.5, 0.5]], (len(features), 1))

        with self.app.app_context():
            low_match = self._voucher(
                "low-match",
                "Voucher giảm 100.000 VNĐ",
                discount_value="100000",
            )
            high_match = self._voucher(
                "high-match",
                "Voucher giảm 1.000 VNĐ",
                discount_value="1000",
            )
            db.session.add_all([low_match, high_match])
            db.session.commit()
            recommender = self.app.extensions["voucher_recommender"]
            index = recommender._get_index()
            semantic_scores = np.asarray(
                [
                    0.3 if record.id == str(low_match.id) else 0.8
                    for record in index.records
                ]
            )
            recommender._ranker = EqualProbabilityRanker()

            with patch.object(
                recommender,
                "_search_semantic_scores",
                return_value=semantic_scores,
            ):
                result = recommender.recommend(
                    query="quần dài nam",
                    cart_total=200000,
                    page_type="OTHER",
                    limit=10,
                )

        self.assertEqual(
            result["matches"][0]["title"], "Voucher giảm 1.000 VNĐ"
        )
        self.assertGreater(
            result["matches"][0]["relevance_score"],
            result["matches"][1]["relevance_score"],
        )

    def test_query_normalization_expands_abbreviations_and_relaxes_modifiers(self):
        expanded = normalize_and_expand_query("tai nghe ko dây")
        self.assertIn("tai nghe không dây", expanded)
        self.assertIn("phụ kiện điện thoại thiết bị điện tử", expanded)
        self.assertEqual(_relax_query("quần dài nam cao cấp"), "quần nam")
        self.assertEqual(_relax_query("áo dài"), "áo dài")

    def test_sparse_primary_results_are_augmented_from_relaxed_query(self):
        with self.app.app_context():
            db.session.add_all(
                [
                    self._voucher(f"relax-{index}", f"Voucher {index}")
                    for index in range(4)
                ]
            )
            db.session.commit()
            recommender = self.app.extensions["voucher_recommender"]
            index = recommender._get_index()
            primary_scores = np.zeros(len(index.records))
            relaxed_scores = np.full(len(index.records), 0.4)
            primary_scores[0] = 0.5
            relaxed_scores[0] = 0.5

            with patch.object(
                recommender,
                "_search_semantic_scores",
                side_effect=[primary_scores, relaxed_scores],
            ):
                result = recommender.recommend(
                    query="quần dài nam cao cấp",
                    cart_total=100000,
                    limit=10,
                )

        self.assertEqual(result["total_matches"], 4)
        relaxed_items = [
            item
            for item in result["matches"]
            if "truy vấn mở rộng" in item["match_reason"]
        ]
        self.assertEqual(len(relaxed_items), 3)

    def test_recommendation_offset_returns_six_item_pages(self):
        with self.app.app_context():
            db.session.add_all(
                [
                    self._voucher(
                        f"page-{index}",
                        f"Ốp lưng điện thoại voucher {index}",
                    )
                    for index in range(8)
                ]
            )
            db.session.commit()

        first_page = self.client.post(
            "/api/v1/recommend",
            json={"query": "ốp lưng", "limit": 6, "offset": 0},
        )
        second_page = self.client.post(
            "/api/v1/recommend",
            json={"query": "ốp lưng", "limit": 6, "offset": 6},
        )

        self.assertEqual(first_page.status_code, 200, first_page.json())
        self.assertEqual(second_page.status_code, 200, second_page.json())
        first_data = first_page.json()["data"]
        second_data = second_page.json()["data"]
        self.assertEqual(first_data["total_matches"], 8)
        self.assertEqual(second_data["total_matches"], 8)
        self.assertEqual(len(first_data["matches"]), 6)
        self.assertEqual(len(second_data["matches"]), 2)
        self.assertFalse(
            {item["id"] for item in first_data["matches"]}
            & {item["id"] for item in second_data["matches"]}
        )

    def test_embedding_index_cache_is_reused_and_missing_backend_falls_back(self):
        class FakeSentenceTransformer:
            instances = []

            def __init__(self, model_name, **kwargs):
                self.encode_calls = 0
                self.encoded_lengths = []
                self.instances.append(self)

            def encode(self, texts, **kwargs):
                self.encode_calls += 1
                self.encoded_lengths.append(len(texts))
                return np.tile([1.0, 0.0], (len(texts), 1))

        with self.app.app_context():
            db.session.add(self._voucher("embedding-cache", "Voucher tai nghe"))
            db.session.commit()
            with TemporaryDirectory() as directory:
                root = Path(directory)
                options = {
                    "artifact_path": root / "ranker.joblib",
                    "embedding_cache_path": root / "embeddings.joblib",
                    "semantic_backend": "sentence-transformers",
                }
                fake_module = SimpleNamespace(
                    SentenceTransformer=FakeSentenceTransformer
                )
                with patch(
                    "api.ml.recommender.importlib.import_module",
                    return_value=fake_module,
                ):
                    first = VoucherRecommender(**options)
                    first.rebuild_index()
                    self.assertTrue(options["embedding_cache_path"].is_file())
                    self.assertEqual(FakeSentenceTransformer.instances[-1].encode_calls, 1)
                    first_index = first._get_index()
                    pair_scores = first._semantic_scores_for_pairs(
                        first_index,
                        ["tai nghe", "tai nghe"],
                        [0, 0],
                    )
                    self.assertEqual(pair_scores.shape, (2,))
                    self.assertEqual(
                        FakeSentenceTransformer.instances[-1].encoded_lengths[-1],
                        1,
                    )

                    second = VoucherRecommender(**options)
                    second.rebuild_index()
                    self.assertEqual(FakeSentenceTransformer.instances[-1].encode_calls, 0)
                    self.assertEqual(
                        second.active_semantic_backend,
                        "sentence-transformers",
                    )

        fallback = VoucherRecommender(semantic_backend="sentence-transformers")
        with patch(
            "api.ml.recommender.importlib.import_module",
            side_effect=ImportError("sentence-transformers unavailable"),
        ):
            self.assertIsNone(fallback._get_embedding_model())

    def test_category_rules_cover_common_voucher_categories(self):
        cases = (
            ("[Áo dài ECONICE]", "Thời trang nữ"),
            ("[Quần lót nam boxer]", "Thời trang nam"),
            ("[Ốp lưng điện thoại]", "Phụ kiện điện thoại"),
            ("[Mỹ phẩm dưỡng da]", "Mỹ phẩm"),
            ("Voucher toàn sàn", "Toàn sàn"),
        )
        for title, expected_category in cases:
            with self.subTest(title=title):
                self.assertEqual(
                    _infer_category(title, None, "Other"),
                    expected_category,
                )

    def test_interaction_endpoint_records_copy_action(self):
        with self.app.app_context():
            voucher = self._voucher("interaction", "Voucher ghi log")
            db.session.add(voucher)
            db.session.commit()
            voucher_id = str(voucher.id)

        response = self.client.post(
            "/api/v1/interactions",
            json={
                "session_id": "test-session",
                "voucher_id": voucher_id,
                "product_title": "Sản phẩm kiểm thử",
                "cart_total": 250000,
                "action_type": "COPY_CODE",
            },
        )

        self.assertEqual(response.status_code, 201, response.json())
        payload = response.json()
        self.assertTrue(payload["success"])
        self.assertEqual(payload["data"]["voucher_id"], voucher_id)
        self.assertEqual(payload["data"]["action_type"], "COPY_CODE")

    def test_bootstrap_examples_train_a_ranker_artifact(self):
        with self.app.app_context():
            db.session.add(
                self._voucher(
                    "bootstrap",
                    "Mã giảm giá đàn harmonica",
                    description="Nhạc cụ và phụ kiện âm nhạc",
                )
            )
            db.session.commit()
            recommender = self.app.extensions["voucher_recommender"]
            examples, labels = recommender.bootstrap_training_data()

        self.assertEqual(examples.shape[1], 6)
        self.assertEqual(set(labels.tolist()), {0, 1})
        with TemporaryDirectory() as directory:
            artifact_path = Path(directory) / "ranker.joblib"
            rows = train_ranker(examples, labels, artifact_path)
            self.assertEqual(rows, len(labels))
            self.assertTrue(artifact_path.is_file())

    def test_recommender_reuses_vector_index_for_warm_requests(self):
        with self.app.app_context():
            db.session.add(
                self._voucher(
                    "cached-index",
                    "Voucher nhạc cụ đàn harmonica",
                    description="Nhạc cụ Tiến Đạt",
                )
            )
            db.session.commit()
            recommender = self.app.extensions["voucher_recommender"]

            with patch.object(
                recommender,
                "_active_records",
                wraps=recommender._active_records,
            ) as load_records:
                recommender.recommend(
                    query="nhạc cụ harmonica",
                    cart_total=100000,
                    page_type="OTHER",
                )
                recommender.recommend(
                    query="nhạc cụ harmonica",
                    cart_total=100000,
                    page_type="OTHER",
                )

        self.assertEqual(load_records.call_count, 1)

    def test_rejects_non_shopee_urls(self):
        response = self.client.post(
            "/api/v1/extension/match-vouchers",
            json=self._request_body(url="https://evilshopee.vn/product/123/456"),
        )

        self.assertEqual(response.status_code, 422)
        self.assertIn("detail", response.json())

    def test_cors_allows_chrome_extension_origins_only(self):
        origin = "chrome-extension://abcdefghijklmnopabcdefghijklmnop"
        response = self.client.options(
            "/api/v1/extension/match-vouchers",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        self.assertEqual(
            response.headers.get("Access-Control-Allow-Origin"), origin
        )
        self.assertIn(
            "POST",
            response.headers.get("Access-Control-Allow-Methods", ""),
        )

        rejected = self.client.options(
            "/api/v1/extension/match-vouchers",
            headers={"Origin": "chrome-extension://not-a-chrome-id"},
        )
        self.assertIsNone(rejected.headers.get("Access-Control-Allow-Origin"))

    def test_cors_allows_configured_production_extension_origin(self):
        origin = "chrome-extension://productionextensionid123456789012"
        response = self.client.options(
            "/api/v1/extension/match-vouchers",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        self.assertEqual(
            response.headers.get("Access-Control-Allow-Origin"), origin
        )


if __name__ == "__main__":
    unittest.main()
