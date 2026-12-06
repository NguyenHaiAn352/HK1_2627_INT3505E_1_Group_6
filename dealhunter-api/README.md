# DealHunter API — Hướng dẫn triển khai môi trường Local với Docker

## 1. Giới thiệu

DealHunter API là hệ thống RESTful API hỗ trợ thu thập, quản lý, lưu voucher và gửi thông báo khi có ưu đãi phù hợp với nhu cầu của người dùng trên các nền tảng thương mại điện tử.

### Công nghệ sử dụng

- Python
- Flask
- Connexion
- OpenAPI
- SQLAlchemy
- PostgreSQL 16
- Docker
- JWT Authentication
- Postman

### Kiến trúc hệ thống

```text
Postman / API Client
        |
        v
Connexion / OpenAPI
        |
        v
Controller Layer
        |
        v
Service Layer
        |
        v
Repository Layer
        |
        v
SQLAlchemy / Database Connection
        |
        v
PostgreSQL (Docker)
```

Trong môi trường phát triển local, PostgreSQL được triển khai bên trong Docker container, trong khi backend Python chạy trực tiếp trên máy tính.

## 2. Yêu cầu môi trường

Cài đặt các công cụ sau trước khi triển khai:

- Python 3
- Git
- Docker Desktop
- Postman

Khởi động Docker Desktop và kiểm tra môi trường:

```bash
python --version
git --version
docker --version
docker info
```

Các câu lệnh trong tài liệu này được thực hiện trên Git Bash của Windows.

## 3. Thiết lập project

### 3.1. Di chuyển vào thư mục backend

```bash
cd dealhunter-api
```

### 3.2. Tạo môi trường ảo Python

Nếu chưa có môi trường ảo:

```bash
python -m venv venv
```

Kích hoạt môi trường ảo trên Windows:

```bash
source venv/Scripts/activate
```

Đối với Linux hoặc macOS:

```bash
source venv/bin/activate
```

Nếu đã có môi trường ảo dùng chung cho project thì có thể sử dụng trực tiếp mà không cần tạo mới.

### 3.3. Cài đặt thư viện

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Cài đặt PostgreSQL driver nếu chưa có:

```bash
python -m pip install psycopg2-binary
```

### 3.4. Cấu hình PYTHONPATH

Đối với Windows:

```bash
export PYTHONPATH="$(cygpath -w "$PWD/src")"
```

Đối với Linux hoặc macOS:

```bash
export PYTHONPATH="$PWD/src"
```

Kiểm tra khả năng import module:

```bash
python -c "import api; print('Import OK')"
```

## 4. Triển khai PostgreSQL bằng Docker

### 4.1. Tải PostgreSQL image

```bash
docker pull postgres:16
```

### 4.2. Tạo Docker volume

```bash
docker volume create dealhunter_pgdata
```

Docker volume được sử dụng để lưu trữ dữ liệu lâu dài, đảm bảo dữ liệu không bị mất khi container dừng hoặc khởi động lại.

### 4.3. Thiết lập mật khẩu database

```bash
read -rsp "PostgreSQL password: " DEALHUNTER_DB_PASSWORD
echo
export DEALHUNTER_DB_PASSWORD
```

Nhập mật khẩu PostgreSQL muốn sử dụng cho môi trường local.

### 4.4. Khởi tạo PostgreSQL container

```bash
docker run -d \
  --name dealhunter-postgres \
  -e POSTGRES_USER=dealhunter \
  -e POSTGRES_PASSWORD="$DEALHUNTER_DB_PASSWORD" \
  -e POSTGRES_DB=dealhunter \
  -p 127.0.0.1:55432:5432 \
  -v dealhunter_pgdata:/var/lib/postgresql/data \
  postgres:16
```

Thông tin cấu hình database:

| Thuộc tính | Giá trị |
|---|---|
| Container name | dealhunter-postgres |
| Database engine | PostgreSQL |
| Phiên bản | 16 |
| Host | 127.0.0.1 |
| Host port | 55432 |
| Container port | 5432 |
| Database name | dealhunter |
| Username | dealhunter |
| Password | Do người triển khai thiết lập |
| Docker volume | dealhunter_pgdata |

Nếu container đã được tạo trước đó, không cần thực hiện lại lệnh `docker run`. Chỉ cần khởi động container:

```bash
docker start dealhunter-postgres
```

Sử dụng đúng mật khẩu đã thiết lập khi khởi tạo database lần đầu.

### 4.5. Kiểm tra trạng thái container

```bash
docker ps
```

Kiểm tra PostgreSQL đã sẵn sàng nhận kết nối:

```bash
docker exec dealhunter-postgres \
  pg_isready -U dealhunter -d dealhunter
```

Kết quả mong đợi:

```text
accepting connections
```

Kiểm tra truy vấn database:

```bash
docker exec -it dealhunter-postgres \
  psql -U dealhunter -d dealhunter \
  -c "SELECT 1;"
```

## 5. Cấu hình biến môi trường

### 5.1. Thiết lập DATABASE_URL

```bash
export DATABASE_URL="$(python -c 'import os; from urllib.parse import quote; print("postgresql+psycopg2://dealhunter:" + quote(os.environ["DEALHUNTER_DB_PASSWORD"], safe="") + "@127.0.0.1:55432/dealhunter")')"
```

Biến `DATABASE_URL` cung cấp thông tin kết nối PostgreSQL cho SQLAlchemy.

#### Kết nối Neon

Để dùng PostgreSQL trên Neon thay cho Docker local:

1. Mở project trên Neon Console, chọn **Connect**, chọn đúng branch, database và role.
2. Sao chép connection string do Neon cung cấp. Không đưa connection string vào Git, ảnh chụp màn hình hoặc chat.
3. Trong file `.env` ở thư mục `dealhunter-api`, đặt `DATABASE_URL` bằng connection string đó. Dùng chuỗi có SSL (`sslmode=require`); nếu mật khẩu có ký tự đặc biệt, URL-encode mật khẩu trước khi đưa vào URL.

Ví dụ định dạng (thay bằng connection string của project, không dùng nguyên giá trị mẫu):

```dotenv
DATABASE_URL="postgresql+psycopg2://USER:PASSWORD@HOST/DBNAME?sslmode=require"
```

Neon cung cấp endpoint trực tiếp và endpoint có connection pool (hostname có hậu tố `-pooler`). Dùng endpoint trực tiếp khi chạy migration; endpoint `-pooler` phù hợp cho API chạy thường xuyên hoặc có nhiều kết nối. Với môi trường local ít kết nối, có thể dùng endpoint trực tiếp cho cả hai.

`.env` chỉ nhận các dòng `TEN_BIEN=gia_tri`; không dán lệnh PowerShell, JSON request hoặc nội dung khác vào file. Không commit `.env`.

### 5.2. Cho phép tự động khởi tạo database schema

```bash
export AUTO_CREATE_DB=true
```

### 5.3. Thiết lập địa chỉ API

```bash
export BASE_URL="http://127.0.0.1:8000/api/v1"
```

### 5.4. Danh sách biến môi trường

| Biến môi trường | Mô tả |
|---|---|
| PYTHONPATH | Đường dẫn đến thư mục mã nguồn Python |
| DEALHUNTER_DB_PASSWORD | Mật khẩu PostgreSQL |
| DATABASE_URL | Chuỗi kết nối PostgreSQL |
| AUTO_CREATE_DB | Cho phép tự động khởi tạo các bảng |
| DEALHUNTER_ADMIN_PASSWORD | Mật khẩu tài khoản quản trị ban đầu |
| ACCESSTRADE_ACCESS_KEY | Access Token của AccessTrade Publisher API |
| CELERY_BROKER_URL | Redis broker cho Celery, mặc định `redis://localhost:6379/0` |
| CELERY_RESULT_BACKEND | Redis result backend, mặc định `redis://localhost:6379/1` |
| BASE_URL | Địa chỉ gốc của API local |

**Lưu ý:**

- Không commit mật khẩu database, JWT secret hoặc Access Token lên GitHub.
- Các biến được khai báo bằng `export` chỉ tồn tại trong phiên terminal hiện tại.
- Khi mở terminal mới, cần cấu hình lại các biến môi trường nếu sử dụng chúng.
- Cấu hình JWT secret phải nhất quán giữa các tiến trình backend.

## 6. Khởi tạo Database Schema

Project đã có sẵn các migration trong `alembic/`; không chạy `db init` lần nữa. Từ PowerShell tại thư mục `dealhunter-api`, đặt `PYTHONPATH` và chạy migration:

```powershell
$env:PYTHONPATH = "$PWD\src"
python -m flask --app manage:app db upgrade
python -m flask --app manage:app db current
```

Lệnh này chạy trên database được cấu hình trong `.env`. Nếu vừa chuyển từ Docker local sang Neon, hãy xác nhận `DATABASE_URL` trỏ tới hostname Neon trước khi chạy. Migration tạo schema trên Neon nhưng không sao chép các hàng dữ liệu từ database local.

Khi thay đổi model trong tương lai, tạo và áp dụng migration bằng:

```powershell
python -m flask --app manage:app db migrate -m "describe schema change"
python -m flask --app manage:app db upgrade
```

`manage.py` là entry point Flask CLI cho các lệnh migration; ứng dụng HTTP vẫn khởi động bằng `python -m api`.

Thực hiện khởi tạo các bảng thông qua Application Factory:

```bash
python - <<'PY'
from api import create_app
from api.extensions import db
from sqlalchemy import text, inspect

app = create_app()

with app.app.app_context():
    print("Database:", db.engine.dialect.name)
    print("Connection:", db.session.execute(text("SELECT 1")).scalar())

    print("Database tables:")
    for table in sorted(inspect(db.engine).get_table_names()):
        print("-", table)
PY
```

Kết quả mong đợi:

```text
Database: postgresql
Connection: 1

Database tables:
- collection_runs
- notifications
- platforms
- refresh_tokens
- user_preferences
- user_saved_vouchers
- users
- vouchers
```

Có thể kiểm tra trực tiếp danh sách bảng trong PostgreSQL:

```bash
docker exec -it dealhunter-postgres \
  psql -U dealhunter -d dealhunter \
  -c "\dt"
```

### Các bảng dữ liệu

| Bảng | Chức năng |
|---|---|
| users | Lưu thông tin người dùng |
| refresh_tokens | Quản lý Refresh Token |
| platforms | Quản lý nền tảng thương mại điện tử |
| vouchers | Lưu thông tin voucher |
| user_preferences | Lưu tiêu chí ưu đãi của người dùng |
| user_saved_vouchers | Lưu danh sách voucher yêu thích |
| notifications | Lưu thông báo của người dùng |
| collection_runs | Quản lý lịch sử đồng bộ voucher |

Cơ chế tự động tạo bảng chỉ phục vụ khởi tạo môi trường local. Khi thay đổi cấu trúc database hiện có, cần sử dụng migration thay vì chỉ gọi `db.create_all()`.

## 7. Khởi tạo dữ liệu ban đầu

### 7.1. Thiết lập mật khẩu Admin

```bash
read -rsp "Admin password: " DEALHUNTER_ADMIN_PASSWORD
echo
export DEALHUNTER_ADMIN_PASSWORD
```

### 7.2. Chạy Seed Script

```bash
python scripts/seed_data.py
```

Seed Script khởi tạo tài khoản quản trị và danh sách nền tảng thương mại điện tử ban đầu.

Tài khoản quản trị:

| Thuộc tính | Giá trị |
|---|---|
| Email | admin@dealhunter.vn |
| Username | admin |
| Role | ADMIN |
| Password | Do người triển khai thiết lập |

Danh sách nền tảng được khởi tạo:

- Shopee
- Tiki
- Lazada

### 7.3. Kiểm tra dữ liệu đã khởi tạo

Kiểm tra danh sách nền tảng:

```bash
docker exec -it dealhunter-postgres \
  psql -U dealhunter -d dealhunter \
  -c "SELECT id, name, slug, status FROM platforms;"
```

Kiểm tra tài khoản người dùng:

```bash
docker exec -it dealhunter-postgres \
  psql -U dealhunter -d dealhunter \
  -c "SELECT id, email, role FROM users;"
```

## 8. Khởi động API Server

Chạy backend:

```bash
python -m api
```

Kết quả mong đợi:

```text
INFO: Application startup complete.
INFO: Uvicorn running on http://127.0.0.1:8000
```

Địa chỉ server:

```text
http://127.0.0.1:8000
```

Địa chỉ API:

```text
http://127.0.0.1:8000/api/v1
```

Giữ terminal này hoạt động trong quá trình kiểm thử bằng Postman.

### 8.1. Chạy Redis, Celery Worker và Celery Beat

Celery cần Redis. Mở Docker Desktop, sau đó tạo Redis container một lần:

```powershell
docker run -d --name dealhunter-redis -p 127.0.0.1:6379:6379 redis:7-alpine
```

Nếu container đã tồn tại nhưng đang dừng:

```powershell
docker start dealhunter-redis
```

Mở hai terminal PowerShell riêng tại thư mục `dealhunter-api`. Trong mỗi terminal, kích hoạt virtualenv và đặt `PYTHONPATH`:

```powershell
& ..\.venv\Scripts\Activate.ps1
$env:PYTHONPATH = "$PWD\src"
```

Trong terminal thứ nhất, chạy Worker (dùng pool `solo` cho môi trường Windows):

```powershell
celery -A api.tasks.celery_app:celery_app worker --loglevel=INFO --pool=solo
```

Trong terminal thứ hai, chạy Beat:

```powershell
celery -A api.tasks.celery_app:celery_app beat --loglevel=INFO
```

Giữ cả hai terminal và Redis hoạt động. Chỉ chạy **một** Celery Beat để tránh lịch bị thực thi trùng. Theo giờ Việt Nam (`Asia/Ho_Chi_Minh`), Beat đưa đồng bộ AccessTrade vào queue lúc **08:00 và 20:00** mỗi ngày; job cập nhật voucher hết hạn chạy lúc **00:15** mỗi ngày. Worker phải đang chạy để xử lý các job trong queue. Nếu cấu hình Neon, cả API và Worker cần dùng cùng `DATABASE_URL` trong `.env`.

## 9. Kiểm thử API bằng Postman

### 9.1. Tạo Postman Collection

Tạo một Collection với tên:

```text
DealHunter API
```

Thiết lập các Collection Variables:

| Variable | Value |
|---|---|
| base_url | http://127.0.0.1:8000/api/v1 |
| token | Access Token |
| voucher_id | UUID của voucher |
| saved_voucher_id | UUID của bản ghi voucher đã lưu |
| notification_id | UUID của thông báo |

Tại tab Authorization của Collection, thiết lập:

```text
Type: Bearer Token
Token: {{token}}
```

Các request cần xác thực sử dụng `Inherit auth from parent`.

### 9.2. Đăng nhập

```http
POST {{base_url}}/auth/login
Content-Type: application/json
```

Request body:

```json
{
    "email": "admin@dealhunter.vn",
    "password": "YOUR_ADMIN_PASSWORD"
}
```

HTTP status mong đợi:

```text
200 OK
```

Sử dụng `access_token` nhận được để thiết lập Bearer Token trong Postman.

### 9.3. Saved Vouchers API

Các API hỗ trợ quản lý danh sách voucher đã lưu của người dùng.

| Method | Endpoint | HTTP Status |
|---|---|---|
| GET | /saved-vouchers | 200 |
| POST | /saved-vouchers | 201 |
| POST | /saved-vouchers (lưu trùng) | 409 |
| DELETE | /saved-vouchers/{saved_voucher_id} | 204 |
| DELETE | /saved-vouchers/{nonexistent_id} | 404 |

#### Lưu voucher

```http
POST {{base_url}}/saved-vouchers
Content-Type: application/json
```

Request body:

```json
{
    "voucher_id": "{{voucher_id}}"
}
```

Kết quả mong đợi:

```text
201 Created
```

Lưu trường `id` trong response vào biến `saved_voucher_id`.

Nếu thực hiện lại request với cùng một voucher, hệ thống phải trả về:

```text
409 Conflict
```

#### Lấy danh sách voucher đã lưu

```http
GET {{base_url}}/saved-vouchers
```

Kết quả mong đợi:

```text
200 OK
```

#### Xóa voucher khỏi danh sách đã lưu

```http
DELETE {{base_url}}/saved-vouchers/{{saved_voucher_id}}
```

Kết quả mong đợi:

```text
204 No Content
```

Lưu ý: DELETE sử dụng ID của bản ghi trong bảng `user_saved_vouchers`, không sử dụng ID của voucher gốc trong bảng `vouchers`.

### 9.4. Notifications API

Các API hỗ trợ lấy danh sách thông báo và cập nhật trạng thái đã đọc của người dùng.

| Method | Endpoint | HTTP Status |
|---|---|---|
| GET | /notifications | 200 |
| GET | /notifications?is_read=false | 200 |
| PATCH | /notifications/{notification_id} | 200 |
| PATCH | /notifications/{nonexistent_id} | 404 |

#### Lấy danh sách thông báo

```http
GET {{base_url}}/notifications
```

#### Lấy danh sách thông báo chưa đọc

```http
GET {{base_url}}/notifications?is_read=false
```

#### Đánh dấu thông báo đã đọc

```http
PATCH {{base_url}}/notifications/{{notification_id}}
Content-Type: application/json
```

Request body:

```json
{
    "is_read": true
}
```

Kết quả mong đợi khi thông báo tồn tại và thuộc người dùng hiện tại:

```text
200 OK
```

Các API yêu cầu xác thực phải được cung cấp Bearer Token hợp lệ. Nếu không có Access Token, hệ thống phải trả về `401 Unauthorized`.

### 9.5. Đồng bộ voucher từ AccessTrade

Đặt Access Token của AccessTrade trong file `.env` tại thư mục `dealhunter-api` hoặc cấu hình trong PowerShell trước khi khởi động server:

```powershell
$env:ACCESSTRADE_ACCESS_KEY = "YOUR_ACCESS_TRADE_TOKEN"
```

Không chia sẻ hoặc commit token này. Khởi động API bằng `python -m api`, đăng nhập Admin theo mục 9.2, rồi gửi request sau với Bearer Token vừa nhận:

```http
POST {{base_url}}/collection-jobs/sync-now
```

Request này chạy đồng bộ ngay trong HTTP request: lấy tất cả các trang offer, chuẩn hóa và lưu/cập nhật voucher. Response `200` chứa `collection_run_id`, `total_fetched`, `inserted_count`, `updated_count` và `skipped_count`. Offer từ merchant không hỗ trợ hoặc dữ liệu không hợp lệ sẽ bị bỏ qua; `skipped_count` là số bản ghi không được insert/update.

Các lỗi xác thực trả về `401` hoặc `403`. Lỗi giới hạn tần suất `429` từ AccessTrade được thử lại tối đa 3 lần, tôn trọng `Retry-After` nếu có. Nếu AccessTrade hoặc PostgreSQL vẫn không sẵn sàng, API trả `503`; kiểm tra Access Token, kết nối database và log của server. Sau khi đồng bộ, dùng `GET {{base_url}}/vouchers` để xem voucher đã lưu.

### 9.6. Dùng Neon làm database chung

Các bước này kết nối API local hiện tại với Neon. Thay đổi `DATABASE_URL` không tự chuyển dữ liệu đang có ở Docker/PostgreSQL local; nếu dữ liệu chưa có trên Neon, hãy chạy lại đồng bộ AccessTrade sau khi cấu hình Neon.

1. Tạo/cập nhật `DATABASE_URL` theo mục 5.1, rồi dừng API đang chạy bằng `Ctrl+C` để API không giữ kết nối tới database cũ.
2. Tại terminal PowerShell ở thư mục `dealhunter-api`, chạy migration và seed:

   ```powershell
   $env:PYTHONPATH = "$PWD\src"
   Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
   python -m flask --app manage:app db upgrade
   python -m flask --app manage:app db current
   python scripts\seed_data.py
   ```

   `Remove-Item` xóa biến `DATABASE_URL` chỉ trong terminal hiện tại để Flask đọc giá trị trong `.env`. Không chạy lệnh này nếu bạn chủ ý cấu hình kết nối bằng biến môi trường thay vì `.env`.

3. Khởi động API lại bằng `python -m api`. API phải khởi động sau khi `.env` đã trỏ tới Neon. Nếu cần đồng bộ mới, gửi `POST /api/v1/collection-jobs/sync-now` theo mục 9.5 và chờ response hoàn tất.
4. Kiểm tra dữ liệu bằng `GET http://127.0.0.1:8000/api/v1/vouchers?status=ALL&page=1&page_size=20`, hoặc trong Neon Console → **SQL Editor** chạy:

   ```sql
   SELECT COUNT(*) AS voucher_count FROM public.vouchers;

   SELECT status, total_fetched, inserted_count, updated_count, error_message, started_at
   FROM public.collection_runs
   ORDER BY started_at DESC
   LIMIT 5;
   ```

   Một lượt đồng bộ hoàn tất có `status = 'SUCCESS'`; xem các cột `inserted_count` và `updated_count` để xác nhận số voucher được ghi/cập nhật.

Neon làm database chung không tự làm API local truy cập được từ máy đồng đội: `127.0.0.1` chỉ trỏ về máy đang chạy API. Để cả team dùng qua API, cần triển khai backend lên máy chủ có HTTPS, cấu hình `DATABASE_URL` của Neon và `ACCESSTRADE_ACCESS_KEY` trong secrets của máy chủ, rồi chia sẻ địa chỉ API cùng tài khoản riêng cho từng thành viên. Không chia sẻ connection string hoặc file `.env`; không mở database Neon công khai để mọi người kết nối trực tiếp.

### 9.7. Theo dõi job đồng bộ qua API

Các endpoint quản lý job yêu cầu Bearer Token của Admin:

| Method | Endpoint | Mô tả |
|---|---|---|
| POST | `/collection-runs` | Đưa một lượt đồng bộ thủ công vào Celery queue; trả `202 Accepted` |
| GET | `/collection-jobs` | Liệt kê job theo trang; có thể lọc bằng `platform_id` hoặc `status` |
| GET | `/collection-jobs/{run_id}` | Xem trạng thái và số liệu một job |
| GET | `/collection-runs` | Endpoint tương thích cũ, trả danh sách không phân trang |
| GET | `/collection-runs/{run_id}` | Endpoint tương thích cũ để xem chi tiết lượt đồng bộ |

`GET /collection-jobs` nhận `page` (mặc định `1`) và `page_size` (mặc định `20`, tối đa `100`). Ví dụ: `GET /collection-jobs?status=SUCCESS&page=2&page_size=10`. Response dùng envelope chuẩn; `meta` có `page`, `page_size` và `total`.

`POST /collection-jobs/sync-now` là endpoint đồng bộ trực tiếp, chạy chờ trong HTTP request; để xử lý bất đồng bộ và theo dõi tiến độ, dùng `POST /collection-runs`. Trạng thái job: `PENDING`, `RUNNING`, `SUCCESS` hoặc `FAILED`. Lịch tự động chỉ hoạt động khi Redis, Worker và Beat đều đang chạy như mục 8.1.

## 10. Tạo voucher mẫu phục vụ kiểm thử

Nếu bảng `vouchers` chưa có dữ liệu, có thể thêm voucher mẫu vào PostgreSQL để kiểm thử Saved Vouchers API.

```bash
docker exec -i dealhunter-postgres \
  psql -U dealhunter -d dealhunter <<'SQL'

INSERT INTO vouchers (
    platform_id,
    dedup_key,
    code,
    normalized_code,
    title,
    description,
    discount_type,
    discount_value,
    min_order_value,
    start_date,
    expiry_date,
    status,
    discount_version,
    last_verified_at
)
SELECT
    id,
    'demo-shopee-50k',
    'SHOPEE50K',
    'SHOPEE50K',
    'Shopee giam 50000 VND',
    'Voucher mau phuc vu kiem thu local',
    'FIXED_AMOUNT',
    50000,
    200000,
    NOW(),
    NOW() + INTERVAL '30 days',
    'ACTIVE',
    1,
    NOW()
FROM platforms
WHERE slug = 'shopee'
ON CONFLICT (platform_id, dedup_key) DO NOTHING;

SELECT id, code, title, status
FROM vouchers
WHERE dedup_key = 'demo-shopee-50k';

SQL
```

Thông tin voucher mẫu:

| Thuộc tính | Giá trị |
|---|---|
| Platform | Shopee |
| Code | SHOPEE50K |
| Discount type | FIXED_AMOUNT |
| Discount value | 50.000 VNĐ |
| Minimum order value | 200.000 VNĐ |
| Status | ACTIVE |
| Thời hạn | 30 ngày |

Sao chép UUID của voucher vừa tạo vào biến `voucher_id` trong Postman.

Đây là dữ liệu giả lập phục vụ kiểm thử local. Việc thêm voucher trực tiếp bằng SQL không kích hoạt luồng nghiệp vụ tự động sinh thông báo NEW_MATCH.

## 11. Kiểm tra dữ liệu thực tế trong PostgreSQL

### Kiểm tra danh sách voucher

```bash
docker exec -it dealhunter-postgres \
  psql -U dealhunter -d dealhunter \
  -c "SELECT id, code, title, status FROM vouchers;"
```

Khi database đang dùng Neon, có thể kiểm tra tại Neon Console → **SQL Editor** thay vì chạy lệnh Docker:

```sql
SELECT id, code, title, status, created_at
FROM public.vouchers
ORDER BY created_at DESC
LIMIT 50;
```

### Kiểm tra danh sách voucher đã lưu

```bash
docker exec -it dealhunter-postgres \
  psql -U dealhunter -d dealhunter \
  -c "SELECT id, user_id, voucher_id FROM user_saved_vouchers;"
```

### Kiểm tra danh sách thông báo

```bash
docker exec -it dealhunter-postgres \
  psql -U dealhunter -d dealhunter \
  -c "SELECT id, user_id, notification_type, is_read FROM notifications;"
```

Các truy vấn trên được sử dụng để xác nhận dữ liệu được lưu trữ và cập nhật thực tế trong PostgreSQL sau khi thực hiện request trên Postman.

## 12. Quản lý Docker Container

### Kiểm tra container

```bash
docker ps -a
```

### Dừng PostgreSQL

```bash
docker stop dealhunter-postgres
```

### Khởi động PostgreSQL

```bash
docker start dealhunter-postgres
```

### Khởi động lại PostgreSQL

```bash
docker restart dealhunter-postgres
```

### Xem log PostgreSQL

```bash
docker logs dealhunter-postgres
```

Theo dõi log liên tục:

```bash
docker logs -f dealhunter-postgres
```

### Truy cập PostgreSQL Shell

```bash
docker exec -it dealhunter-postgres \
  psql -U dealhunter -d dealhunter
```

Thoát PostgreSQL Shell:

```sql
\q
```

### Kiểm tra Docker Volume

```bash
docker volume ls
```

Dữ liệu được lưu trong volume `dealhunter_pgdata`. Việc dừng hoặc khởi động lại container không làm mất dữ liệu.

Không xóa volume nếu vẫn cần sử dụng dữ liệu hiện tại.

## 13. Xử lý các lỗi thường gặp

### 13.1. ModuleNotFoundError: No module named 'api'

Nguyên nhân: Chưa thiết lập đường dẫn mã nguồn Python.

Khắc phục:

```bash
export PYTHONPATH="$(cygpath -w "$PWD/src")"
```

Kiểm tra:

```bash
python -c "import api; print('Import OK')"
```

### 13.2. Không kết nối được PostgreSQL

Kiểm tra trạng thái container:

```bash
docker ps
```

Nếu container chưa hoạt động:

```bash
docker start dealhunter-postgres
```

Kiểm tra lại:

- Mật khẩu PostgreSQL.
- Host và port kết nối.
- Biến môi trường DATABASE_URL.
- Trạng thái Docker Desktop.

### 13.3. 401 Unauthorized

Nguyên nhân có thể do:

- Chưa cung cấp Access Token.
- Access Token đã hết hạn.
- Access Token không hợp lệ.
- Cấu hình JWT secret không nhất quán.
- Postman chưa đọc được biến token.

Kiểm tra tab Authorization trong Postman và đảm bảo đang sử dụng Bearer Token hợp lệ.

### 13.4. 404 Not Found

Nguyên nhân có thể do:

- Endpoint không tồn tại.
- ID tài nguyên không tồn tại.
- Tài nguyên không thuộc người dùng hiện tại.
- Sử dụng nhầm voucher_id và saved_voucher_id.

### 13.5. 405 Method Not Allowed

Kiểm tra HTTP method và đường dẫn endpoint theo OpenAPI.

Ví dụ, PATCH Notifications phải có notification_id trong URL:

```http
PATCH /api/v1/notifications/{notification_id}
```

Không sử dụng:

```http
PATCH /api/v1/notifications
```

### 13.6. 409 Conflict

Xảy ra khi người dùng cố gắng lưu lại voucher đã tồn tại trong danh sách yêu thích.

Đây là hành vi mong đợi của hệ thống nhằm đảm bảo tính toàn vẹn dữ liệu và chống lưu trùng voucher.

### 13.7. Connexion ResolverError

Nguyên nhân: Một hoặc nhiều operationId trong OpenAPI chưa được ánh xạ đến hàm Python hợp lệ.

Kiểm tra file:

```text
openapi/openapi.yaml
```

Trong giai đoạn phát triển, có thể sử dụng `resolver_error=501` trong Application Factory để tạm thời cô lập các operation chưa được triển khai.

Đây chỉ là giải pháp tạm thời, không thay thế việc tích hợp đầy đủ các operation còn thiếu.

### 13.8. 503 Service Unavailable

Nguyên nhân có thể do Service Adapter chưa được đăng ký trong Application Factory.

Ví dụ: Login API yêu cầu `auth_service` được cấu hình trước khi sử dụng.

Kiểm tra file:

```text
src/api/factory.py
```

## 14. Quy trình khởi động lại môi trường Local

Sau khi đã triển khai thành công lần đầu, không cần tạo lại Docker container hoặc database.

Thực hiện lần lượt:

```bash
docker start dealhunter-postgres
```

Kích hoạt môi trường ảo nếu chưa được kích hoạt:

```bash
source venv/Scripts/activate
```

Thiết lập PYTHONPATH:

```bash
export PYTHONPATH="$(cygpath -w "$PWD/src")"
```

Nhập mật khẩu PostgreSQL:

```bash
read -rsp "PostgreSQL password: " DEALHUNTER_DB_PASSWORD
echo
export DEALHUNTER_DB_PASSWORD
```

Thiết lập kết nối database:

```bash
export DATABASE_URL="$(python -c 'import os; from urllib.parse import quote; print("postgresql+psycopg2://dealhunter:" + quote(os.environ["DEALHUNTER_DB_PASSWORD"], safe="") + "@127.0.0.1:55432/dealhunter")')"

export AUTO_CREATE_DB=true
export BASE_URL="http://127.0.0.1:8000/api/v1"
```

Khởi động backend:

```bash
python -m api
```

Mở Postman và tiếp tục kiểm thử API.

Không cần chạy lại Seed Script nếu dữ liệu ban đầu đã tồn tại.

## 15. Trạng thái triển khai hiện tại

Các thành phần đã được xác nhận trong môi trường local:

- Triển khai PostgreSQL bằng Docker.
- Kết nối backend với PostgreSQL.
- Khởi tạo 8 bảng database.
- Khởi tạo dữ liệu Admin và Platforms.
- Tích hợp Controller, Service và Repository.
- Kiểm thử routing của Saved Vouchers và Notifications.
- Kiểm thử GET với Access Token hợp lệ.
- Kiểm thử HTTP 401 khi thiếu Access Token.
- Kiểm thử HTTP 404 khi tài nguyên không tồn tại.
- Đã cấu hình Celery Beat cho hai lượt đồng bộ hằng ngày và một lượt quét voucher hết hạn; cần Redis, Worker và Beat chạy liên tục để thực thi thực tế.

Các chức năng Authentication, thao tác ghi dữ liệu, sinh thông báo NEW_MATCH và luồng nghiệp vụ end-to-end cần được xác nhận đầy đủ sau khi hoàn tất tích hợp giữa các module.