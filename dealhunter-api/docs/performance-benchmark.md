# Benchmark PostgreSQL, API và Redis/Celery

Repository đã có `scripts/benchmark_vouchers_db.py` để tạo dữ liệu voucher
benchmark và xem `EXPLAIN ANALYZE` cho truy vấn PostgreSQL. Script đó không đo
tải HTTP qua API, Redis hoặc Celery. `scripts/benchmark_stack.py` chạy ba phép
đo tải và một health check:

- Gọi đồng thời `GET /api/v1/vouchers` — đo toàn luồng HTTP, ứng dụng và
  PostgreSQL.
- Chạy cùng truy vấn danh sách voucher trực tiếp trên PostgreSQL để tách latency
  database khỏi phần HTTP/ứng dụng.
- Đo Redis bằng pipeline `PING`, `SET`, `GET`, `DELETE`; key benchmark có tên
  riêng theo lần chạy và được xóa trong pipeline.
- Gửi Celery worker `ping` qua broker Redis và ghi số worker phản hồi cùng
  latency.

Benchmark chỉ đọc dữ liệu nghiệp vụ; không seed, cập nhật hoặc xóa voucher.
Redis chỉ nhận các key tạm thời dành riêng cho lần benchmark. Không dùng lệnh
`--seed` của script database trên Neon/production hoặc database dùng chung.

## Chạy với Docker Compose

Docker Compose chạy API, PostgreSQL, Redis và Celery worker trên network nội bộ;
không cần publish cổng PostgreSQL hoặc Redis ra máy host. Từ thư mục
`dealhunter-api`:

```powershell
docker compose up -d --build web celery_worker
docker compose exec web flask --app manage db upgrade
docker compose --profile benchmark run --rm benchmark
```

Chỉ chạy migration nếu đây là database local mới hoặc nhóm đã xác nhận cần
migrate. Để thay đổi số lượng request, độ đồng thời và lưu kết quả JSON:

```powershell
docker compose --profile benchmark run --rm benchmark `
  --requests 500 `
  --redis-operations 500 `
  --concurrency 20 `
  --page-size 20 `
  --output /tmp/dealhunter-benchmark.json
```

Mặc định benchmark thực hiện 200 request API, 200 truy vấn PostgreSQL trực tiếp
và 200 vòng Redis với tối đa 10 client đồng thời. Giới hạn được chặn ở 100
client đồng thời và 100.000 lượt cho mỗi loại phép đo. Hãy bắt đầu ở giá trị mặc định, rồi tăng tải từ từ; không
chạy trên server hoặc database production nếu chưa được nhóm cho phép.

`celery_worker` phải đang khỏe để phép đo đầy đủ thành công. Nếu chỉ muốn đo
API/PostgreSQL và Redis, không kiểm tra worker:

```powershell
docker compose --profile benchmark run --rm benchmark --skip-celery
```

## Chạy từ máy host

Nếu API và Redis đã chạy trên máy host, kích hoạt virtualenv rồi chạy:

```powershell
$env:PYTHONPATH = "src"
$env:CELERY_BROKER_URL = "redis://127.0.0.1:6379/0"
$env:CELERY_RESULT_BACKEND = "redis://127.0.0.1:6379/1"
# DATABASE_URL được đọc từ .env; có thể truyền --database-url nếu cần.
python scripts/benchmark_stack.py `
  --base-url http://127.0.0.1:8000/api/v1 `
  --requests 200 `
  --redis-operations 200 `
  --concurrency 10
```

Có thể đặt `DEALHUNTER_BENCH_REDIS_URL` để đo Redis khác với broker Celery.
`--skip-celery` bỏ qua yêu cầu worker nếu Redis độc lập được chỉ định. Không
đưa URL chứa mật khẩu vào command line hoặc chia sẻ report có chứa thông tin
nhạy cảm.

## Đọc kết quả

Report JSON và console hiển thị throughput (`ops/s`), lỗi, latency
`p50/p95/p99` và latency tối đa cho API, PostgreSQL trực tiếp và Redis; Celery
hiển thị số worker phản hồi cùng latency của ping. Latency API bao gồm HTTP,
xử lý ứng dụng và truy vấn PostgreSQL; phép đo PostgreSQL trực tiếp chạy truy
vấn SELECT tương ứng mà không qua ứng dụng. So sánh các lần chạy trên cùng máy,
cùng dữ liệu và cấu hình, sau khi hoàn tất warm-up. Script không áp ngưỡng
đạt/trượt cố định vì ngưỡng cần được xác định theo môi trường triển khai.
