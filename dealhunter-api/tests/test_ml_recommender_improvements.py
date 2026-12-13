"""Tests for upgraded ONNX/E5 semantic retrieval, caching, and HistGB ranker."""

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import joblib
import numpy as np
from sqlalchemy.pool import StaticPool

from api.extensions import db
from api.factory import create_app
from api.ml.recommender import (
    ONNX_CACHE_DIR,
    VoucherRecommender,
    _calibrate_embedding_scores,
    _infer_query_category,
    normalize_and_expand_query,
    train_ranker,
)
from api.models import Platform, UserInteraction, Voucher


def _has_cached_e5_onnx() -> bool:
    model_dir = ONNX_CACHE_DIR / "models--intfloat--multilingual-e5-small"
    return model_dir.exists() and any(model_dir.rglob("model.onnx"))


class RecommenderImprovementsTests(unittest.TestCase):
    def setUp(self):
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
            }
        )
        self.app = self.api.app
        with self.app.app_context():
            db.create_all()
            self.shopee = Platform(name="Shopee", slug="shopee", status="ACTIVE")
            db.session.add(self.shopee)
            db.session.flush()
            self.shopee_id = self.shopee.id
            db.session.commit()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()
            db.engine.dispose()

    def _voucher(
        self,
        key: str,
        title: str,
        *,
        description: str = "Ưu đãi voucher",
        category_name: str = "Other",
        discount_type: str = "FIXED_AMOUNT",
        discount_value: str = "20000",
        minimum: str = "100000",
    ) -> Voucher:
        return Voucher(
            platform_id=self.shopee_id,
            dedup_key=key,
            title=title,
            description=description,
            category_name=category_name,
            discount_type=discount_type,
            discount_value=Decimal(discount_value),
            min_order_value=Decimal(minimum),
            status="ACTIVE",
            expiry_date=datetime.now(timezone.utc) + timedelta(days=5),
        )

    def test_abbreviations_and_unaccented_category_inference(self):
        self.assertIn("kem chống nắng", normalize_and_expand_query("kcn da dầu"))
        self.assertIn("sữa rửa mặt", normalize_and_expand_query("srm dịu nhẹ"))
        self.assertIn("điện thoại", normalize_and_expand_query("dt samsung"))
        self.assertEqual(_infer_query_category("quan dai nam"), "Thời trang nam")
        self.assertEqual(
            _infer_query_category("op lung iphone"), "Phụ kiện điện thoại"
        )

    def test_unaccented_query_and_single_brand_match_in_tfidf(self):
        with self.app.app_context():
            db.session.add_all(
                [
                    self._voucher(
                        "haigo",
                        "[Haigo Store] Ốp lưng iPhone kính cường lực giảm 20%",
                        description="Phụ kiện bảo vệ điện thoại",
                    ),
                    self._voucher(
                        "baseus",
                        "[Baseus Official] Cáp sạc nhanh Type-C tai nghe bluetooth",
                        description="Phụ kiện công nghệ chính hãng",
                    ),
                    self._voucher(
                        "fashion",
                        "[Coolmate Official] Quần dài nam kaki áo thun nam",
                        description="Thời trang nam cao cấp",
                    ),
                ]
            )
            db.session.commit()

            with tempfile.TemporaryDirectory() as tmpdir:
                rec = VoucherRecommender(
                    artifact_path=Path(tmpdir) / "ranker.joblib",
                    embedding_cache_path=Path(tmpdir) / "emb.joblib",
                    semantic_backend="tfidf",
                )
                unaccented = rec.recommend(
                    query="op lung kinh cuong luc", cart_total=200000, limit=5
                )
                self.assertGreaterEqual(unaccented["total_matches"], 1)
                self.assertIn(
                    "Haigo Store", unaccented["matches"][0]["title"]
                )

                brand = rec.recommend(
                    query="Baseus", cart_total=200000, limit=5
                )
                self.assertGreaterEqual(brand["total_matches"], 1)
                self.assertIn("Baseus Official", brand["matches"][0]["title"])

                brand_in_query = rec.recommend(
                    query="cáp sạc baseus type c", cart_total=200000, limit=5
                )
                self.assertGreaterEqual(brand_in_query["total_matches"], 1)
                self.assertIn(
                    "Baseus Official", brand_in_query["matches"][0]["title"]
                )

    def test_query_lru_cache_avoids_recomputing_pagination_scores(self):
        with self.app.app_context():
            db.session.add_all(
                [
                    self._voucher(f"v-{idx}", f"Ốp lưng điện thoại mẫu {idx}")
                    for idx in range(8)
                ]
            )
            db.session.commit()

            with tempfile.TemporaryDirectory() as tmpdir:
                rec = VoucherRecommender(
                    artifact_path=Path(tmpdir) / "ranker.joblib",
                    embedding_cache_path=Path(tmpdir) / "emb.joblib",
                    semantic_backend="tfidf",
                )
                with patch.object(
                    rec, "_semantic_scores", wraps=rec._semantic_scores
                ) as spy:
                    page1 = rec.recommend(query="ốp lưng", limit=6, offset=0)
                    page2 = rec.recommend(query="ốp lưng", limit=6, offset=6)
                    self.assertEqual(len(page1["matches"]), 6)
                    self.assertEqual(len(page2["matches"]), 2)
                    self.assertEqual(spy.call_count, 1)

    def test_e5_calibration_separates_unrelated_and_relevant_scores(self):
        raw = np.array([0.80, 0.83, 0.885, 0.94, 0.96], dtype=np.float64)
        cal = _calibrate_embedding_scores(raw, "intfloat/multilingual-e5-small")
        np.testing.assert_allclose(
            cal, [0.0, 0.0, 0.5, 1.0, 1.0], atol=1e-5
        )

    def test_histgb_ranker_and_interaction_training_work(self):
        with self.app.app_context():
            v1 = self._voucher(
                "v1",
                "[Baseus Official] Tai nghe bluetooth giảm 30K",
                discount_value="30000",
            )
            v2 = self._voucher(
                "v2",
                "[Owen Fashion] Áo sơ mi nam giảm 10K",
                discount_value="10000",
            )
            db.session.add_all([v1, v2])
            db.session.flush()
            interactions = [
                UserInteraction(
                    session_id="s1",
                    voucher_id=v1.id,
                    product_title="Tai nghe không dây",
                    cart_total=Decimal("200000"),
                    action_type="COPY_CODE",
                ),
                UserInteraction(
                    session_id="s2",
                    voucher_id=v2.id,
                    product_title="Tai nghe không dây",
                    cart_total=Decimal("200000"),
                    action_type="VIEW",
                ),
            ]
            db.session.add_all(interactions)
            db.session.commit()

            with tempfile.TemporaryDirectory() as tmpdir:
                art_path = Path(tmpdir) / "ranker.joblib"
                rec = VoucherRecommender(
                    artifact_path=art_path,
                    embedding_cache_path=Path(tmpdir) / "emb.joblib",
                    semantic_backend="tfidf",
                )
                bx, by = rec.bootstrap_training_data()
                self.assertEqual(bx.shape[1], 6)
                self.assertEqual(set(by.tolist()), {0, 1})
                rows = train_ranker(bx, by, art_path)
                self.assertEqual(rows, len(by))
                saved = joblib.load(art_path)
                self.assertEqual(
                    saved["model_type"], "HistGradientBoostingClassifier"
                )

                ix, iy = rec.interaction_training_data(interactions)
                self.assertEqual(ix.shape, (2, 6))
                self.assertEqual(iy.tolist(), [1, 0])

    @unittest.skipUnless(
        _has_cached_e5_onnx(), "E5-small ONNX model not cached locally"
    )
    def test_onnx_e5_backend_runs_end_to_end_accurately(self):
        with self.app.app_context():
            db.session.add_all(
                [
                    self._voucher(
                        "e5-audio",
                        "[SoundPEATS Official] Tai nghe không dây chống ồn giảm 15%",
                        discount_type="PERCENTAGE",
                        discount_value="15",
                    ),
                    self._voucher(
                        "e5-sunscreen",
                        "[La Roche-Posay] Kem chống nắng sữa rửa mặt da dầu giảm 60K",
                        discount_value="60000",
                    ),
                    self._voucher(
                        "e5-menswear",
                        "[Coolmate Official] Quần dài nam kaki áo thun nam giảm 40K",
                        discount_value="40000",
                    ),
                ]
            )
            db.session.commit()

            with tempfile.TemporaryDirectory() as tmpdir:
                rec = VoucherRecommender(
                    artifact_path=Path(tmpdir) / "ranker.joblib",
                    embedding_cache_path=Path(tmpdir) / "emb.joblib",
                    semantic_backend="onnx",
                )
                rec.rebuild_index()
                self.assertEqual(rec.active_semantic_backend, "onnx")

                res1 = rec.recommend(query="kcn cho da dầu", cart_total=250000)
                self.assertGreaterEqual(res1["total_matches"], 1)
                self.assertIn("La Roche-Posay", res1["matches"][0]["title"])

                res2 = rec.recommend(
                    query="tai nghe ko day", cart_total=250000
                )
                self.assertGreaterEqual(res2["total_matches"], 1)
                self.assertIn("SoundPEATS", res2["matches"][0]["title"])

    @unittest.skipUnless(
        _has_cached_e5_onnx(), "E5-small ONNX model not cached locally"
    )
    def test_food_query_excludes_dress_phone_and_generic_vouchers(self):
        with self.app.app_context():
            db.session.add_all(
                [
                    self._voucher(
                        "food",
                        "[Phú Quý Food - Sỉ Đồ Ăn Vặt]-Giảm 20%-tối đa 20,000 VNĐ cho đơn tối thiểu 99,000 VNĐ",
                        discount_type="PERCENTAGE",
                        discount_value="20",
                        minimum="99000",
                    ),
                    self._voucher(
                        "generic-short",
                        "[Mai Lee House]-Giảm 5",
                        discount_value="5",
                        minimum="229000",
                    ),
                    self._voucher(
                        "kids-dress",
                        "[Nhật Hà Kids - Váy Xinh Cho Bé]-Giảm 30,000 VNĐ cho đơn tối thiểu 0 VNĐ",
                        discount_value="30000",
                        minimum="0",
                    ),
                    self._voucher(
                        "openwater",
                        "[openwaterc.vn]-Giảm ngay ₫6.000 cho đơn hàng từ ₫200.000",
                        discount_value="6000",
                        minimum="200000",
                    ),
                    self._voucher(
                        "decal",
                        "[Tổng kho sỉ lẻ decal Mividecor]-Giảm ngay ₫7.000 cho đơn hàng từ ₫250.000",
                        discount_value="7000",
                        minimum="250000",
                    ),
                    self._voucher(
                        "phone",
                        "[Samsung Official]-Giảm 500,000 VNĐ điện thoại smartphone",
                        discount_value="500000",
                        minimum="5000000",
                    ),
                ]
            )
            db.session.commit()

            with tempfile.TemporaryDirectory() as tmpdir:
                rec = VoucherRecommender(
                    artifact_path=Path(tmpdir) / "ranker.joblib",
                    embedding_cache_path=Path(tmpdir) / "emb.joblib",
                    semantic_backend="onnx",
                )
                res = rec.recommend(query="đồ ăn", cart_total=0, limit=10)
                titles = [m["title"] for m in res["matches"]]
                self.assertEqual(
                    titles,
                    [
                        "[Phú Quý Food - Sỉ Đồ Ăn Vặt]-Giảm 20%-tối đa 20,000 VNĐ cho đơn tối thiểu 99,000 VNĐ"
                    ],
                )


if __name__ == "__main__":
    unittest.main()
