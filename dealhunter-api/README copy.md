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

## 3. Khởi tạo Container qua Docker

Để dựng container của hệ thống trên máy tính locally:

Chuyển sang thư mục chứa folder:

```bash
cd "...\dealhunter-api"
export PYTHONPATH="$(cygpath -w "$PWD/src")"
```

Xay dựng container:

```bash
docker compose up --pull always --build -d
docker compose exec web flask --app manage db upgrade
```

Kiểm tra Docker đã dựng thành công hay chưa thông qua:

```bash
docker compose ps
```

## 4. Khởi tạo dữ liệu đầu tiên của Container

Chạy các lệnh sau để khởi tạo một tài khoản Admin và 3 nền tảng ban đầu:

```bash
read -rsp "Admin password: " DEALHUNTER_ADMIN_PASSWORD
echo
export DEALHUNTER_ADMIN_PASSWORD
docker compose run --rm -e DEALHUNTER_ADMIN_PASSWORD web python scripts/seed_data.py
unset DEALHUNTER_ADMIN_PASSWORD
```

Tài khoản admin sẽ có những giá trị sau:

| Thuộc tính | Giá trị                       |
| ---------- | ----------------------------- |
| Email      | admin@dealhunter.vn           |
| Username   | admin                         |
| Role       | ADMIN                         |
| Password   | Do người triển khai thiết lập |

Danh sách nền tảng được khởi tạo:

- Shopee
- Tiki
- Lazada

Và một voucher/notification gắn liền với tài khoản admin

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

## 5. Kiểm thử hệ thống với Postman Collection

Đảm bảo container chạy trước khi bạn chạy collection.

Từ phần mềm, tạo Workspace mới từ góc trái trên màn hình, khởi tạo path folder nơi bạn lưu source file của hệ thống.

Sau đó, xuất phát từ góc trái phải màn hình, từ ba mục Local Items | Local History | Local Files, chọn Local Items

Sau đó, dưới mục "Collections, bấm "DealHunter API Test Collection", chuyển sang góc trái, chọn Local Environment và chạy Run.

Các thông tin Local Environment có thể được thay đổi dưới mục Environment -> Local Environment
