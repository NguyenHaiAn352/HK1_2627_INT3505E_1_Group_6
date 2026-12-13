# BÁO CÁO ĐÁNH GIÁ BẢO MẬT VÀ KIỂM THỬ XÂM NHẬP

**Hệ thống:** DealHunter API  
**Ngày kiểm thử:** 13/12/2026  
**Phạm vi:** xác thực JWT, preferences, saved-vouchers, notifications, `/auth/*`, `/vouchers`

## 1. Mục tiêu

Báo cáo ghi lại kết quả đánh giá bảo mật thực nghiệm trên API Flask/Connexion, tập trung vào:

1. Kiểm thử truy cập chéo dữ liệu (IDOR) của User A đối với dữ liệu User B.
2. Kiểm thử access JWT hết hạn và đã bị thu hồi.
3. Kiểm tra và bổ sung giới hạn tốc độ truy cập bằng Flask-Limiter.
4. Tổng hợp rủi ro còn lại và khuyến nghị khắc phục.

## 2. Phương pháp kiểm thử

Kiểm thử được thực hiện bằng Flask test client và các test case tập trung trong [test_security_controls.py](../tests/test_security_controls.py). Mỗi ca thử mô phỏng principal User A, sau đó gửi yêu cầu tới tài nguyên mang quyền sở hữu của User B hoặc tới endpoint cần bảo vệ.

Các kết quả HTTP mong đợi:

- `401 Unauthorized`: token không hợp lệ, hết hạn hoặc đã bị thu hồi.
- `404 Not Found`: tài nguyên không thuộc principal hiện tại.
- `429 Too Many Requests`: vượt giới hạn tốc độ truy cập.
- `200/204`: thao tác hợp lệ của chính chủ tài nguyên.

## 3. Tổng hợp rủi ro

| # | Mức độ | Tệp | Dòng | Rủi ro | Độ tin cậy |
|---|---|---|---|---|---|
| 1 | 🟠 HIGH | [docker-compose.yml](../docker-compose.yml) | 11-12, 82, 117 | Secret JWT và Flask secret có thể dùng giá trị mặc định/dễ đoán, gây nguy cơ giả mạo token | 10/10 |
| 2 | 🟡 MEDIUM | [auth.py](../src/api/controllers/auth.py), [auth_service.py](../src/api/services/auth_service.py) | 77-87, 175-188 | Access JWT không được thu hồi ngay khi người dùng đăng xuất | 10/10 |
| 3 | 🟡 MEDIUM | [requirements.txt](../requirements.txt), [factory.py](../src/api/factory.py), [auth.py](../src/api/controllers/auth.py), [vouchers.py](../src/api/controllers/vouchers.py) | 2-18, 113, 40-179, 8-49 | `/auth/*` và `/vouchers` chưa có giới hạn tốc độ ở tầng ứng dụng | 10/10 |

## 4. Kiểm thử truy cập chéo dữ liệu (IDOR)

### 4.1 Preferences

Endpoint preferences luôn lấy `user_id` từ principal đã xác thực thông qua `require_principal()`. Repository truy vấn preference bằng tổ hợp `user_id` và `preference_id`, do đó User A không thể đọc, sửa hoặc xóa preference của User B.

Tệp liên quan:

- [preferences.py](../src/api/controllers/preferences.py)
- [preference_service.py](../src/api/services/preference_service.py)
- [preference_repository.py](../src/api/repositories/preference_repository.py)

Kết quả:

| Kịch bản | Kết quả |
|---|---|
| User A đọc preference ID của User B | `404 Not Found` |
| User A sửa preference ID của User B | `404 Not Found` |
| User A xóa preference ID của User B | `404 Not Found` |

### 4.2 Saved-vouchers

Saved-voucher repository thực thi câu lệnh `DELETE` chỉ khi đồng thời khớp `saved_voucher_id` và `user_id`. Endpoint không nhận `user_id` do người dùng gửi lên.

Tệp liên quan:

- [saved_vouchers.py](../src/api/controllers/saved_vouchers.py)
- [saved_voucher_repository.py](../src/api/repositories/saved_voucher_repository.py)

Kết quả:

| Kịch bản | Kết quả |
|---|---|
| User A xóa saved-voucher ID của User B | `404 Not Found` |

### 4.3 Notifications

Danh sách notification được lọc theo `user_id`. Trạng thái đọc được cập nhật bằng truy vấn `UPDATE` ràng buộc cả notification ID và `user_id`.

Tệp liên quan:

- [notifications.py](../src/api/controllers/notifications.py)
- [notification_repository.py](../src/api/repositories/notification_repository.py)

Kết quả:

| Kịch bản | Kết quả |
|---|---|
| User A đánh dấu notification của User B đã đọc | `404 Not Found` |

**Kết luận IDOR:** Không phát hiện lỗ hổng đọc hoặc thay đổi dữ liệu chéo người dùng trong ba nhóm tài nguyên đã kiểm thử.

## 5. Kiểm thử token hết hạn và bị thu hồi

Access JWT được xác thực bằng chữ ký và thời gian hết hạn. Khi đăng xuất, JTI của access token được ghi vào denylist kèm thời điểm hết hạn để bearer validator có thể từ chối token ngay lập tức.

Tệp liên quan:

- [auth_service.py](../src/api/services/auth_service.py)
- [auth.py](../src/api/controllers/auth.py)
- [access_token_denylist.py](../src/api/models/access_token_denylist.py)
- [access_token_denylist_repository.py](../src/api/repositories/access_token_denylist_repository.py)
- [20261213_access_token_denylist.py](../alembic/versions/20261213_access_token_denylist.py)

| Kịch bản | Kết quả |
|---|---|
| Access JWT hết hạn | `401 Unauthorized` |
| Access JWT có JTI nằm trong denylist | `401 Unauthorized` |
| Refresh token đã bị thu hồi | `INVALID_REFRESH_TOKEN` |

## 6. Cấu hình và kiểm thử Rate Limiting

Flask-Limiter đã được khởi tạo chung trong ứng dụng.

- `/auth/register`: `10 requests/minute/IP`
- `/auth/login`: `10 requests/minute/IP`
- `/auth/refresh`: `10 requests/minute/IP`
- `/auth/google`: `10 requests/minute/IP`
- `/auth/google/callback`: `10 requests/minute/IP`
- `/auth/google/ticket-exchange`: `10 requests/minute/IP`
- `GET /vouchers`: `30 requests/minute/IP`
- `GET /vouchers/{voucher_id}`: `30 requests/minute/IP`

Docker sử dụng Redis cho bộ đếm, trong khi test/local có thể dùng `memory://`.

```yaml
SECRET_KEY: ${SECRET_KEY:?Set a strong SECRET_KEY in the environment}
JWT_SECRET_KEY: ${JWT_SECRET_KEY:?Set a strong JWT_SECRET_KEY in the environment}
RATELIMIT_STORAGE_URI: redis://redis:6379/2
AUTH_RATE_LIMIT: ${AUTH_RATE_LIMIT:-10 per minute}
VOUCHER_RATE_LIMIT: ${VOUCHER_RATE_LIMIT:-30 per minute}
```

| Kịch bản | Kết quả |
|---|---|
| Gửi 12 yêu cầu `/auth/login` từ một IP | `429 Too Many Requests` |
| Gửi 31 yêu cầu `GET /vouchers` từ một IP | `429 Too Many Requests` |

## 7. Bằng chứng kiểm thử

Lệnh chạy:

```powershell
python -m pytest tests/test_security_controls.py tests/test_api_routes.py -q
```

Kết quả cuối: **12 test passed**, với 61 cảnh báo deprecation không ảnh hưởng kết quả bảo mật.

Bằng chứng:

- [Nhật ký test](security_test_log.txt)
- [Ảnh bằng chứng test](security_test_evidence.png)

## 8. Khuyến nghị bảo mật

### Ưu tiên cao

1. Tạo `SECRET_KEY` và `JWT_SECRET_KEY` bằng các giá trị random có entropy cao; không lưu secret trong Git.
2. Xoay vòng JWT secret và refresh secret theo quy trình bảo mật khi nghi ngờ bị lộ.
3. Bật HTTPS và HSTS tại reverse proxy hoặc load balancer.
4. Giữ `SESSION_COOKIE_SECURE=true` trong production.

### Ưu tiên trung bình

5. Dọn dẹp định kỳ các dòng denylist đã hết hạn bằng `AccessTokenDenylistRepository.purge_expired()`.
6. Theo dõi và cảnh báo khi có nhiều `401`, `403`, `404` hoặc `429` từ cùng IP/principal.
7. Nâng giới hạn xác thực sang kết hợp IP và danh tính người dùng khi endpoint đã biết email hoặc tài khoản.
8. Tích hợp test bảo mật vào CI để phát hiện hồi quy IDOR, expiry và rate limit.

### Cân nhắc vận hành

9. Đặt Redis riêng cho limiter và cấu hình persistence/khả dụng phù hợp tải thực tế.
10. Giới hạn CORS chỉ cho extension và tên miền web đã được phê duyệt.
11. Giữ access token ngắn hạn; refresh token cần tiếp tục sử dụng rotation và revoke family khi phát hiện replay.
