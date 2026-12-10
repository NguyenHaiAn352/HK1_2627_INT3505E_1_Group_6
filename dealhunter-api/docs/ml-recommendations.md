# Gợi ý voucher kết hợp học máy

Mã ML nằm trong `src/api/ml/` vì gói ứng dụng của repository này là `api`,
không phải `app`. SentenceTransformer với model
`paraphrase-multilingual-MiniLM-L12-v2` là backend ngữ nghĩa mặc định khi đã
cài PyTorch và `sentence-transformers`; nếu thiếu các dependency này, hệ thống
tự chuyển sang TF-IDF. Ma trận embedding được lưu trong
`src/api/ml/artifacts/voucher_embeddings.joblib`; model tải về được cache cục bộ.
Index và ma trận TF-IDF được lưu trong bộ nhớ trong 60 giây.

Truy vấn được chuẩn hóa các dạng viết tắt phổ biến và mở rộng theo nhóm sản
phẩm/ngành hàng. Voucher có điểm ngữ nghĩa dưới `0.28` bị loại ở lượt tìm chính.
Nếu có dưới 3 kết quả, hệ thống thử lại với truy vấn rút gọn và ghi rõ lý do
trong `match_reason`. Tên shop trong phần `[Tên shop]` ở đầu tiêu đề được tách
khỏi nội dung voucher. Nhãn chung `Other` không được đưa vào văn bản vector hóa;
hệ thống suy luận ngành hàng từ tiêu đề/mô tả nếu có thể. Với tìm kiếm thủ công,
điểm ngữ nghĩa chiếm 60% điểm xếp hạng cuối.

Giao diện gợi ý tải 6 voucher mỗi trang (3 cột, 2 hàng trên màn hình lớn) và
dùng `offset` để chuyển trang.

Khi `cart_total` bằng 0 hoặc không được cung cấp, mức tiết kiệm ước tính dùng
giá trị đơn tham chiếu `max(min_order_value, 150000)`. `max_discount` bằng 0
được hiểu là không giới hạn mức giảm. Trạng thái đủ điều kiện chỉ được xác định
khi có giá trị giỏ hàng thực tế.

## Các tệp

```text
dealhunter-api/
├── alembic/versions/20261210_user_interactions.py
├── docs/ml-recommendations.md
├── src/api/
│   ├── controllers/interactions.py
│   ├── controllers/recommendations.py
│   ├── ml/
│   │   ├── recommender.py
│   │   └── train_bootstrap.py
│   ├── models/user_interaction.py
│   └── services/
│       ├── interaction_service.py
│       └── recommendation_service.py
└── tests/test_extension_match.py
```

## Cài đặt, migration và huấn luyện khởi tạo

Chạy các lệnh sau trong PowerShell từ thư mục `dealhunter-api`. Trước tiên,
hãy cấu hình `DATABASE_URL` trong `.env` để trỏ đến cơ sở dữ liệu PostgreSQL
của nhóm.

```powershell
python -m pip install -r requirements.txt
python -m flask --app manage:app db upgrade
$env:PYTHONPATH = "src"
python -m api.ml.train_bootstrap
```

Khởi động lại backend sau khi huấn luyện để mỗi tiến trình nạp tệp model mới.
Index được tạo ở yêu cầu gợi ý đầu tiên và làm mới khi bộ nhớ đệm hết hạn. Yêu
cầu đầu tiên sau khi tạo lại index có thể mất nhiều thời gian hơn mục tiêu suy
luận khi bộ nhớ đệm còn hiệu lực.

Để huấn luyện lại sau khi đã thu thập ít nhất 50 sự kiện tương tác, bao gồm cả
`VIEW` và hành động tích cực:

```powershell
$env:PYTHONPATH = "src"
python -m api.ml.train_bootstrap --retrain
```

Lịch Celery Beat hiện có cũng chạy huấn luyện lại hằng ngày lúc 01:30 (giờ
Thành phố Hồ Chí Minh) và bỏ qua cho đến khi có ít nhất 50 bản ghi, bao gồm cả
hành động tích cực lẫn tiêu cực. Để lịch này tự động chạy, hãy chạy Celery
worker và Beat như sau:

```powershell
$env:PYTHONPATH = "src"
python -m celery -A api.tasks.celery_app.celery_app worker --pool=solo --loglevel=INFO
python -m celery -A api.tasks.celery_app.celery_app beat --loglevel=INFO
```

## Ví dụ API

### Gợi ý cho ứng dụng web

`POST http://localhost:8000/api/v1/recommend`

```json
{
  "query": "Nhạc cụ Tiến Đạt đàn harmonica",
  "product_title": "Kèn harmonica Suzuki",
  "shop_name": "Nhạc cụ Tiến Đạt",
  "cart_total": 899000,
  "page_type": "PRODUCT",
  "platform_slug": "shopee",
  "limit": 6,
  "offset": 0
}
```

Phản hồi tuân theo cấu trúc envelope chuẩn và bao gồm `relevance_score`,
`semantic_score`, `match_reason`, `estimated_saving`, thông tin đủ điều kiện
áp dụng và tối đa 6 kết quả cho mỗi trang. Tăng `offset` thêm 6 để lấy trang
tiếp theo.

### Gợi ý cho Extension

`POST http://localhost:8000/api/v1/extension/match-vouchers`

```json
{
  "url": "https://shopee.vn/cart",
  "page_type": "CART",
  "product_title": null,
  "shop_name": "Nhạc cụ Tiến Đạt",
  "cart_total": 899000
}
```

### Ghi nhận phản hồi khi sao chép hoặc nhấp vào liên kết

`POST http://localhost:8000/api/v1/interactions`

```json
{
  "session_id": "anonymous-session-uuid",
  "voucher_id": "550e8400-e29b-41d4-a716-446655440002",
  "product_title": "Kèn harmonica Suzuki",
  "cart_total": 899000,
  "action_type": "COPY_CODE"
}
```

`action_type` chấp nhận `VIEW`, `COPY_CODE` hoặc `CLICK_LINK`. Ứng dụng web và
Extension tự tạo mã phiên ẩn danh ở phía máy khách; không cần tài khoản hay
thông tin đăng nhập để ghi nhận thao tác với voucher.

## Backend TF-IDF dự phòng

Lệnh cài đặt dependencies trong phần trên đã bao gồm SentenceTransformer. Chạy
bootstrap sẽ tải model nếu cần, tạo ma trận embedding và lưu cache trước khi
huấn luyện ranker:

```powershell
$env:PYTHONPATH = "src"
python -m api.ml.train_bootstrap
```

Nếu PyTorch hoặc SentenceTransformer không khả dụng, backend sẽ ghi cảnh báo và
dùng TF-IDF. Có thể buộc sử dụng TF-IDF bằng cấu hình sau trước khi khởi động
backend:

```powershell
$env:DEALHUNTER_SEMANTIC_BACKEND = "tfidf"
```

Model được cache tại `%USERPROFILE%\.cache\dealhunter\sentence-transformers`
theo mặc định; đặt `DEALHUNTER_TRANSFORMER_CACHE` để đổi thư mục. Lần đầu tải
model và tạo ma trận embedding có thể lâu hơn các yêu cầu suy luận tiếp theo.
