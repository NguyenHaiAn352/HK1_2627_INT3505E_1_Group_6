# DealHunter API — Hướng dẫn triển khai môi trường Local với Docker

Tài liệu này hướng dẫn chạy backend DealHunter trên Windows. **Nếu mục tiêu là dùng dữ liệu voucher chung của team, hãy làm Quick Start với Neon ở phần 1–3.** PostgreSQL chạy bằng Docker ở phần 5 chỉ là lựa chọn thay thế để tạo database local riêng; không cần cài/chạy cả Docker PostgreSQL lẫn Neon.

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
JWT_SECRET_KEY="chuoi-bi-mat-rieng-cua-moi-may"
```

Connection string Neon dạng `postgresql://...` cũng dùng được; không bắt buộc đổi prefix driver. Không dán lệnh PowerShell, JSON hoặc nhiều dòng khác vào `.env`.

Các biến quan trọng:

| Biến                                         | Khi nào cần                                             |
| -------------------------------------------- | ------------------------------------------------------- |
| `DATABASE_URL`                               | Bắt buộc; chọn URL Neon hoặc database local             |
| `JWT_SECRET_KEY`                             | Bắt buộc cho đăng nhập/token                            |
| `DEALHUNTER_ADMIN_PASSWORD`                  | Chỉ cần nếu tạo tài khoản Admin mới bằng seed           |
| `ACCESSTRADE_ACCESS_KEY`                     | Chỉ cần khi đồng bộ dữ liệu từ AccessTrade              |
| `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND` | Chỉ cần khi chạy Celery; mặc định dùng Redis local      |
| `AUTO_CREATE_DB`                             | Để mặc định `false`; schema được quản lý bằng migration |

`JWT_SECRET_KEY` có thể tạo bằng lệnh sau và tự điền giá trị kết quả vào `.env`:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Nếu mỗi thành viên tự chạy API local, mỗi người có thể tự tạo JWT secret và đăng nhập vào API local của mình. Nếu dùng một API server chung đã deploy, server đó phải dùng một secret nhất quán; client không cần biết secret.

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

Mở PowerShell tại thư mục `dealhunter-api`, kích hoạt virtualenv rồi chạy server:

```powershell
& .\.venv\Scripts\Activate.ps1
$env:PYTHONPATH = "$PWD\src"
python -m api
```

Giữ terminal này mở. Địa chỉ API local:

```text
http://127.0.0.1:8000/api/v1
```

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
docker compose up --pull always --build -d
docker compose exec web flask --app manage db upgrade
```

Có thể kiểm tra Docker đã dựng thành công hay chưa:

```bash
docker compose ps
```

Sau đó làm phần 6 để tạo schema và dữ liệu ban đầu cho database local.

## 6. Chỉ dành cho database mới — tạo schema và Admin

**Không chạy phần này trên Neon đang được team sử dụng nếu chưa thống nhất.** Migration thay đổi schema; seed có thể tạo tài khoảng admin, 3 nền tảng (platforms) cùng với một voucher & notification gắn với tài khoảng admin nếu chưa tồn tại.

Lựa chọn mật khẩu Admin lúc tạo tài khoản lần đầu, sau đó chạy seed:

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

Đảm bảo container chạy trước khi bạn chạy collection.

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

Celery cần Redis cùng Worker; Beat chỉ cần để chạy lịch. Trên Windows, có thể chạy Redis trong Docker:

```powershell
docker run -d --name dealhunter-redis -p 127.0.0.1:6379:6379 redis:7-alpine
```

Nếu container đã tồn tại:

```powershell
docker start dealhunter-redis
```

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

## 10. Các API chính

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

Đặc tả request/response đầy đủ: `openapi/openapi.yaml`.

## 11. Khởi động lại và xử lý lỗi thường gặp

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

### Đồng đội không gọi được `127.0.0.1` của bạn

Đây là hành vi bình thường: địa chỉ loopback chỉ trỏ về máy đang chạy API. Mỗi người có thể chạy API local kết nối Neon bằng URL cá nhân, hoặc team deploy backend lên server để có một API URL chung.

## 12. Bảo mật và quy tắc database team

- Không commit/gửi `.env`, Neon connection string, JWT secret, Admin password hoặc AccessTrade key.
- Không chạy migration, seed hoặc SQL ghi/xóa trực tiếp trên Neon dùng chung nếu chưa thống nhất.
- Không đặt `AUTO_CREATE_DB=true` cho database dùng chung; dùng Alembic migration đã được review.
- Không đưa database Neon ra Internet công khai. Cấp tài khoản/role riêng với quyền tối thiểu.
- Dữ liệu Neon chỉ được chia sẻ qua database; API chạy local không tự trở thành server dùng chung.
