# DealHunter API — Hướng dẫn triển khai Local và sử dụng REST API

Tài liệu này hướng dẫn chạy backend DealHunter trên Windows. **Nếu mục tiêu là dùng dữ liệu voucher chung của team, hãy làm Quick Start với Neon ở phần 1–4.** PostgreSQL chạy bằng Docker ở phần 5 chỉ là lựa chọn thay thế để tạo database local riêng; không cần cài/chạy cả Docker PostgreSQL lẫn Neon.

API hiện hỗ trợ hai phiên bản chạy song song: `/api/v1` cho các chức năng hiện có và `/api/v2/vouchers` cho danh sách voucher sử dụng cursor-based pagination. V2 không thay thế toàn bộ V1.

**Tài liệu dành cho developer:** [API Lifecycle Management](docs/api_lifecycle_and_dx.md) · [Developer Quickstart](docs/developer_quickstart.md) · [OpenAPI v1](openapi/openapi.yaml) · [OpenAPI v2](openapi/openapi_v2.yaml).

## 1. Chọn database trước khi bắt đầu

| Bạn muốn                                          | Chọn                            | Dữ liệu                      |
| ------------------------------------------------- | ------------------------------- | ---------------------------- |
| Đọc và phát triển trên dữ liệu team đã có         | **Neon (khuyến nghị cho team)** | Dữ liệu dùng chung trên Neon |
| Phát triển độc lập, không ảnh hưởng database team | PostgreSQL Docker local         | Database riêng trên máy bạn  |

Hai lựa chọn trên không tự đồng bộ dữ liệu với nhau. Đổi `DATABASE_URL` chỉ đổi nơi backend kết nối, **không sao chép dữ liệu**.

### Cách team cùng dùng Neon

Mỗi thành viên chạy API local trên máy mình, nhưng cấu hình `DATABASE_URL` trỏ đến cùng database Neon. API local của bạn có địa chỉ `127.0.0.1` chỉ dùng được trên máy bạn; đồng đội không thể gọi địa chỉ đó từ máy họ. Nếu muốn cả team gọi chung một URL API, backend cần được deploy lên server có HTTPS.

Chỉ lấy connection string từ Neon qua kênh bảo mật. Không commit `.env`, gửi connection string trong chat công khai, hoặc dùng tài khoản chủ Neon cho mọi người. Tốt nhất tạo role database riêng với quyền cần thiết.

## 2. Cài backend một lần

### Yêu cầu

- Git
- Python 3.11 trở lên
- Postman nếu muốn gọi API thủ công
- Docker Desktop **chỉ khi chọn PostgreSQL local hoặc chạy Redis/Celery**

Mở PowerShell tại thư mục repository, sau đó:

```powershell
cd dealhunter-api
py --version
```

Tạo môi trường ảo và cài dependencies:

```powershell
py -m venv .venv
& .\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Nếu PowerShell chặn kích hoạt môi trường ảo, chỉ cho phép script trong terminal hiện tại rồi kích hoạt lại:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
& .\.venv\Scripts\Activate.ps1
```

Tạo file cấu hình riêng từ mẫu:

```powershell
Copy-Item .env.example .env
```

Mở `dealhunter-api/.env` và thay các giá trị mẫu. File này chỉ lưu trên máy cá nhân, không commit lên Git. Cấu hình database cụ thể ở phần 3 hoặc phần 5.

## 3. Quick Start — kết nối Neon có sẵn dữ liệu

Đây là quy trình dành cho thành viên muốn dùng database Neon hiện có của team.

### 3.1. Cấu hình `.env`

Nếu team đã có connection string trỏ tới database Neon đang chứa dữ liệu, **dùng lại connection string đó**; không cần tạo database hoặc connection string mới. Mỗi thành viên chỉ cần được cấp quyền dùng thông tin kết nối này. Nếu chưa có hoặc muốn cấp quyền riêng, vào Neon Console, chọn đúng project, branch, database và role rồi sao chép connection string tương ứng. Thay `DATABASE_URL` trong `dealhunter-api/.env` bằng chuỗi được chia sẻ an toàn. Dùng kết nối SSL (`sslmode=require`); nếu password có ký tự đặc biệt, đảm bảo password đã được URL-encode.

Tạo role riêng cho từng thành viên/ứng dụng là khuyến nghị bảo mật, không phải yêu cầu để kết nối. Không tạo database mới chỉ để lấy URL, và không gửi connection string qua kênh công khai.

Ví dụ định dạng — **không dùng nguyên giá trị mẫu**:

```dotenv
DATABASE_URL="postgresql+psycopg2://USER:PASSWORD@HOST/DBNAME?sslmode=require"
SECRET_KEY="thay-bang-secret-ngau-nhien-manh"
JWT_SECRET_KEY="thay-bang-secret-jwt-ngau-nhien-manh-khac"
AUTO_CREATE_DB=false
RATELIMIT_STORAGE_URI=redis://127.0.0.1:6379/2
```

Connection string Neon dạng `postgresql://...` cũng dùng được; không bắt buộc đổi prefix driver. Không dán lệnh PowerShell, JSON hoặc nhiều dòng khác vào `.env`.

Các biến quan trọng:

| Biến                                         | Khi nào cần                                                       |
| -------------------------------------------- | ----------------------------------------------------------------- |
| `DATABASE_URL`                               | Bắt buộc; chọn URL Neon hoặc database local                       |
| `SECRET_KEY`                                 | Secret của application, dùng để ký cursor v2                      |
| `RATELIMIT_STORAGE_URI`                      | Redis storage cho rate limiting; URL phải phù hợp môi trường chạy |
| `JWT_SECRET_KEY`                             | Bắt buộc cho đăng nhập/token                                      |
| `DEALHUNTER_ADMIN_PASSWORD`                  | Chỉ cần nếu tạo tài khoản Admin mới bằng seed                     |
| `ACCESSTRADE_ACCESS_KEY`                     | Chỉ cần khi đồng bộ dữ liệu từ AccessTrade                        |
| `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND` | Chỉ cần khi chạy Celery; mặc định dùng Redis local                |
| `AUTO_CREATE_DB`                             | Để mặc định `false`; schema được quản lý bằng migration           |

`SECRET_KEY` và `JWT_SECRET_KEY` có thể tạo bằng lệnh sau (chạy hai lần để lấy hai giá trị riêng biệt), rồi điền kết quả vào `.env`:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Nếu mỗi thành viên tự chạy API local, mỗi người có thể tự tạo JWT secret và đăng nhập vào API local của mình. Nếu dùng một API server chung đã deploy, server đó phải dùng một secret nhất quán; client không cần biết secret. Các instance của cùng API server cũng cần dùng cùng `SECRET_KEY` để cursor v2 có thể được xác thực nhất quán. Đổi secret có thể khiến cursor cũ không còn hợp lệ.

### 3.2. Dùng database Neon đã được team khởi tạo

Nếu Neon đã có schema, tài khoản Admin và dữ liệu voucher:

- **Không chạy** migration hoặc seed chỉ để kết nối.
- **Không chạy** `AUTO_CREATE_DB=true`.
- Khởi động API theo phần 4.

Các lệnh migration/seed chỉ dùng khi team xác nhận Neon là database mới, chưa có schema hoặc dữ liệu khởi tạo. Xem phần 6 trước khi chạy để tránh thay đổi database dùng chung.

### 3.3. Kiểm tra API đang đọc dữ liệu Neon

Sau khi khởi động API, gửi request:

```http
GET http://127.0.0.1:8000/api/v1/vouchers?status=ALL&page=1&page_size=20
```

Nếu `data` có voucher, API local đã truy vấn được dữ liệu qua cấu hình hiện tại. Có thể đăng nhập Admin bằng `POST /api/v1/auth/login`; hướng dẫn Postman ở phần 7.

## 4. Khởi động API

Mở PowerShell tại thư mục `dealhunter-api`, kích hoạt virtualenv rồi chạy server. Khi chạy API bằng virtualenv, cần có Redis khả dụng nếu rate limiting được cấu hình sử dụng Redis (kể cả khi database là Neon).

Có thể dùng Redis Docker theo phần 8, không cần chạy PostgreSQL Docker nếu đã dùng Neon. Kiểm tra `RATELIMIT_STORAGE_URI` trỏ đúng cổng Redis được publish trên host.

```powershell
& .\.venv\Scripts\Activate.ps1
$env:PYTHONPATH = "$PWD\src"
python -m api
```

Giữ terminal này mở. Địa chỉ API local:

```text
http://127.0.0.1:8000/api/v1
http://127.0.0.1:8000/api/v2
```

Có thể chạy backend ASGI trực tiếp bằng lệnh đã sử dụng khi kiểm thử Tuần 15:

```powershell
python -m uvicorn manage:connexion_app --host 127.0.0.1 --port 8000
```

Chỉ chọn một trong hai lệnh khởi động, không chạy đồng thời trên cùng cổng.

| Phiên bản | Swagger UI                                     | OpenAPI JSON                                            |
| --------- | ---------------------------------------------- | ------------------------------------------------------- |
| V1        | [Swagger v1](http://127.0.0.1:8000/api/v1/ui/) | [OpenAPI v1](http://127.0.0.1:8000/api/v1/openapi.json) |
| V2        | [Swagger v2](http://127.0.0.1:8000/api/v2/ui/) | [OpenAPI v2](http://127.0.0.1:8000/api/v2/openapi.json) |

Để dừng server, nhấn `Ctrl+C`.

> Đảm bảo `.env` trỏ đúng database trước khi chạy. Nếu dùng Neon, mọi ghi dữ liệu qua API sẽ tác động lên database dùng chung đó.

## 5. Lựa chọn thay thế — PostgreSQL local bằng Docker

Chỉ làm phần này nếu muốn database riêng trên máy. Bỏ qua nếu đang dùng Neon. PostgreSQL local không chứa dữ liệu Neon và không tự tải dữ liệu từ Neon.

Bắt đầu bằng cách chuyển địa chỉ sang thư mục chứa dealhunter-api:

```bash
cd "...\dealhunter-api"
export PYTHONPATH="$(cygpath -w "$PWD/src")"
```

Mở Docker Desktop, sau đó tạo PostgreSQL container và volume:

```bash
docker compose up --pull always -d postgres redis
docker compose run --rm web flask --app manage:app db upgrade
docker compose up --pull always --build -d
docker compose ps
```

Sau đó làm phần 6 để tạo schema và dữ liệu ban đầu cho database local.

## 6. Chỉ dành cho database mới — tạo schema và Admin

**Không chạy phần này trên Neon đang được team sử dụng nếu chưa thống nhất.** Migration thay đổi schema; seed có thể tạo tài khoản admin, 3 nền tảng (platforms) cùng với một voucher & notification gắn với tài khoản admin nếu chưa tồn tại.

Lựa chọn mật khẩu Admin lúc tạo tài khoản lần đầu, sau đó chạy các lệnh sau:

```bash
read -rsp "Admin password: " DEALHUNTER_ADMIN_PASSWORD
echo
export DEALHUNTER_ADMIN_PASSWORD
docker compose run --rm -e DEALHUNTER_ADMIN_PASSWORD web python scripts/seed_data.py
unset DEALHUNTER_ADMIN_PASSWORD
```

Seed tạo Admin `admin@dealhunter.vn` và các platform Shopee, Tiki, Lazada nếu chúng chưa có. Seed không tự đổi mật khẩu tài khoản đã tồn tại. Không chạy `flask db init`; repository đã có sẵn migration.

Khi có thay đổi model cần migration mới, tạo migration và áp dụng sau khi review:

```bash
docker compose up --pull always --build -d web celery_worker celery_beat
docker compose exec web flask --app manage db upgrade
```

## 7. Kiểm thử bằng Postman

Đảm bảo API đang chạy và các dịch vụ phụ thuộc cần thiết đã sẵn sàng trước khi chạy collection. Collection hiện có sử dụng API v1; đặt `base_url` là `http://127.0.0.1:8000/api/v1`. Để thử v2, tạo request riêng với URL đầy đủ, không đổi base URL của toàn bộ collection.

Từ phần mềm, tạo Workspace mới từ góc trái trên màn hình, khởi tạo path folder nơi bạn lưu source file của hệ thống.

Sau đó, xuất phát từ góc trái phải màn hình, từ ba mục Local Items | Local History | Local Files, chọn Local Items

Sau đó, dưới mục "Collections, bấm "DealHunter API Test Collection", chuyển sang góc trái, chọn Local Environment và chạy Run.

Các thông tin Local Environment có thể được thay đổi dưới mục Environment -> Local Environment, các biến trong collection có thể được kiểm tra qua mục Variable của Collection. Các biến được tự động cập nhật trong quá trình chạy tests.

### Đăng nhập

Gửi request:

```http
POST {{base_url}}/auth/login
Content-Type: application/json
```

Body → raw → JSON:

```json
{
  "email": "admin@dealhunter.vn",
  "password": "MAT_KHAU_ADMIN_DA_DUOC_TAO"
}
```

### Xem và tìm voucher

```http
GET {{base_url}}/vouchers?status=ALL&page=1&page_size=20
```

Ví dụ lọc và sắp xếp:

```http
GET {{base_url}}/vouchers?status=ACTIVE&discount_type=FIXED_AMOUNT&min_discount=50000&max_min_order=200000&sort_by=discount_value&sort_order=desc&page=1&page_size=20
```

Tham số `sort_by`: `created_at`, `expiry_date`, `discount_value`, `min_order_value`, `title`; `sort_order`: `asc` hoặc `desc`. Phân trang dùng `page` (mặc định 1), `page_size` (mặc định 20, tối đa 100).

### Xem voucher bằng API v2

```http
GET http://127.0.0.1:8000/api/v2/vouchers?status=ACTIVE&limit=5
```

Lấy `meta.next_cursor` từ response và gửi vào query parameter `cursor` của request tiếp theo. Giữ nguyên bộ lọc; dừng khi `meta.has_more` bằng `false`. Trong Postman, có thể nhập cursor ở tab Params để công cụ xử lý URL encoding.

API v2 không hỗ trợ `page`, `page_size`, `sort_by`, `sort_order`. Xem phần 13 để biết khác biệt giữa hai phiên bản.

### Theo dõi job đồng bộ

Yêu cầu token Admin:

```http
GET {{base_url}}/collection-jobs?page=1&page_size=20
GET {{base_url}}/collection-jobs?status=FAILED&page=1&page_size=20
GET {{base_url}}/collection-jobs/{{run_id}}
```

Response danh sách có `data` và `meta.page`, `meta.page_size`, `meta.total`.

## 8. Đồng bộ AccessTrade và lịch tự động

Chỉ chạy đồng bộ khi đã cấu hình `ACCESSTRADE_ACCESS_KEY` trong `.env` và xác nhận `DATABASE_URL` trỏ đúng database muốn ghi. Không gửi hoặc commit AccessTrade key.

### Đồng bộ trực tiếp để thử

API cần đang chạy. Đăng nhập Admin, sau đó gửi:

```http
POST {{base_url}}/collection-jobs/sync-now
Authorization: Bearer {{token}}
```

Request này chờ API lấy và lưu dữ liệu; có thể mất thời gian hoặc bị AccessTrade rate limit. Khi xong, xem `GET {{base_url}}/vouchers` hoặc lịch sử bằng `GET {{base_url}}/collection-jobs`.

### Đồng bộ bất đồng bộ và Celery Beat

Celery cần Redis cùng Worker; Beat chỉ cần để chạy lịch. Redis cũng được sử dụng cho rate limiting khi cấu hình storage là Redis; không cần chạy Worker/Beat chỉ để gọi API voucher. Trên Windows, có thể chạy Redis trong Docker:

```powershell
docker run -d --name dealhunter-redis -p 127.0.0.1:6379:6379 redis:7-alpine
```

Nếu container đã tồn tại:

```powershell
docker start dealhunter-redis
```

Kiểm tra Redis:

```powershell
docker exec dealhunter-redis redis-cli ping
docker port dealhunter-redis
```

Nếu dùng Redis trên host port 6379 như lệnh trên, cấu hình `.env` cho backend chạy bằng virtualenv:

```dotenv
RATELIMIT_STORAGE_URI=redis://127.0.0.1:6379/2
CELERY_BROKER_URL=redis://127.0.0.1:6379/0
CELERY_RESULT_BACKEND=redis://127.0.0.1:6379/1
```

Nếu container local đã publish cổng khác (ví dụ 56379), thay 6379 bằng cổng host thực tế. Với backend chạy bên trong Docker Compose, sử dụng hostname/cổng Redis nội bộ theo cấu hình Compose thay vì `127.0.0.1` của host.

Mở terminal Worker mới tại thư mục `dealhunter-api`:

```powershell
& .\.venv\Scripts\Activate.ps1
$env:PYTHONPATH = "$PWD\src"
celery -A api.tasks.celery_app:celery_app worker --loglevel=INFO --pool=solo
```

Để tạo job thủ công bất đồng bộ, dùng Postman `POST {{base_url}}/collection-runs` với token Admin. Để bật lịch tự động, mở thêm terminal tại thư mục `dealhunter-api`:

```powershell
& .\.venv\Scripts\Activate.ps1
$env:PYTHONPATH = "$PWD\src"
celery -A api.tasks.celery_app:celery_app beat --loglevel=INFO
```

Lịch hiện tại theo giờ Việt Nam: AccessTrade lúc **08:00 và 20:00** mỗi ngày; cập nhật trạng thái voucher hết hạn lúc **00:15** mỗi ngày. Chỉ chạy một Beat instance để tránh enqueue trùng. Cả Worker và Beat phải đọc cùng `.env`, dùng cùng Redis và database dự kiến.

## 9. Kiểm tra dữ liệu

### Neon

Trong Neon Console → **SQL Editor**, có thể kiểm tra số voucher và các lượt đồng bộ:

```sql
SELECT COUNT(*) AS voucher_count FROM public.vouchers;

SELECT status, total_fetched, inserted_count, updated_count, error_message, started_at
FROM public.collection_runs
ORDER BY started_at DESC
LIMIT 5;
```

### PostgreSQL local trong Docker

```powershell
docker exec dealhunter-postgres psql -U dealhunter -d dealhunter -c "SELECT COUNT(*) FROM vouchers;"
docker exec dealhunter-postgres psql -U dealhunter -d dealhunter -c "\dt"
```

## 10. Benchmark API, PostgreSQL và Redis

Benchmark stack chạy tải đọc qua API voucher, kiểm tra Redis và ping Celery
worker. Hướng dẫn và tuỳ chọn nằm trong
[docs/performance-benchmark.md](docs/performance-benchmark.md). PostgreSQL query
plan benchmark hiện có riêng tại `scripts/benchmark_vouchers_db.py`.

## 11. Các API chính

Các endpoint trong bảng dưới đây thuộc base URL `/api/v1`.

| Method | Endpoint                             | Mô tả                                      |
| ------ | ------------------------------------ | ------------------------------------------ |
| POST   | `/auth/login`                        | Đăng nhập, lấy access/refresh token        |
| GET    | `/vouchers`                          | Tìm, lọc, sắp xếp và phân trang voucher    |
| GET    | `/vouchers/{voucher_id}`             | Xem voucher                                |
| GET    | `/saved-vouchers`                    | Xem voucher đã lưu của user hiện tại       |
| POST   | `/saved-vouchers`                    | Lưu voucher                                |
| DELETE | `/saved-vouchers/{saved_voucher_id}` | Bỏ lưu voucher                             |
| GET    | `/notifications`                     | Xem thông báo của user hiện tại            |
| PATCH  | `/notifications/{notification_id}`   | Cập nhật trạng thái đã đọc                 |
| POST   | `/collection-jobs/sync-now`          | Đồng bộ AccessTrade trực tiếp, chờ kết quả |
| POST   | `/collection-runs`                   | Enqueue đồng bộ bất đồng bộ qua Celery     |
| GET    | `/collection-jobs`                   | Lọc và phân trang lịch sử đồng bộ          |
| GET    | `/collection-jobs/{run_id}`          | Xem chi tiết job                           |

API v2 bổ sung endpoint sau:

| Method | Endpoint đầy đủ    | Mô tả                                      |
| ------ | ------------------ | ------------------------------------------ |
| GET    | `/api/v2/vouchers` | Tìm, lọc và phân trang voucher bằng cursor |

Đặc tả request/response đầy đủ: [OpenAPI v1](openapi/openapi.yaml) và [OpenAPI v2](openapi/openapi_v2.yaml). Các chức năng authentication, saved vouchers, notifications và collection jobs tiếp tục sử dụng v1.

## 12. Khởi động lại và xử lý lỗi thường gặp

### Mỗi lần chạy lại API

1. Kiểm tra Docker Desktop chỉ khi database/Redis đang dùng là local.
2. Mở PowerShell ở `dealhunter-api`.
3. Kích hoạt virtualenv: `& .\.venv\Scripts\Activate.ps1`.
4. Kiểm tra `DATABASE_URL` trong `.env`.
5. Chạy `python -m api`.

### `ModuleNotFoundError: No module named 'api'`

Chạy tại thư mục `dealhunter-api` và đặt source path:

```powershell
$env:PYTHONPATH = "$PWD\src"
```

### `SQLALCHEMY_DATABASE_URI must be set` hoặc lỗi kết nối database

- Đảm bảo file `.env` nằm ngay trong `dealhunter-api`.
- Kiểm tra dòng `DATABASE_URL` hợp lệ, chỉ gồm một giá trị URL.
- Với Neon, xác nhận hostname, database, role, password và `sslmode=require`.
- Với Docker local, kiểm tra container đang chạy: `docker ps`.
- Khởi động lại API sau khi sửa `.env`.

### Đăng nhập trả `401`

Kiểm tra email/password Admin, `JWT_SECRET_KEY`, database mà API đang dùng và Bearer Token trong Postman. Admin trên Neon và Admin trên database local là hai bản ghi riêng nếu chưa được tạo ở cả hai nơi.

### Collection trả `503`

Với sync trực tiếp, kiểm tra AccessTrade key, kết nối database và log server. Với sync bất đồng bộ/lịch, kiểm tra Redis, Worker (và Beat nếu dùng lịch) đang chạy. Nếu AccessTrade trả `429`, chờ rồi thử lại; không gửi nhiều lượt sync liên tục.

### HTTP 400, 422 hoặc 429 khi gọi API v2

- `400`: Kiểm tra `limit` (1–100), cursor có bị sửa hoặc bộ lọc có thay đổi hay không. Nếu đổi bộ lọc, bỏ cursor để bắt đầu lại.
- `422`: Không gửi tham số phân trang/sắp xếp của v1 sang v2.
- `429`: Đã vượt rate limit; chờ theo `Retry-After` nếu có và áp dụng backoff.
- Nếu rate limiting gặp lỗi dịch vụ, kiểm tra Redis và `RATELIMIT_STORAGE_URI`.

### Đồng đội không gọi được `127.0.0.1` của bạn

Đây là hành vi bình thường: địa chỉ loopback chỉ trỏ về máy đang chạy API. Mỗi người có thể chạy API local kết nối Neon bằng URL cá nhân, hoặc team deploy backend lên server để có một API URL chung.

## 13. Bảo mật và quy tắc database team

- Không commit/gửi `.env`, Neon connection string, JWT secret, Admin password hoặc AccessTrade key.
- Không chạy migration, seed hoặc SQL ghi/xóa trực tiếp trên Neon dùng chung nếu chưa thống nhất.
- Không đặt `AUTO_CREATE_DB=true` cho database dùng chung; dùng Alembic migration đã được review.
- Không đưa database Neon ra Internet công khai. Cấp tài khoản/role riêng với quyền tối thiểu.
- Dữ liệu Neon chỉ được chia sẻ qua database; API chạy local không tự trở thành server dùng chung.

## 13. API Versioning và Cursor Pagination (Tuần 15)

### 13.1. Chiến lược versioning

DealHunter sử dụng URL-based versioning. API v1 vẫn được duy trì để đảm bảo tương thích với frontend và client hiện tại; API v2 hiện chỉ triển khai danh sách voucher. Hai phiên bản dùng chung database và không yêu cầu migration schema riêng cho chức năng cursor pagination.

| Tiêu chí                   | V1                           | V2                                        |
| -------------------------- | ---------------------------- | ----------------------------------------- |
| Endpoint                   | `/api/v1/vouchers`           | `/api/v2/vouchers`                        |
| Phân trang                 | Offset-based                 | Cursor-based                              |
| Tham số                    | `page`, `page_size`          | `limit`, `cursor`                         |
| Kích thước trang           | 1–100, mặc định 20           | 1–100, mặc định 20                        |
| Metadata                   | `page`, `page_size`, `total` | `limit`, `has_more`, `next_cursor`        |
| Sắp xếp                    | `sort_by`, `sort_order`      | `created_at DESC, id DESC` cố định        |
| COUNT / OFFSET             | Có                           | Không cần COUNT hoặc OFFSET để phân trang |
| Rate limit voucher listing | 30 request/phút              | 30 request/phút                           |

Cả hai vẫn sử dụng response envelope `success`, `data`, `error`, `meta`; metadata có thêm `timestamp`.

### 13.2. Ví dụ request và migration

Các lệnh `curl.exe` dưới đây dùng được trên Windows CMD và PowerShell.

```powershell
curl.exe -i "http://127.0.0.1:8000/api/v1/vouchers?page=1&page_size=5"
curl.exe -i "http://127.0.0.1:8000/api/v2/vouchers?limit=5"
```

Metadata v2 minh họa (rút gọn):

```json
{
  "limit": 5,
  "has_more": true,
  "next_cursor": "SIGNED_CURSOR"
}
```

Request tiếp theo (thay `SIGNED_CURSOR` bằng giá trị thực tế):

```powershell
curl.exe -G "http://127.0.0.1:8000/api/v2/vouchers" --data-urlencode "limit=5" --data-urlencode "cursor=SIGNED_CURSOR"
```

V2 hỗ trợ các bộ lọc `q`, `platform_id`, `status`, `discount_type`, `min_discount`, `max_min_order`. Giữ nguyên bộ lọc giữa các trang; khi đổi bộ lọc, bỏ cursor và tải lại trang đầu. Dừng khi `has_more=false`; lúc đó `next_cursor=null`.

Cursor được ký bằng secret của application để phát hiện chỉnh sửa và kiểm tra sự phù hợp của bộ lọc. Client phải coi cursor là opaque token; chữ ký không có nghĩa là nội dung được mã hóa. UUID được dùng làm tie-breaker khi nhiều voucher có cùng `created_at`.

### 13.3. Breaking change và backward compatibility

```powershell
curl.exe -i "http://127.0.0.1:8000/api/v2/vouchers?page=1&page_size=5"
curl.exe -i "http://127.0.0.1:8000/api/v2/vouchers?cursor=invalid&limit=5"
curl.exe -i "http://127.0.0.1:8000/api/v2/vouchers?limit=101"
```

Kết quả đã kiểm thử lần lượt là HTTP 422, 400 và 400. Request dùng `page` và `page_size` trên v1 vẫn hoạt động. Client v1 không bắt buộc migration.

Chính sách deprecation và migration được đề xuất trong [API Lifecycle Management](docs/api_lifecycle_and_dx.md). Hiện chưa có ngày sunset chính thức cho v1; chưa triển khai Deprecation/Sunset headers.

## 14. Kiểm thử và demo API Versioning

### 14.1. Automated tests

Chạy từ thư mục `dealhunter-api` với virtualenv đã kích hoạt. Sử dụng môi trường kiểm thử riêng, không trỏ database kiểm thử đến Neon dùng chung. Các test versioning tự tạo SQLite in-memory.

```powershell
python -m pytest tests/test_api_versioning.py -v
python -m pytest -q
```

Nếu cần xem lý do test bị skip, dùng `python -m pytest -q -rs`. Không coi test skipped là test đã pass.

### 14.2. Demo HTTP với PostgreSQL local

**Chỉ chạy seed/cleanup trên database development riêng**, không chạy trên Neon của team hoặc production. Xác nhận `DATABASE_URL` trước khi chạy. Database local cần có schema hiện tại và platform Shopee đã được khởi tạo theo phần 6.

```powershell
python scripts/seed_api_versioning.py seed
python scripts/demo_api_versioning.py
python scripts/verify_api_versioning.py
```

Giữ backend local chạy ở cổng 8000 khi thực hiện hai script demo/verify. Script seed tạo 12 voucher có keyword `W15CURSORDEMO` để kiểm tra dữ liệu theo ba trang (5, 5, 2), bao gồm các voucher trùng thời điểm tạo.

Kết quả mong đợi:

```text
ALL DEMO CHECKS PASSED
ALL API VALIDATION CHECKS PASSED
```

Nếu không cần dữ liệu demo nữa, chỉ trên database local đã xác nhận:

```powershell
python scripts/seed_api_versioning.py cleanup
```

### 14.3. Kết quả kiểm thử thực tế Tuần 15

Ghi nhận ngày 14/12/2026 (giờ Việt Nam):

| Hạng mục                              | Kết quả                                   |
| ------------------------------------- | ----------------------------------------- |
| Automated API versioning tests        | 16/16 PASS                                |
| HTTP validation checks                | 13/13 PASS                                |
| PostgreSQL pagination demo            | 12/12 voucher, 3 trang (5, 5, 2)          |
| Voucher trùng lặp / bỏ sót trong demo | 0 / 0                                     |
| Full regression                       | 181 passed, 16 skipped, 7 subtests passed |
| Failed                                | 0                                         |
| Warnings                              | 106                                       |
| Thời gian full regression             | 23.01 giây                                |

Các test đã kiểm tra backward compatibility, UUID tie-breaker, cursor bị chỉnh sửa, cursor không khớp bộ lọc, limit không hợp lệ, kết quả rỗng, discount filter, OpenAPI contract và việc không thực hiện COUNT query trong trường hợp được kiểm thử.

Evidence: [api_versioning_test_log.txt](docs/api_versioning_test_log.txt).

Giới hạn: 16 test skipped chưa được xác nhận; demo sử dụng dữ liệu mẫu ổn định, chưa benchmark trên hàng triệu bản ghi hoặc kiểm chứng đầy đủ thay đổi dữ liệu đồng thời. Frontend vẫn sử dụng API v1.

## 15. Tài liệu dành cho developer

| Tài liệu                                                                        | Nội dung                                                                                    |
| ------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------- |
| [API Lifecycle Management & Developer Experience](docs/api_lifecycle_and_dx.md) | Versioning, backward compatibility, breaking changes, deprecation policy và migration guide |
| [Developer Quickstart Guide](docs/developer_quickstart.md)                      | Cài đặt, xác thực, gọi API, phân trang, xử lý lỗi                                           |
| [OpenAPI v1](openapi/openapi.yaml)                                              | Đặc tả API hiện tại                                                                         |
| [OpenAPI v2](openapi/openapi_v2.yaml)                                           | Đặc tả voucher cursor pagination                                                            |
| [Test Evidence](docs/api_versioning_test_log.txt)                               | Kết quả demo và HTTP validation                                                             |
