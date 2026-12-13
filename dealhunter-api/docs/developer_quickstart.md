# DealHunter API - Developer Quickstart

## 1. Giới thiệu

DealHunter API cung cấp REST API phục vụ việc tìm kiếm,
thu thập, lưu trữ và quản lý voucher thương mại điện tử.

Các chức năng chính:

- Authentication và User Management.
- Voucher Search.
- Saved Vouchers.
- User Preferences.
- Notifications.
- Collection Jobs.
- Voucher Recommendations.

## 2. Công nghệ sử dụng

| Thành phần | Công nghệ |
|---|---|
| Backend | Python, Flask, Connexion |
| ORM | SQLAlchemy |
| Database | PostgreSQL |
| Testing database | SQLite in-memory |
| Cache và rate limiting | Redis |
| Authentication | JWT |
| API documentation | OpenAPI, Swagger UI |
| Testing | Pytest |
| Deployment | Docker, Docker Compose |

## 3. Cài đặt môi trường

Yêu cầu:

- Git.
- Python tương thích với requirements.txt.
- Docker Desktop.
- Docker Compose.

Clone repository:

```bash
git clone https://github.com/NguyenHaiAn352/HK1_2627_INT3505E_1_Group_6.git
cd HK1_2627_INT3505E_1_Group_6/dealhunter-api
```

Tạo virtual environment:

```cmd
python -m venv .venv
.venv\Scripts\activate.bat
```

Cài đặt dependencies:

```cmd
python -m pip install -r requirements.txt
```

Tạo file cấu hình:

```cmd
copy .env.example .env
```

## 4. Cấu hình môi trường

Cấu hình các biến cần thiết trong `.env`:

```env
DATABASE_URL=postgresql+psycopg2://USER:PASSWORD@HOST:PORT/DATABASE
SECRET_KEY=CHANGE_TO_A_STRONG_RANDOM_SECRET
JWT_SECRET_KEY=CHANGE_TO_ANOTHER_STRONG_RANDOM_SECRET
AUTO_CREATE_DB=false

RATELIMIT_STORAGE_URI=redis://localhost:56379/2
CELERY_BROKER_URL=redis://localhost:56379/0
CELERY_RESULT_BACKEND=redis://localhost:56379/1
```

Các giá trị trên chỉ là ví dụ cho môi trường local.

Không commit `.env`, database password, JWT secret,
OAuth credentials hoặc access token lên GitHub.

## 5. Khởi động hệ thống

### 5.1. Docker Compose

Tham khảo cấu hình docker-compose.yml
và .env.example hiện tại của repository.

```bash
docker compose up -d --build
```

Kiểm tra:

```bash
docker compose ps
```

Xem log:

```bash
docker compose logs -f web
```

### 5.2. Chạy backend bằng virtual environment

Khởi động PostgreSQL và Redis local
theo cấu hình môi trường.

Thiết lập Python path trên Windows CMD:

```cmd
set PYTHONPATH=src
```

Kiểm tra migration:

```cmd
python -m flask --app manage:app db current
python -m flask --app manage:app db heads
```

Sau khi xác nhận đúng database development:

```cmd
python -m flask --app manage:app db upgrade
```

Khởi động backend:

```cmd
python -m uvicorn manage:connexion_app --host 127.0.0.1 --port 8000
```

Base URL:

```text
http://127.0.0.1:8000
```

## 6. API Documentation

Swagger UI v1:

http://127.0.0.1:8000/api/v1/ui/

Swagger UI v2:

http://127.0.0.1:8000/api/v2/ui/

Developer nên sử dụng OpenAPI specification
để kiểm tra request schema, response schema,
authentication và error codes.

## 7. First API Request

Tìm kiếm voucher bằng API v1:

```cmd
curl -i "http://127.0.0.1:8000/api/v1/vouchers?page=1&page_size=5"
```

Tìm kiếm voucher bằng API v2:

```cmd
curl -i "http://127.0.0.1:8000/api/v2/vouchers?limit=5"
```

Hai endpoint danh sách voucher có thể được truy cập
mà không cần JWT.

## 8. Authentication

Đăng nhập bằng tài khoản đã đăng ký:

```cmd
curl -X POST "http://127.0.0.1:8000/api/v1/auth/login" -H "Content-Type: application/json" -d "{\"email\":\"user@example.com\",\"password\":\"YOUR_PASSWORD\"}"
```

Lấy access token từ response.

Sử dụng access token với protected endpoint:

```cmd
curl -i "http://127.0.0.1:8000/api/v1/saved-vouchers" -H "Authorization: Bearer YOUR_ACCESS_TOKEN"
```

Khi access token hết hạn, sử dụng refresh endpoint
theo OpenAPI specification hoặc đăng nhập lại.

Không truyền access token qua query parameter.

## 9. Voucher Search

Tìm voucher theo keyword:

```cmd
curl "http://127.0.0.1:8000/api/v1/vouchers?q=shopee&page=1&page_size=5"
```

Tìm voucher có mức giảm tối thiểu:

```cmd
curl "http://127.0.0.1:8000/api/v2/vouchers?min_discount=50000&limit=5"
```

Các bộ lọc được hỗ trợ:

| Parameter | Ý nghĩa |
|---|---|
| q | Từ khóa |
| platform_id | Nền tảng |
| status | Trạng thái voucher |
| discount_type | Loại giảm giá |
| min_discount | Mức giảm tối thiểu |
| max_min_order | Giới hạn giá trị đơn hàng tối thiểu |

## 10. Pagination

### V1

```http
GET /api/v1/vouchers?page=1&page_size=5
GET /api/v1/vouchers?page=2&page_size=5
```

Client sử dụng page, page_size và total
để quản lý danh sách.

### V2

Request đầu tiên:

```http
GET /api/v2/vouchers?limit=5
```

Lấy next_cursor từ response.

Request tiếp theo:

```http
GET /api/v2/vouchers?limit=5&cursor=<next_cursor>
```

Dừng khi has_more bằng false.

Nếu thay đổi bộ lọc, bắt đầu lại mà không gửi cursor.

### Python example

```python
import json
from urllib.parse import urlencode
from urllib.request import urlopen

base_url = "http://127.0.0.1:8000/api/v2/vouchers"
cursor = None

while True:
    params = {"limit": 5}

    if cursor:
        params["cursor"] = cursor

    url = f"{base_url}?{urlencode(params)}"

    with urlopen(url, timeout=30) as response:
        result = json.load(response)

    for voucher in result["data"]:
        print(voucher["title"])

    if not result["meta"]["has_more"]:
        break

    cursor = result["meta"]["next_cursor"]
```

## 11. Error Handling

| HTTP Status | Ý nghĩa |
|---|---|
| 200 | Request thành công |
| 201 | Resource được tạo |
| 400 | Request hoặc cursor không hợp lệ |
| 401 | Thiếu hoặc sai authentication |
| 403 | Không đủ quyền truy cập |
| 404 | Resource không tồn tại |
| 409 | Xung đột dữ liệu |
| 422 | Request không phù hợp API specification |
| 429 | Vượt giới hạn request |
| 500 | Internal server error |
| 503 | Service unavailable |

Ví dụ lỗi cursor:

```json
{
  "code": "BAD_REQUEST",
  "status": 400,
  "title": "Bad Request",
  "detail": "Invalid cursor or mismatched filters."
}
```

Đây là ví dụ rút gọn.

Client cần xử lý lỗi dựa trên HTTP status
và error code được mô tả trong OpenAPI.

## 12. Rate Limiting

Voucher listing được giới hạn 30 requests/phút
theo cấu hình endpoint hiện tại.

Response có thể chứa:

- X-RateLimit-Limit.
- X-RateLimit-Remaining.
- X-RateLimit-Reset.
- Retry-After.

Khi nhận HTTP 429:

- Tạm dừng request.
- Tuân theo Retry-After nếu có.
- Áp dụng backoff.
- Không gửi request liên tục để thử lại.

## 13. Running Tests

Chạy toàn bộ test suite:

```cmd
python -m pytest -q
```

Chạy test API versioning:

```cmd
python -m pytest tests/test_api_versioning.py -v
```

Kiểm tra lý do skipped:

```cmd
python -m pytest -q -rs
```

## 14. API Versioning Demo

Chỉ thực hiện trên database development local.

Tạo dữ liệu mẫu:

```cmd
python scripts\seed_api_versioning.py seed
```

Khởi động backend rồi chạy:

```cmd
python scripts\demo_api_versioning.py
python scripts\verify_api_versioning.py
```

Kết quả mong đợi:

```text
ALL DEMO CHECKS PASSED
ALL API VALIDATION CHECKS PASSED
```

Dọn dữ liệu mẫu sau khi demo nếu không còn cần thiết:

```cmd
python scripts\seed_api_versioning.py cleanup
```

## 15. Troubleshooting

| Vấn đề | Kiểm tra |
|---|---|
| Connection refused | Backend và port 8000 |
| Database connection failed | PostgreSQL, DATABASE_URL |
| Redis connection failed | Redis container và port |
| HTTP 401 | Access token và thời hạn token |
| HTTP 422 | OpenAPI request parameters |
| HTTP 429 | Rate limiting và Retry-After |
| Invalid cursor | Cursor và bộ lọc hiện tại |
| SQLite no such table | Test database initialization |

## 16. Related Documentation

- [API Lifecycle Management](api_lifecycle_and_dx.md)
- [API V1 Specification](../openapi/openapi.yaml)
- [API V2 Specification](../openapi/openapi_v2.yaml)
- [Versioning Test Evidence](api_versioning_test_log.txt)