# DealHunter Dashboard

Frontend React 18 + Vite, bám theo backend commit `e86279c629bb5ae2a633b0faf4d959f82fa2b66b`. Không dùng dữ liệu giả. Không thay đổi backend, database, migrations hoặc OpenAPI.

## Chạy local (Windows CMD)

Terminal 1: chạy backend theo README gốc, cấu hình DATABASE_URL và migration/seed nếu cần. Tại `dealhunter-api` với venv đã cài requirements:

```cmd
set PYTHONPATH=src
python -m api
```

Terminal 2: tại `dealhunter-api/frontend`:

```cmd
npm install
copy .env.example .env
npm run dev
```

Mở địa chỉ Vite in ra (thường http://127.0.0.1:5173). Vite proxy `/api` đến http://127.0.0.1:8000, giữ nguyên `/api/v1`, không cần chỉnh CORS của backend. Nếu API chạy cổng khác sửa VITE_BACKEND_URL rồi khởi động lại Vite. `npm run build` tạo `dist`; triển khai production cần web server HTTPS phục vụ dist và reverse proxy `/api` đến backend. Proxy dev không phải cấu hình production.

## Contract API

- Catalog: GET `/platforms`, `/platforms/{id}`, `/vouchers`, `/vouchers/{id}`. Catalog dùng envelope `data`, danh sách voucher dùng `meta.total`.
- Auth: POST `/auth/register`, `/auth/login`, `/auth/refresh`, `/auth/logout`; đăng ký `display_name`, password tối thiểu 12; refresh `grant_type: refresh_token`. Token giữ trong bộ nhớ, tải lại trang phải đăng nhập lại. Refresh dùng một promise chung để tránh rotate đồng thời.
- Profile: GET/PATCH/DELETE `/users/me` với `display_name`; xóa tài khoản hiện tại.
- Saved: GET/POST `/saved-vouchers`, DELETE `/saved-vouchers/{saved_voucher_id}`. GET chỉ trả record liên kết, gọi GET voucher chi tiết. Lỗi chi tiết vẫn cho phép bỏ lưu record.
- Notifications: GET `/notifications`, PATCH `/notifications/{id}` với `is_read` boolean. Lọc đã đọc/chưa đọc trên client.
- Preferences: GET/POST `/preferences`, GET/PATCH/DELETE `/preferences/{id}`, tất cả trường PreferenceFields.
- ADMIN: GET `/users` (page/per_page/search), DELETE `/users/{user_id}`; POST/PATCH `/platforms`; PATCH/DELETE `/vouchers/{id}` (deactivate, không xóa vật lý); GET/POST `/collection-runs`, GET `/collection-runs/{id}`, POST `/collection-jobs/sync-now`.
- Không tự tạo voucher bằng POST vì OpenAPI hiện tại không cung cấp endpoint đó. Không tự thêm quản lý role hoặc đổi mật khẩu. DELETE `/users/me` cho phép xóa tài khoản hiện tại; ADMIN có thể DELETE `/users/{user_id}` để xóa user khác. Backend xác thực quyền thực tế; frontend ẩn menu ADMIN theo role của `/users/me`.

## Kiểm thử thủ công

1. Đăng ký, đăng nhập user; kiểm tra dashboard tải catalog thật.
2. Tìm/lọc voucher theo sàn, loại, trạng thái; chuyển trang.
3. Lưu voucher, kiểm tra Saved, sao chép code, bỏ lưu bằng ID liên kết.
4. Tạo/sửa/bật/tắt/xóa preference; kiểm tra thông báo và trạng thái đọc.
5. Sửa display_name; đăng xuất. Kiểm tra refresh khi access token hết hạn.
6. Đăng nhập ADMIN; kiểm tra quản trị sàn, voucher, users, collection runs và đồng bộ AccessTrade (chỉ chạy khi backend đã cấu hình provider; tác vụ có thể làm thay đổi database).
7. Dừng API để kiểm tra hiển thị lỗi.

Đã kiểm tra cú pháp JSX/JS bằng TypeScript parser. Chưa build/chạy trình duyệt hay kiểm thử tích hợp DB vì môi trường tạo file không có dependency npm cache và không chạy backend của bạn. Cần `npm install`, `npm run build` và kiểm thử tại máy local. Docker/CI không thay đổi (Dockerfile và compose trong snapshot đang trống).
