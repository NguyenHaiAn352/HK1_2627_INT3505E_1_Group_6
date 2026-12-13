# API Lifecycle Management & Developer Experience

## 1. Tổng quan

DealHunter API áp dụng quản lý vòng đời API nhằm:

- Duy trì khả năng tương thích với các client hiện tại.
- Cho phép phát triển các phiên bản API mới.
- Kiểm soát các thay đổi phá vỡ tính tương thích.
- Cung cấp tài liệu và hướng dẫn migration cho developer.
- Đảm bảo chất lượng API thông qua automated testing.

## 2. API Versioning Strategy

Hệ thống sử dụng URL-based versioning.

| Phiên bản | Base URL | Trạng thái |
|---|---|---|
| V1 | `/api/v1` | Maintained |
| V2 | `/api/v2` | Introduced |

API v1 tiếp tục cung cấp các chức năng hiện tại.

API v2 hiện triển khai endpoint danh sách voucher sử dụng
cursor-based pagination. Các endpoint khác vẫn sử dụng v1.

Hai phiên bản sử dụng chung application, service layer
và database, không yêu cầu nhân bản dữ liệu.

## 3. Backward Compatibility

Các thay đổi tương thích ngược có thể được triển khai
trong cùng phiên bản API:

- Bổ sung endpoint mới.
- Bổ sung tham số request không bắt buộc.
- Bổ sung trường response nếu contract cho phép.
- Sửa lỗi mà không thay đổi hành vi đã cam kết.
- Tối ưu hiệu năng truy vấn database.

Các thay đổi không tương thích cần được xem xét triển khai
trong phiên bản API mới:

- Xóa hoặc đổi tên endpoint.
- Xóa hoặc đổi tên trường response bắt buộc.
- Thay đổi kiểu dữ liệu.
- Thay đổi tham số bắt buộc.
- Thay đổi cơ chế xác thực.
- Thay đổi cơ chế phân trang.

## 4. Breaking Change Demonstration

### 4.1. API v1: Offset-based Pagination

Request:

```http
GET /api/v1/vouchers?page=1&page_size=5
```

Response metadata:

```json
{
  "page": 1,
  "page_size": 5,
  "total": 12
}
```

API v1 sử dụng LIMIT, OFFSET và COUNT để phân trang.

Ưu điểm:

- Dễ sử dụng.
- Có thể truy cập trực tiếp một trang.
- Client biết tổng số bản ghi.

Hạn chế:

- OFFSET lớn có thể làm tăng chi phí truy vấn.
- COUNT có thể tốn tài nguyên trên tập dữ liệu lớn.
- Dữ liệu thay đổi giữa các request có thể gây trùng
  hoặc bỏ sót bản ghi.

### 4.2. API v2: Cursor-based Pagination

Request:

```http
GET /api/v2/vouchers?limit=5
```

Response metadata minh họa:

```json
{
  "limit": 5,
  "has_more": true,
  "next_cursor": "<signed-cursor>"
}
```

Request tiếp theo:

```http
GET /api/v2/vouchers?limit=5&cursor=<signed-cursor>
```

API v2 sử dụng keyset pagination với thứ tự:

```sql
ORDER BY created_at DESC, id DESC
```

Điều kiện truy vấn trang tiếp theo:

```sql
WHERE
    created_at < :cursor_created_at
    OR (
        created_at = :cursor_created_at
        AND id < :cursor_id
    )
```

UUID được sử dụng làm tie-breaker khi nhiều voucher
có cùng thời điểm created_at.

API truy xuất limit + 1 bản ghi để xác định has_more.

API v2 không cần COUNT để xác định tổng số bản ghi
và không sử dụng OFFSET để bỏ qua các trang trước.

### 4.3. So sánh hai phiên bản

| Tiêu chí | V1 | V2 |
|---|---|---|
| Cơ chế phân trang | Offset | Cursor |
| Tham số | page, page_size | limit, cursor |
| Tổng số bản ghi | Có | Không |
| Truy cập trang bất kỳ | Có | Không trực tiếp |
| COUNT query | Có | Không |
| OFFSET query | Có | Không |
| Sắp xếp | Client lựa chọn | created_at DESC, id DESC |
| Xác định trang cuối | total | has_more |

### 4.4. Minh họa breaking change

Request sử dụng tham số v1 trên v2:

```http
GET /api/v2/vouchers?page=1&page_size=5
```

Kết quả kiểm thử thực tế:

```http
HTTP/1.1 422 Unprocessable Content
```

Nguyên nhân:

Các tham số page và page_size không tồn tại
trong OpenAPI specification của v2.

Trong khi đó, request tương tự trên v1 vẫn trả về
200 OK.

Điều này chứng minh breaking change được cô lập
trong phiên bản mới mà không phá vỡ client v1.

## 5. Cursor Security

Cursor được ký bằng secret của application.

Cursor chứa thông tin vị trí phân trang và bộ lọc
đã được chuẩn hóa.

Server kiểm tra:

- Tính hợp lệ của cursor.
- Chữ ký cursor.
- Phiên bản cursor.
- Sự tương thích của bộ lọc.

Cursor không hợp lệ, bị chỉnh sửa hoặc được sử dụng
với bộ lọc khác sẽ bị từ chối bằng HTTP 400.

Cursor là opaque token đối với client.

Client không nên tự tạo, giải mã hoặc chỉnh sửa cursor.

Chữ ký giúp bảo vệ tính toàn vẹn, không đồng nghĩa
với mã hóa nội dung hoặc bảo mật thông tin bên trong.

## 6. Deprecation Policy

Đây là chính sách đề xuất cho các phiên bản API
trong tương lai, chưa phải thông báo ngừng hỗ trợ v1.

| Giai đoạn | Thời gian đề xuất | Hoạt động |
|---|---|---|
| Release | T0 | Phát hành phiên bản mới |
| Announcement | T0 + 30 ngày | Thông báo kế hoạch migration |
| Deprecation | T0 + 60 ngày | Đánh dấu phiên bản cũ deprecated |
| Migration period | Đến T0 + 180 ngày | Hỗ trợ client chuyển đổi |
| Sunset review | T0 + 180 ngày | Đánh giá khả năng ngừng hỗ trợ |

Trước khi ngừng hỗ trợ một API:

- Công bố migration guide.
- Thông báo cho developer.
- Cập nhật OpenAPI documentation.
- Theo dõi mức độ sử dụng phiên bản cũ.
- Đánh giá các client chưa migration.
- Thống nhất thời điểm sunset với nhóm phát triển.

Có thể sử dụng các HTTP header sau trong tương lai:

- Deprecation.
- Sunset.
- Link tới migration guide.

Các header này chưa được triển khai trong task hiện tại.

API v1 hiện vẫn được duy trì và chưa có ngày sunset
chính thức.

## 7. Migration Guide: V1 to V2

### Bước 1: Thay đổi endpoint

Từ:

```http
GET /api/v1/vouchers
```

Sang:

```http
GET /api/v2/vouchers
```

### Bước 2: Thay đổi tham số phân trang

- Thay page_size bằng limit.
- Không gửi page.
- Không gửi sort_by hoặc sort_order.
- Sử dụng next_cursor từ response trước.

### Bước 3: Thay đổi cách xác định trang cuối

V1 sử dụng total và page_size.

V2 sử dụng has_more.

### Bước 4: Giữ nguyên bộ lọc

Khi gửi cursor, client phải duy trì bộ lọc
đã sử dụng để lấy cursor đó.

Khi người dùng thay đổi bộ lọc:

- Xóa cursor hiện tại.
- Xóa hoặc thay thế danh sách kết quả cũ.
- Gửi request lấy trang đầu tiên.

### Bước 5: Cập nhật giao diện client

Đối với v2, ưu tiên:

- Load more.
- Infinite scrolling.
- Next page.

Client cần lưu cursor nếu muốn triển khai chức năng
quay lại các trang đã truy cập.

Không nên phụ thuộc vào tổng số trang vì v2
không cung cấp total.

Frontend hiện tại vẫn có thể tiếp tục sử dụng v1.

## 8. API Documentation

Hai phiên bản có OpenAPI specification riêng:

- `openapi/openapi.yaml`
- `openapi/openapi_v2.yaml`

Swagger UI:

- `/api/v1/ui/`
- `/api/v2/ui/`

OpenAPI JSON:

- `/api/v1/openapi.json`
- `/api/v2/openapi.json`

API v2 áp dụng strict request validation
và response validation.

## 9. Testing and Quality Assurance

### 9.1. Automated testing

File:

`tests/test_api_versioning.py`

Tổng cộng 16 test mới, kiểm tra:

- Backward compatibility.
- Cursor pagination.
- UUID tie-breaker.
- Invalid cursor.
- Tampered cursor.
- Cursor filter mismatch.
- Legacy parameter rejection.
- Limit validation.
- Empty result.
- Exact page size.
- Discount filtering.
- Không thực hiện COUNT query.
- OpenAPI contract.

Kết quả:

```text
16 passed
```

### 9.2. PostgreSQL demonstration

Kiểm thử HTTP với backend chạy thực tế
và PostgreSQL local.

| Chỉ số | Kết quả |
|---|---|
| Voucher mẫu | 12 |
| Page sizes | 5, 5, 2 |
| Voucher truy xuất được | 12 |
| Trùng lặp | 0 |
| Bỏ sót | 0 |
| HTTP validation checks | 13/13 PASS |

### 9.3. Full regression

Kết quả ngày 14/12/2026 theo giờ Việt Nam:

```text
181 passed, 16 skipped, 106 warnings,
7 subtests passed in 23.01s
```

Test Isolation giữa Versioning và Security
được xử lý bằng cách duy trì rate limiting
trong fixture của bộ test mới.

### 9.4. Test evidence

- `scripts/seed_api_versioning.py`
- `scripts/demo_api_versioning.py`
- `scripts/verify_api_versioning.py`
- `docs/api_versioning_test_log.txt`

## 10. Limitations and Future Work

- API v2 hiện chỉ triển khai danh sách voucher.
- Frontend chưa migration sang cursor pagination.
- Deprecation policy chưa được kích hoạt.
- Chưa triển khai Deprecation và Sunset headers.
- Chưa benchmark hiệu năng trên hàng triệu bản ghi.
- Chưa kiểm thử đầy đủ concurrent data modifications.
- 16 regression tests bị skipped chưa được xác nhận.

Cursor pagination giúp giảm chi phí liên quan đến
OFFSET và COUNT, nhưng hiệu năng thực tế còn phụ thuộc
vào index, bộ lọc và query execution plan.

## 11. Definition of Done

- [x] URL-based API versioning.
- [x] API v1 backward compatibility.
- [x] API v2 cursor pagination.
- [x] OpenAPI v2 specification.
- [x] Breaking change demonstration.
- [x] Cursor validation.
- [x] PostgreSQL HTTP demonstration.
- [x] Automated regression testing.
- [x] Proposed deprecation policy.
- [x] Migration guide.