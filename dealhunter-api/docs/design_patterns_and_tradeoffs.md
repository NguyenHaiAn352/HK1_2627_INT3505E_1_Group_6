# API Design Patterns Specification — DealHunter API

| Thuộc tính     | Giá trị                                                     |
| -------------- | ----------------------------------------------------------- |
| Dự án          | DealHunter — Smart E-commerce Voucher Aggregator            |
| Phiên bản      | 1.0 (Bao phủ API v1 & v2)                                   |
| Cơ sở dữ liệu  | PostgreSQL 15+ / SQLAlchemy 2.x                             |
| Đặc tả OpenAPI | `openapi/openapi.yaml` (v1), `openapi/openapi_v2.yaml` (v2) |

---

<!-- ## Mục lục

- [1. Tổng quan & Bản đồ 5 họ API Design Patterns](#1-tổng-quan--bản-đồ-5-họ-api-design-patterns)
- [2. CRUD](#2-crud)
  - [2.1. Standard Methods & Tính Idempotent](#21-standard-methods--tính-idempotent)
  - [2.2. Partial Update (Tránh bẫy của PUT)](#22-partial-update-tránh-bẫy-của-put)
- [3. Truy vấn & Xử lý hàng loạt (Pagination, Filtering & Batch)](#3-truy-vấn--xử-lý-hàng-loạt-pagination-filtering--batch)
  - [3.1. Phân trang: Offset (v1) vs. Cursor-based Pagination (v2)](#31-phân-trang-offset-v1-vs-cursor-based-pagination-v2)
  - [3.2. Lọc dữ liệu (Filtering) kết hợp Phân trang](#32-lọc-dữ-liệu-filtering-kết-hợp-phân-trang)
- [4. Quan hệ tài nguyên (References & Association Resources)](#4-quan-hệ-tài-nguyên-references--association-resources)
  - [4.1. Tham chiếu chéo (Cross References)](#41-tham-chiếu-chéo-cross-references)
  - [4.2. Tài nguyên liên kết (Association Resources)](#42-tài-nguyên-liên-kết-association-resources)
- [5. Xử lý Bất đồng bộ & Hướng sự kiện (LRO, Jobs & Webhooks)](#5-xử-lý-bất-đồng-bộ--hướng-sự-kiện-lro-jobs--webhooks)
  - [5.1. Long-Running Operations (LRO) & Collection Runs](#51-long-running-operations-lro--collection-runs)
  - [5.2. Rerunnable Jobs (Celery Beat Scheduler)](#52-rerunnable-jobs-celery-beat-scheduler)
  - [5.3. Event-Driven & Notification / Webhook Pattern](#53-event-driven--notification--webhook-pattern)
- [6. Tính bền vững & Chịu lỗi (Resilience Patterns)](#6-tính-bền-vững--chịu-lỗi-resilience-patterns)
  - [6.1. Request Deduplication & Idempotency](#61-request-deduplication--idempotency)
  - [6.2. Request Retrial & Rate Limiting](#62-request-retrial--rate-limiting)
- [7. Đánh giá Tác động Hiệu năng, Đánh đổi & Anti-Patterns](#7-đánh-giá-tác-động-hiệu-năng-đánh-đổi--anti-patterns)
  - [7.1. Bảng tổng hợp Đánh đổi (Trade-offs Board) của các Pattern](#71-bảng-tổng-hợp-đánh-đổi-trade-offs-board-của-các-pattern)
  - [7.2. Danh sách Anti-Patterns đã phòng tránh](#72-danh-sách-anti-patterns-đã-phòng-tránh) -->

---

## 1. Tổng quan & Bản đồ 5 họ API Design Patterns

Một API tốt cần đạt 4 tiêu chí: **Vận hành được** (rõ ràng khi lỗi/gọi lại), **Diễn đạt đủ** (đúng nhu cầu người dùng), **Đơn giản** (ít khái niệm phải nhớ), và **Dự đoán được** (hành vi nhất quán).

Bảng dưới đây tổng hợp việc áp dụng **5 họ patterns** vào hệ thống **DealHunter**:

| Họ Pattern              | Mẫu thiết kế cụ thể                                     | Trạng thái trong DealHunter                | Vị trí / Thành phần áp dụng                                                  |
| ----------------------- | ------------------------------------------------------- | ------------------------------------------ | ---------------------------------------------------------------------------- |
| **1. CRUD lõi**         | Standard Methods (`GET`, `POST`, `PATCH`, `DELETE`)     | Đã áp dụng                                 | `vouchers`, `users`, `user_preferences`, `notifications`                     |
| **1. CRUD lõi**         | Partial Update (`PATCH`) & Partial Retrieval (`fields`) | Đã áp dụng (`PATCH`) / Đề xuất (`fields`)  | Cập nhật cấu hình `user_preferences`, trạng thái `notifications`             |
| **1. CRUD lõi**         | Custom Methods (`:action`)                              | Đề xuất / Mở rộng                          | Kích hoạt thu thập thủ công (`:collect`), thu hồi token (`:revoke`)          |
| **2. Truy vấn & Batch** | Offset Pagination (v1) & Cursor Pagination (v2)         | Đã áp dụng                                 | `GET /api/v1/vouchers` (Offset) & `GET /api/v2/vouchers` (Cursor)            |
| **2. Truy vấn & Batch** | Query Filtering                                         | Đã áp dụng                                 | Lọc theo `platform_id`, `status`, `discount_type`, `expiry_date`             |
| **2. Truy vấn & Batch** | Batch Operations (`:batchDelete`, `:batchRead`)         | Đề xuất / Mở rộng                          | Đánh dấu đã đọc nhiều `notifications` hoặc xóa nhiều voucher đã lưu          |
| **3. Quan hệ**          | Cross References (`UUID` Foreign Keys)                  | Đã áp dụng                                 | `vouchers.platform_id`, `refresh_tokens.user_id`                             |
| **3. Quan hệ**          | Association Resources (Tài nguyên cầu nối)              | Đã áp dụng                                 | `user_saved_vouchers` (User ↔ Voucher), `user_preferences` (User ↔ Platform) |
| **4. Bất đồng bộ**      | Long-Running Operations (LRO)                           | Đã áp dụng (mô hình hóa DB)                | Bảng `collection_runs` theo dõi trạng thái tác vụ thu thập dài               |
| **4. Bất đồng bộ**      | Rerunnable Jobs                                         | Đã áp dụng                                 | Celery Beat (`triggered_by = 'SCHEDULER'`) & Admin trigger (`'ADMIN'`)       |
| **4. Bất đồng bộ**      | Event-Driven / Webhook Push                             | Nội bộ (`notifications`) / Đề xuất Webhook | Hệ thống sinh `notifications` (`NEW_MATCH`, `DEAL_IMPROVED`)                 |
| **5. Bền vững**         | Request Deduplication & Idempotency                     | Đã áp dụng                                 | `dedup_key` trên `vouchers`, ràng buộc `UNIQUE` chống trùng sự kiện          |
| **5. Bền vững**         | Retry, Exponential Backoff & Rate Limiting              | Đã áp dụng                                 | Rate limiting trên API; Retry/backoff khi gọi Accesstrade API                |

---

## 2. CRUD

### 2.1. Standard Methods & Tính Idempotent

DealHunter tuân thủ ngữ nghĩa chuẩn của HTTP để đảm bảo client dự đoán được hành vi khi gọi lại (retry):

| HTTP Method | Ngữ nghĩa hoạt động                     | Tính Idempotent    | Áp dụng tại DealHunter API                                               |
| ----------- | --------------------------------------- | ------------------ | ------------------------------------------------------------------------ |
| `GET`       | Đọc một tài nguyên hoặc liệt kê tập hợp | **Có** (Safe)      | `GET /api/v1/vouchers`, `GET /api/v2/vouchers`, `GET /api/v1/platforms`  |
| `POST`      | Tạo mới tài nguyên trong collection     | **Không mặc định** | Đăng ký `users`, tạo `user_preferences`, kích hoạt `collection_runs`     |
| `PUT`       | Thay thế toàn bộ biểu diễn tài nguyên   | **Có**             | Hạn chế dùng cho cập nhật một phần để tránh ghi đè dữ liệu thiếu         |
| `PATCH`     | Cập nhật một phần tài nguyên            | **Không mặc định** | Cập nhật từng trường của `user_preferences` hoặc `is_read` của thông báo |
| `DELETE`    | Xóa liên kết hoặc hủy tài nguyên        | **Có**             | Bỏ lưu voucher (`user_saved_vouchers`), xóa bộ tiêu chí săn deal         |

> **Nguyên tắc thiết kế:** Các phương thức `GET`, `PUT`, `DELETE` đảm bảo tính idempotent (gọi lặp lại nhiều lần tạo ra cùng trạng thái trên server). Các thao tác `POST` tạo tài nguyên có tác dụng phụ (như tạo `notifications` hoặc lưu voucher) được bảo vệ thêm bằng khóa chống trùng.

- **Đánh đổi (Trade-offs):** Tuân thủ chuẩn HTTP giúp API nhất quán và dễ dự đoán, nhưng các hành vi nghiệp vụ đặc thù (như kích hoạt collector hay thu hồi toàn bộ phiên) khó diễn đạt tự nhiên nếu chỉ ép vào 5 động từ CRUD chuẩn.

### 2.2. Partial Update (Tránh bẫy của PUT)

- **Vấn đề (Motivation):** Tài nguyên `user_preferences` có nhiều trường cấu hình (`platform_id`, `min_discount`, `min_order_value`, `is_active`). Nếu dùng `PUT` chỉ gửi `{"is_active": false}`, các trường không gửi có nguy cơ bị ghi đè về `NULL` hoặc giá trị mặc định.
- **Giải pháp (Implementation):** Sử dụng `PATCH` (theo chuẩn JSON Merge Patch) để chỉ cập nhật trường được chỉ định và giữ nguyên các trường còn lại:

```http
PATCH /api/v1/preferences/550e8400-e29b-41d4-a716-446655440010
Content-Type: application/json

{
  "is_active": false
}
```

- **Đánh đổi (Trade-offs):** Giảm dung lượng payload và tránh rủi ro ghi đè ngoài ý muốn, nhưng server phải xử lý logic phân biệt rõ giữa trường _không xuất hiện trong payload_ (giữ nguyên) và trường _gửi giá trị `null`_ (xóa giá trị cột nullable như `min_order_value = NULL`), đồng thời `PATCH` không mặc nhiên idempotent nếu dùng các phép toán tăng/giảm tương đối.

---

## 3. Truy vấn & Xử lý hàng loạt (Pagination, Filtering & Batch)

### 3.1. Phân trang: Offset (v1) vs. Cursor-based Pagination (v2)

Trong DealHunter, danh sách `vouchers` tăng trưởng liên tục theo chu kỳ thu thập từ Accesstrade API. Hệ thống duy trì song song hai cơ chế qua URL-based versioning (`/api/v1` và `/api/v2`):

#### So sánh kiến trúc V1 (Offset) và V2 (Cursor)

| Tiêu chí              | API v1 (`/api/v1/vouchers`)                        | API v2 (`/api/v2/vouchers`)                                          |
| --------------------- | -------------------------------------------------- | -------------------------------------------------------------------- |
| **Mẫu thiết kế**      | Offset / Page-based Pagination                     | Cursor / Keyset Pagination                                           |
| **Tham số Query**     | `page`, `page_size`                                | `limit`, `cursor`                                                    |
| **Truy vấn SQL**      | `LIMIT`, `OFFSET` và `COUNT(*)`                    | Keyset `WHERE` + `ORDER BY created_at DESC, id DESC`                 |
| **Metadata trả về**   | `{"page": 1, "page_size": 5, "total": 12}`         | `{"limit": 5, "has_more": true, "next_cursor": "<token>"}`           |
| **Rủi ro lệch trang** | **Cao** (khi có voucher mới chèn vào hoặc hết hạn) | **Thấp** (neo vị trí cố định theo `(created_at, id)`)                |
| **Hiệu năng tập lớn** | Giảm dần khi `OFFSET` lớn; tốn chi phí `COUNT(*)`  | Ổn định nhờ index `(created_at DESC, id DESC)`; lấy `limit + 1` dòng |

- **Đánh đổi (Trade-offs):**
  - **Offset Pagination (v1):** Dễ triển khai, cho phép nhảy trực tiếp tới trang số $N$ và biết tổng số bản ghi (`total`), nhưng hiệu năng suy giảm theo độ sâu `OFFSET`, tốn chi phí `COUNT(*)` và dễ bị trùng/sót item khi dữ liệu biến động.
  - **Cursor Pagination (v2):** Giữ tốc độ truy vấn ổn định trên tập dữ liệu lớn và chống lệch trang, nhưng đánh đổi bằng việc không thể nhảy tới trang bất kỳ, không trả về `total`, buộc phải khóa thứ tự sắp xếp cố định (`created_at DESC, id DESC`), và tốn chi phí ký/xác thực chữ ký cursor token.

### 3.2. Lọc dữ liệu (Filtering) kết hợp Phân trang

- **Nguyên tắc:** Thu hẹp tập dữ liệu bằng `query params` trước khi phân trang; chỉ mở lọc trên các cột đã đánh chỉ mục (`INDEX (status, platform_id, expiry_date)`).
- **Ví dụ truy vấn kết hợp:**

```http
GET /api/v2/vouchers?status=ACTIVE&platform_id=550e8400-e29b-41d4-a716-446655440003&limit=20&cursor=<signed-cursor>
```

- **Đánh đổi (Trade-offs):** Giới hạn các trường được phép lọc giúp bảo vệ database khỏi full-table scan và dễ tối ưu index, nhưng giảm sự linh hoạt nếu client muốn truy vấn tổ hợp điều kiện tùy ý; đồng thời ở v2, mỗi lần đổi bộ lọc client bắt buộc hủy cursor cũ và tải lại từ đầu.

---

## 4. Quan hệ tài nguyên (References & Association Resources)

### 4.1. Tham chiếu chéo (Cross References)

Khi một tài nguyên chỉ trỏ tới tài nguyên cha mà không mang dữ liệu riêng trên mối liên kết, DealHunter lưu khóa ngoại `UUID`:

- **Ví dụ:** Bảng `vouchers` lưu `platform_id` trỏ tới `platforms.id` thay vì nhúng toàn bộ đối tượng `platform` (`name`, `base_url`, `status`) vào mỗi voucher.
- **Lợi ích:** Tránh trùng lặp dữ liệu và tránh dữ liệu lạc hậu khi thông tin sàn thay đổi. Có thể nhúng chọn lọc các trường hiển thị cơ bản (như `platform_name`, `platform_slug`) ở tầng response DTO nếu cần tối ưu số lần gọi API của frontend.
- **Đánh đổi (Trade-offs):** Giữ payload nhẹ và đảm bảo nguồn chân lý duy nhất (Single Source of Truth), nhưng client có thể phải thực hiện thêm request (`N+1` calls) để lấy thông tin chi tiết của tài nguyên được tham chiếu nếu server không hỗ trợ nhúng chọn lọc.

### 4.2. Tài nguyên liên kết (Association Resources)

Khi mối quan hệ nhiều–nhiều (Many-to-Many) tự thân nó mang metadata hoặc trạng thái riêng, hệ thống mô hình hóa thành một **tài nguyên cầu nối (Association Resource)** độc lập:

| Quan hệ                        | Tài nguyên cầu nối    | Metadata lưu trên mối liên kết                               | Ràng buộc duy nhất                                |
| ------------------------------ | --------------------- | ------------------------------------------------------------ | ------------------------------------------------- |
| `users` ↔ `vouchers`           | `user_saved_vouchers` | `id`, `created_at` (thời điểm lưu)                           | `UNIQUE (user_id, voucher_id)`                    |
| `users` ↔ `platforms`          | `user_preferences`    | `min_discount`, `min_order_value`, `is_active`, `updated_at` | Cho phép nhiều bộ tiêu chí                        |
| `users` ↔ `vouchers` (Sự kiện) | `notifications`       | `notification_type`, `title`, `message`, `is_read`           | `UNIQUE (user_id, voucher_id, notification_type)` |

- **Lợi ích mở rộng:** Nhờ thiết kế `user_preferences` dưới dạng Association Resource, người dùng có thể cập nhật từng tiêu chí (`PATCH /api/v1/preferences/{id}`) hoặc tạm tắt theo dõi (`is_active = false`) mà không cần xóa cấu hình.
- **Đánh đổi (Trade-offs):** Rất linh hoạt để lưu trữ trạng thái, vai trò hoặc thời điểm phát sinh trên từng liên kết và dễ mở rộng sau này, nhưng làm tăng số lượng thực thể/endpoint mà client cần quản lý so với các phương thức gắn/gỡ trực tiếp (`:add` / `:remove`).

---

## 5. Xử lý Bất đồng bộ & Hướng sự kiện (LRO, Jobs & Webhooks)

### 5.1. Long-Running Operations (LRO) & Collection Runs

- **Động lực:** Quá trình gọi `GET https://api.accesstrade.vn/v1/offers_informations`, phân trang toàn bộ dữ liệu, chạy Regex bóc tách ưu đãi và UPSERT vào PostgreSQL mất nhiều thời gian. Giữ kết nối HTTP đồng bộ dễ gây timeout.
- **Triển khai trong DealHunter (`collection_runs`):**
  1. **Khởi tạo:** Admin kích hoạt thu thập → server tạo bản ghi trong `collection_runs` với `status = 'PENDING'` (tương đương trả về `HTTP 202 Accepted` kèm `operation_id`).
  2. **Thực thi nền:** Celery worker xử lý và cập nhật `status = 'RUNNING'`.
  3. **Hoàn tất / Lỗi:** Client/Admin kiểm tra tiến độ qua `GET /api/v1/collection-runs/{id}`:
     - Thành công: `status = 'SUCCESS'`, kèm `finished_at` và `collected_count`.
     - Thất bại: `status = 'FAILED'`, kèm chi tiết tại `error_message`.

```json
{
  "id": "550e8400-e29b-41d4-a716-446655440999",
  "platform_id": null,
  "triggered_by": "ADMIN",
  "status": "SUCCESS",
  "started_at": "2026-12-15T08:00:00Z",
  "finished_at": "2026-12-15T08:01:42Z",
  "collected_count": 348,
  "error_message": null
}
```

- **Đánh đổi (Trade-offs):** Tránh nghẽn worker HTTP, chống timeout kết nối và cho phép client tra cứu lại trạng thái nếu ngắt mạng giữa chừng; đổi lại, kiến trúc phức tạp hơn do cần hàng đợi tác vụ nền (Celery/Redis), cơ chế lưu trữ trạng thái `collection_runs`, và client phải thực hiện polling định kỳ.

### 5.2. Rerunnable Jobs (Celery Beat Scheduler)

- **Mẫu thiết kế:** Tách biệt **cấu hình lịch chạy (Job Definition)** khỏi **từng lần thực thi (Execution History)**.
- **Áp dụng:** Celery Beat định kỳ kích hoạt tác vụ thu thập voucher cho các nền tảng `ACTIVE`. Mỗi lần chạy sinh ra một bản ghi độc lập trong `collection_runs` với `triggered_by = 'SCHEDULER'`, lưu lại lịch sử kiểm toán mà không ghi đè kết quả các lần trước.
- **Đánh đổi (Trade-offs):** Dễ tái sử dụng cấu hình, hỗ trợ chạy song song cả định kỳ lẫn thủ công (`ADMIN`) và lưu vết đầy đủ; nhưng bảng lịch sử `collection_runs` sẽ tăng trưởng theo thời gian và cần chính sách dọn dẹp/lưu trữ dữ liệu cũ.

### 5.3. Event-Driven & Notification / Webhook Pattern

Hiện tại DealHunter thực hiện cơ chế hướng sự kiện nội bộ thông qua bảng `notifications`:

- **Luồng sự kiện:** Khi `VoucherNormalizer` lưu voucher mới hoặc cập nhật mức giảm tốt hơn, hệ thống đối chiếu với `user_preferences` (`is_active = TRUE`) và sinh sự kiện `NEW_MATCH` hoặc `DEAL_IMPROVED`.
- **Đánh đổi (Trade-offs):** Giảm tải việc client phải quét liên tục dữ liệu mới và phản ứng kịp thời khi có deal tốt; nhưng nếu mở rộng sang Webhook đẩy ra bên ngoài, hệ thống chỉ đảm bảo giao tối thiểu một lần (_at-least-once_), đòi hỏi cơ chế retry có giới hạn ở phía gửi và xác thực chữ ký + chống xử lý trùng (`event_id`) ở phía nhận.

---

## 6. Tính bền vững & Chịu lỗi (Resilience Patterns)

### 6.1. Request Deduplication & Idempotency

Hệ thống áp dụng chống trùng lặp ở cả tầng API và tầng thu thập dữ liệu:

1. **Tầng thu thập dữ liệu (Idempotent UPSERT):**
   - Mỗi voucher chuẩn hóa từ Accesstrade API được gán `dedup_key` theo 3 cấp độ (`ext:<id>`, `code:<normalized_code>`, hoặc `fp:<fingerprint>`).
   - Ràng buộc `UNIQUE (platform_id, dedup_key)` đảm bảo việc chạy lại job thu thập nhiều lần không bao giờ tạo ra bản ghi voucher trùng lặp, mà chỉ cập nhật `last_verified_at` và thông tin ưu đãi mới nhất.
2. **Tầng sự kiện & người dùng:**
   - Ràng buộc `UNIQUE (user_id, voucher_id, notification_type)` trên `notifications` chống phát trùng thông báo khi job chạy lại.
   - Ràng buộc `UNIQUE (user_id, voucher_id)` trên `user_saved_vouchers` giúp thao tác lưu voucher an toàn khi client retry.

- **Đánh đổi (Trade-offs):** Đảm bảo an toàn tuyệt đối trước các lỗi mạng gây gửi trùng request hoặc chạy lại batch job, nhưng phát sinh chi phí tính toán khóa chống trùng (`dedup_key`), duy trì các chỉ mục `UNIQUE` trên database và tốn bộ nhớ lưu trữ khóa/trạng thái kiểm tra trùng.

### 6.2. Request Retrial & Rate Limiting

- **Phân loại mã lỗi khi Retry (phía Collector & Client):**
  - **Được phép Retry:** `408 Request Timeout`, `429 Too Many Requests`, `502 Bad Gateway`, `503 Service Unavailable`, `504 Gateway Timeout`.
  - **Không Retry mù quáng:** `400 Bad Request` (cursor sai/hết hạn), `401 Unauthorized` (token hết hạn — cần dùng `refresh_tokens` để xoay vòng), `403 Forbidden`, `404 Not Found`, `422 Unprocessable Content`.
- **Bảo vệ server (Rate Limiting):** DealHunter API áp đặt giới hạn tần suất request cho các request gửi tới `/auth` (10 requests/phút) và `/vouchers` (30 requests/phút).
- **Đánh đổi (Trade-offs):** Rate limiting và retry có kiểm soát giúp bảo vệ server khỏi quá tải và tự phục hồi sau các lỗi mạng tạm thời, nhưng làm tăng độ trễ (latency) khi gặp lỗi và đòi hỏi client phải xử lý hợp lệ mã `429` (tôn trọng thời gian chờ) thay vì gọi lại dồn dập.

---

## 7. Đánh giá Tác động Hiệu năng, Đánh đổi & Anti-Patterns

### 7.1. Bảng tổng hợp Đánh đổi (Trade-offs Board) của các Pattern

| Pattern áp dụng                                | Lợi ích / Giá trị đạt được                                                                | Chi phí / Đánh đổi (Trade-offs)                                                                     |
| ---------------------------------------------- | ----------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------- |
| **Standard HTTP Methods**                      | Hành vi nhất quán, dễ dự đoán, tận dụng được ngữ nghĩa idempotent của HTTP (`GET/DELETE`) | Hạn chế khi biểu diễn các hành vi nghiệp vụ phức tạp không thuần CRUD                               |
| **Partial Update (`PATCH`)**                   | Giảm payload mạng, tránh bẫy ghi đè trường thiếu của `PUT`                                | Logic server phức tạp hơn (phân biệt thiếu trường vs. gửi `null`); không mặc nhiên idempotent       |
| **Offset Pagination (v1)**                     | Dễ triển khai, cho phép nhảy tới trang bất kỳ, trả về tổng số bản ghi (`total`)           | Tốn chi phí `COUNT(*)` và `OFFSET` lớn; dễ lệch/trùng bản ghi khi dữ liệu thay đổi                  |
| **Cursor Pagination (v2)**                     | Loại bỏ `OFFSET` và `COUNT(*)`; ổn định khi dữ liệu thay đổi nhờ `(created_at, id)`       | Không nhảy tới trang số $N$ bất kỳ; không trả về `total`; khóa cứng thứ tự sắp xếp                  |
| **Query Filtering**                            | Thu hẹp tập kết quả nhanh và gọn, chỉ lấy được những gì client cần                        | Giới hạn chỉ lọc được trên các trường cho phép, giảm tính tùy biến truy vấn tự do                   |
| **Cross References (`UUID` FK)**               | Dữ liệu chuẩn hóa, không trùng lặp, tránh thông tin sàn bị lạc hậu                        | Client có thể cần gọi thêm request (`N+1`) để lấy chi tiết thực thể tham chiếu nếu không nhúng DTO  |
| **Association Resources**                      | Lưu được metadata/trạng thái riêng trên quan hệ N–N (`user_preferences`, `notifications`) | Tăng số lượng bảng, tài nguyên và endpoint mà client phải tương tác                                 |
| **Async Collection (`collection_runs` LRO)**   | Giải phóng worker HTTP ngay lập tức, chống timeout, lưu vết trạng thái chạy               | Tăng độ phức tạp hạ tầng (Celery/Redis broker); client phải polling để biết kết quả                 |
| **Rerunnable Jobs (Celery Beat)**              | Tách cấu hình lịch chạy khỏi lịch sử thực thi; chạy được cả định kỳ lẫn thủ công          | Bảng lịch sử `collection_runs` tăng trưởng liên tục, cần cơ chế lưu trữ/dọn dẹp định kỳ             |
| **Event-Driven Notifications**                 | Thông báo chủ động khi khớp tiêu chí (`NEW_MATCH`, `DEAL_IMPROVED`), giảm polling         | Mở rộng sang Webhook cần xử lý _at-least-once delivery_, retry có giới hạn và chống trùng phía nhận |
| **Idempotent UPSERT (`dedup_key` & `UNIQUE`)** | Chống trùng dữ liệu tuyệt đối khi chạy lại collector hoặc retry sự kiện                   | Tốn chi phí tính `dedup_key`, duy trì chỉ mục `UNIQUE` khi ghi và bộ nhớ lưu khóa chống trùng       |
| **Rate Limiting & Controlled Retry**           | Bảo vệ `/auth` (10 req/m) và `/vouchers` (30 req/m) khỏi quá tải; phục hồi lỗi tạm thời   | Tăng độ trễ phản hồi khi bị giới hạn; client phải cài đặt backoff/xử lý lỗi `429` đúng cách         |

### 7.2. Danh sách Anti-Patterns đã phòng tránh

- **Không nhét action vào query flag:** Dùng đường dẫn phân cấp rõ nghĩa hoặc custom method `:action` thay vì `?do=export`.
- **Không dùng cấu trúc phân cấp quá sâu:** Giữ URL phẳng và gọn (`/api/v2/vouchers`, `/api/v1/notifications/{id}`) thay vì lồng ghép nhiều tầng như `/users/{id}/platforms/{pid}/preferences/{pref_id}/notifications`.
- **Không dùng `PUT` để cập nhật một phần:** Dùng `PATCH` cho các cập nhật cục bộ để tránh mất dữ liệu trường không gửi.
- **Không phá vỡ client cũ khi nâng cấp phân trang:** Cô lập breaking change từ Offset sang Cursor sang `/api/v2` trong khi vẫn duy trì `/api/v1` ổn định.
