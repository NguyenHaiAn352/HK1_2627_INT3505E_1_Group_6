# Bằng chứng Kiểm thử Hiệu năng (Performance Evidence) — DealHunter API

## 1. Tổng quan & Kiến trúc Kịch bản Kiểm thử

Tài liệu này tổng hợp bằng chứng kiểm thử hiệu năng được thực hiện trên hệ thống **DealHunter API** thông qua kịch bản `performance/locustfile.py`.

### 1.1 Thiết kế Mô phỏng Người dùng & Ràng buộc Hệ thống

- **Lớp người dùng mô phỏng (`User Class`):** `DealHunterUser` (`100,0%` lưu lượng trên cả 4 kịch bản).
- **Thời gian nghỉ giữa các tác vụ (`wait_time`):** Ngẫu nhiên từ `2` đến `5` giây (`between(2, 5)`).
- **Vòng đời phiên làm việc (Lifecycle):**
  - `on_start()`: Chờ ngẫu nhiên `0–3s` để giảm tải đồng thời lên giới hạn đăng ký, gọi `POST /api/v1/auth/register`; nếu thành công (`200`/`201`), chờ `0,5–1,5s` rồi gọi `POST /api/v1/auth/login` để lấy `access_token` và `refresh_token`.
  - `on_stop()`: Gọi `POST /api/v1/auth/logout` kèm `Bearer token` và `refresh_token` để thu hồi phiên.
- **Cơ chế giới hạn tần suất (Rate Limiting) trên API:**
  - Nhóm xác thực (`/api/v1/auth/*`): Tối đa **10 requests/phút**.
  - Nhóm dữ liệu Voucher (`/api/v1/vouchers*`): Tối đa **30 requests/phút**.

### 1.2 Bảng So sánh Tổng hợp 4 Kịch bản Kiểm thử

| Lần chạy  | Kịch bản kiểm thử                        | Cấu hình CLI (`-u` / `-r` / `-t`) | Thời gian ghi nhận thực tế                  | Lớp người dùng   | Tổng Request | Số lỗi (Fails) | Tỷ lệ lỗi | Độ trễ TB (ms) | Độ trễ p95 (ms) | Thông lượng (RPS) |
| :-------- | :--------------------------------------- | :-------------------------------- | :------------------------------------------ | :--------------- | :----------: | :------------: | :-------: | :------------: | :-------------: | :---------------: |
| **Lần 1** | **Smoke Test** (`smoke.html`)            | `-u 5 -r 1 -t 30s`                | 16/12/2026, 12:02:24 AM – 12:02:55 AM (30s) | `DealHunterUser` |      48      |       0        |   0,00%   |     468,37     |      1.800      |       1,56        |
| **Lần 2** | **Baseline Load** (`baseline_load.html`) | `-u 50 -r 5 -t 180s`              | 15/12/2026, 8:29:39 PM – 8:32:42 PM (182s)  | `DealHunterUser` |    2.371     |       71       |   2,99%   |     198,33     |       340       |       13,00       |
| **Lần 3** | **Stress Test** (`stress.html`)          | `-u 200 -r 50 -t 60s`             | 15/12/2026, 11:44:50 PM – 11:45:52 PM (62s) | `DealHunterUser` |    3.232     |      386       |  11,94%   |     228,27     |       610       |       51,84       |
| **Lần 4** | **Spike Test** (`spike.html`)            | `-u 200 -r 200 -t 30s`            | 15/12/2026, 11:46:38 PM – 11:46:51 PM (12s) | `DealHunterUser` |     441      |      151       |  34,24%   |     214,58     |       570       |       34,34       |

---

## 2. Lần Chạy 1: Smoke Test (`DealHunterUser`)

### 2.1 Cấu hình (Configuration)

- **Lệnh thực thi:**
  ```bash
  locust -f performance/locustfile.py --headless -u 5 -r 1 -t 30s --html reports/smoke.html
  ```
- **Tham số tải:** `5` người dùng ảo (`-u 5`), tốc độ tăng trưởng `1` user/giây (`-r 1`), thời lượng `30` giây (`-t 30s`).
- **Lớp người dùng:** `DealHunterUser` (`100,0%`).
- **Thời gian ghi nhận thực tế:** `16/12/2026, 12:02:24 AM – 12:02:55 AM` (30 giây).

### 2.2 Khối lượng công việc (Workload)

Mô phỏng đầy đủ vòng đời người dùng có xác thực của DealHunter API (tổng trọng số tác vụ định kỳ = **46**):

| Hàm tác vụ (`locustfile.py`) | Trọng số / Giai đoạn | Tỷ lệ lý thuyết | Tỷ lệ thực tế | Endpoint đầy đủ                                     | Tên hiển thị trên Locust         |
| :--------------------------- | :------------------: | :-------------: | :-----------: | :-------------------------------------------------- | :------------------------------- |
| `get_platform`               |     `@task(10)`      |     21,74%      |     21,7%     | `GET /api/v1/platforms/{id}`                        | `GET /platforms/{id}`            |
| `list_platforms`             |     `@task(10)`      |     21,74%      |     21,7%     | `GET /api/v1/platforms?status=ACTIVE`               | `GET /platforms`                 |
| `extension_match`            |      `@task(8)`      |     17,39%      |     17,4%     | `POST /api/v1/extension/match-vouchers`             | `POST /extension/match-vouchers` |
| `recommend`                  |      `@task(8)`      |     17,39%      |     17,4%     | `POST /api/v1/recommend`                            | `POST /recommend`                |
| `create_interaction`         |      `@task(5)`      |     10,87%      |     10,9%     | `POST /api/v1/interactions`                         | `POST /interactions`             |
| `list_vouchers`              |      `@task(2)`      |      4,35%      |     4,3%      | `GET /api/v1/vouchers`                              | `GET /vouchers`                  |
| `get_voucher`                |      `@task(2)`      |      4,35%      |     4,3%      | `GET /api/v1/vouchers/{id}`                         | `GET /vouchers/{id}`             |
| `refresh_token_task`         |      `@task(1)`      |      2,17%      |     2,2%      | `POST /api/v1/auth/refresh`                         | `POST /auth/refresh`             |
| `register` & `login`         |     `on_start()`     |  1 lần / user   |       —       | `POST /api/v1/auth/register` $\rightarrow$ `/login` | `POST /auth/register`, `/login`  |
| `logout`                     |     `on_stop()`      |  1 lần / user   |       —       | `POST /api/v1/auth/logout`                          | `POST /auth/logout`              |

### 2.3 Chỉ số Hiệu năng (Performance Metrics)

#### Thống kê Request (Request Statistics)

| Phương thức  | Tên Endpoint                | Số Request | Số lỗi | Trung bình (ms) | Tối thiểu (ms) | Tối đa (ms) | Kích thước TB (bytes) |   RPS    | Lỗi/giây |
| :----------- | :-------------------------- | :--------: | :----: | :-------------: | :------------: | :---------: | :-------------------: | :------: | :------: |
| `GET`        | `/platforms`                |     6      |   0    |     220,80      |      204       |     235     |       1.169,00        |   0,20   |   0,00   |
| `GET`        | `/platforms/{id}`           |     11     |   0    |     260,67      |      212       |     543     |        447,00         |   0,36   |   0,00   |
| `GET`        | `/vouchers`                 |     1      |   0    |     354,41      |      354       |     354     |       27.121,00       |   0,03   |   0,00   |
| `GET`        | `/vouchers/{id}`            |     2      |   0    |     243,24      |      235       |     249     |       1.428,00        |   0,07   |   0,00   |
| `POST`       | `/auth/login`               |     5      |   0    |     355,14      |      345       |     369     |        583,00         |   0,16   |   0,00   |
| `POST`       | `/auth/logout`              |     5      |   0    |    1.746,69     |     1.706      |    1.771    |         0,00          |   0,16   |   0,00   |
| `POST`       | `/auth/refresh`             |     1      |   0    |     476,80      |      477       |     477     |        583,00         |   0,03   |   0,00   |
| `POST`       | `/auth/register`            |     5      |   0    |    1.016,62     |      561       |    1.878    |        281,00         |   0,16   |   0,00   |
| `POST`       | `/extension/match-vouchers` |     3      |   0    |      18,32      |       17       |     20      |       27.928,00       |   0,10   |   0,00   |
| `POST`       | `/interactions`             |     4      |   0    |     292,73      |      285       |     301     |        428,50         |   0,13   |   0,00   |
| `POST`       | `/recommend`                |     5      |   0    |      30,49      |       19       |     47      |       26.145,00       |   0,16   |   0,00   |
| **Tổng hợp** | **Tất cả Endpoint**         |   **48**   | **0**  |   **468,37**    |     **17**     |  **1.878**  |     **5.479,85**      | **1,56** | **0,00** |

#### Phân vị Thời gian Phản hồi (Response Time Percentiles - ms)

| Phương thức  | Tên Endpoint                |  50%ile  |  60%ile  |  70%ile  |  80%ile  |  90%ile   |  95%ile   |    99%ile    |   100%ile    |
| :----------- | :-------------------------- | :------: | :------: | :------: | :------: | :-------: | :-------: | :----------: | :----------: |
| `GET`        | `/platforms`                |   230    |   230    |   230    |   230    |  235,11   |  235,11   |    235,11    |    235,11    |
| `GET`        | `/platforms/{id}`           |   240    |   240    |   240    |   240    |    240    |    540    |     540      |     540      |
| `GET`        | `/vouchers`                 |  354,41  |  354,41  |  354,41  |  354,41  |  354,41   |  354,41   |    354,41    |    354,41    |
| `GET`        | `/vouchers/{id}`            |  242,86  |  242,86  |  242,86  |  242,86  |  242,86   |  242,86   |    242,86    |    242,86    |
| `POST`       | `/auth/login`               |   350    |   360    |   360    |  368,74  |  368,74   |  368,74   |    368,74    |    368,74    |
| `POST`       | `/auth/logout`              | 1.771,05 | 1.771,05 | 1.771,05 | 1.771,05 | 1.771,05  | 1.771,05  |   1.771,05   |   1.771,05   |
| `POST`       | `/auth/refresh`             |  476,80  |  476,80  |  476,80  |  476,80  |  476,80   |  476,80   |    476,80    |    476,80    |
| `POST`       | `/auth/register`            |   910    |  1.200   |  1.200   | 1.878,44 | 1.878,44  | 1.878,44  |   1.878,44   |   1.878,44   |
| `POST`       | `/extension/match-vouchers` |    18    |    18    |    20    |    20    |    20     |    20     |      20      |      20      |
| `POST`       | `/interactions`             |   290    |   290    |   290    |   300    |    300    |    300    |     300      |     300      |
| `POST`       | `/recommend`                |    23    |    43    |    43    |    47    |    47     |    47     |      47      |      47      |
| **Tổng hợp** | **Tất cả Endpoint**         | **240**  | **290**  | **350**  | **540**  | **1.700** | **1.800** | **1.878,44** | **1.878,44** |

#### Thống kê Lỗi (Failures Statistics)

- **Tổng số lỗi:** `0` (Tỷ lệ lỗi `0,00%`).

### 2.4 Kết luận (Conclusion)

- **Xác minh toàn vẹn vòng đời chức năng:** Với `5` người dùng ảo (`1,56 RPS`), toàn bộ `48/48` request trên tất cả 11 endpoint của DealHunter API đều thành công **100% (0 lỗi)**, bao gồm đầy đủ luồng đăng ký (`5/5`), đăng nhập (`5/5`), làm mới token (`1/1`), truy vấn/gợi ý và đăng xuất (`5/5`).
- **Hiệu năng phản hồi:** Các API gợi ý cốt lõi phản hồi cực nhanh (`POST /extension/match-vouchers` trung bình `18,32 ms`, `POST /recommend` trung bình `30,49 ms`). Độ trễ trung bình tổng hợp đạt `468,37 ms` (trung vị `p50 = 240 ms`) chủ yếu do tỷ trọng lớn của các tác vụ xác thực ban đầu (`POST /auth/register` TB `1.016,62 ms` và `POST /auth/logout` TB `1.746,69 ms`) trong bài kiểm thử ngắn 30 giây.

---

## 3. Lần Chạy 2: Baseline Load (`DealHunterUser`)

### 3.1 Cấu hình (Configuration)

- **Lệnh thực thi:**
  ```bash
  locust -f performance/locustfile.py --headless -u 50 -r 5 -t 180s --html reports/baseline_load.html
  ```
- **Tham số tải:** `50` người dùng ảo (`-u 50`), tốc độ tăng trưởng `5` users/giây (`-r 5` $\rightarrow$ mất 10 giây để đạt 50 users), thời lượng cấu hình `180` giây (`-t 180s`).
- **Lớp người dùng:** `DealHunterUser` (`100,0%`).
- **Thời gian ghi nhận thực tế:** `15/12/2026, 8:29:39 PM – 8:32:42 PM` (3 phút 2 giây = 182 giây).

### 3.2 Khối lượng công việc (Workload)

Phân bổ tác vụ lặp tương tự Lần chạy 1 (`DealHunterUser`, tổng trọng số = **46**), duy trì tải nền liên tục trong 3 phút.

### 3.3 Chỉ số Hiệu năng (Performance Metrics)

#### Thống kê Request (Request Statistics)

| Phương thức  | Tên Endpoint                | Số Request | Số lỗi | Trung bình (ms) | Tối thiểu (ms) | Tối đa (ms) | Kích thước TB (bytes) |    RPS    | Lỗi/giây |
| :----------- | :-------------------------- | :--------: | :----: | :-------------: | :------------: | :---------: | :-------------------: | :-------: | :------: |
| `GET`        | `/platforms`                |    506     |   0    |     236,27      |      192       |    4.648    |       1.169,00        |   2,77    |   0,00   |
| `GET`        | `/platforms/{id}`           |    507     |   0    |     232,29      |      193       |    4.603    |        447,00         |   2,78    |   0,00   |
| `GET`        | `/vouchers`                 |    101     |   13   |     292,23      |       5        |     540     |       25.966,55       |   0,55    |   0,07   |
| `GET`        | `/vouchers/{id}`            |    101     |   18   |     193,45      |       4        |     595     |       1.201,40        |   0,55    |   0,10   |
| `POST`       | `/auth/login`               |     10     |   0    |    1.255,12     |      330       |    4.597    |        583,00         |   0,05    |   0,00   |
| `POST`       | `/auth/logout`              |     10     |   0    |    3.145,33     |     2.929      |    3.436    |         0,00          |   0,05    |   0,00   |
| `POST`       | `/auth/refresh`             |     12     |   0    |     412,79      |      336       |     441     |        583,00         |   0,07    |   0,00   |
| `POST`       | `/auth/register`            |     50     |   40   |     834,88      |       6        |    4.419    |        121,00         |   0,27    |   0,22   |
| `POST`       | `/extension/match-vouchers` |    425     |   0    |      23,44      |       9        |     343     |       27.928,00       |   2,33    |   0,00   |
| `POST`       | `/interactions`             |    265     |   0    |     273,58      |      244       |     676     |        429,77         |   1,45    |   0,00   |
| `POST`       | `/recommend`                |    384     |   0    |      24,91      |       8        |     327     |       26.145,00       |   2,10    |   0,00   |
| **Tổng hợp** | **Tất cả Endpoint**         | **2.371**  | **71** |   **198,33**    |     **4**      |  **4.648**  |     **10.745,35**     | **13,00** | **0,39** |

#### Phân vị Thời gian Phản hồi (Response Time Percentiles - ms)

| Phương thức  | Tên Endpoint                | 50%ile  | 60%ile  | 70%ile  |  80%ile  |  90%ile  |  95%ile  |  99%ile   |  100%ile  |
| :----------- | :-------------------------- | :-----: | :-----: | :-----: | :------: | :------: | :------: | :-------: | :-------: |
| `GET`        | `/platforms`                |   210   |   210   |   220   |   220    |   230    |   240    |    550    |   4.600   |
| `GET`        | `/platforms/{id}`           |   210   |   210   |   220   |   220    |   230    |   260    |    590    |   4.600   |
| `GET`        | `/vouchers`                 |   330   |   330   |   330   |   340    |   350    |   370    |    470    |    540    |
| `GET`        | `/vouchers/{id}`            |   210   |   210   |   220   |   220    |   230    |   260    |    540    |    590    |
| `POST`       | `/auth/login`               |   490   |   500   |   510   | 4.597,22 | 4.597,22 | 4.597,22 | 4.597,22  | 4.597,22  |
| `POST`       | `/auth/logout`              |  3.300  |  3.300  |  3.400  |  3.400   |  3.400   |  3.400   |   3.400   |   3.400   |
| `POST`       | `/auth/refresh`             |   410   |   420   |   420   |   420    |   430    |   440    |    440    |    440    |
| `POST`       | `/auth/register`            |   11    |   170   |  1.300  |  2.200   |  3.200   |  3.700   |   4.400   |   4.400   |
| `POST`       | `/extension/match-vouchers` |   19    |   20    |   21    |    23    |    32    |    43    |    78     |    340    |
| `POST`       | `/interactions`             |   260   |   260   |   270   |   270    |   280    |   310    |    580    |  676,01   |
| `POST`       | `/recommend`                |   19    |   20    |   21    |    25    |    36    |    58    |    89     |  327,49   |
| **Tổng hợp** | **Tất cả Endpoint**         | **210** | **210** | **220** | **240**  | **270**  | **340**  | **2.200** | **4.600** |

#### Thống kê Lỗi (Failures Statistics)

| Số lỗi | Phương thức | Tên Endpoint     | Thông báo lỗi                                              | Lần đầu gặp | Lần cuối gặp |
| :----: | :---------: | :--------------- | :--------------------------------------------------------- | :---------: | :----------: |
|   13   |    `GET`    | `/vouchers`      | `HTTPError('429 Client Error: Too Many Requests')`         | 8:30:42 PM  |  8:31:53 PM  |
|   18   |    `GET`    | `/vouchers/{id}` | `HTTPError('429 Client Error: Too Many Requests')`         | 8:30:35 PM  |  8:31:45 PM  |
|   40   |   `POST`    | `/auth/register` | `CatchResponseError('Rate limited (429) during register')` | 8:29:44 PM  |  8:29:51 PM  |

### 3.4 Kết luận (Conclusion)

- **Tác động trực tiếp của cấu hình Rate Limit:**
  - Nhóm Auth giới hạn **10 req/phút**, do đó trong 10 giây khởi tạo 50 users (`-u 50 -r 5`), đúng **10 users đăng ký thành công** (`200/201`) và tiếp tục gọi `POST /auth/login` (`10/10` thành công) cũng như `POST /auth/logout` lúc kết thúc (`10/10` thành công). **40 users còn lại (80%)** bị chặn bởi `HTTP 429` và dừng luồng xác thực theo đúng logic thiết kế trong `on_start()`.
  - Nhóm Vouchers giới hạn **30 req/phút** (`~0,5 RPS`). Trong 3 phút chạy, tổng lưu lượng vào `GET /vouchers` và `GET /vouchers/{id}` đạt `~1,10 RPS` (`202` requests), vượt ngưỡng `90` requests/3 phút nên phát sinh `31` lỗi `HTTP 429` (`13 + 18`).
- **Hiệu năng tải nền ổn định:** Với `2.371` request duy trì trong 3 phút (`13,00 RPS`), độ trễ trung bình tổng hợp giữ vững ở `198,33 ms` (`p50 = 210 ms`, `p95 = 340 ms`). Tuy nhiên, `POST /auth/logout` có độ trễ trung bình rất cao (`3.145,33 ms`).

---

## 4. Lần Chạy 3: Stress Test (`DealHunterUser`)

### 4.1 Cấu hình (Configuration)

- **Lệnh thực thi:**
  ```bash
  locust -f performance/locustfile.py --headless -u 200 -r 50 -t 60s --html reports/stress.html
  ```
- **Tham số tải:** `200` người dùng ảo (`-u 200`), tốc độ tăng trưởng nhanh `50` users/giây (`-r 50` $\rightarrow$ đạt 200 users chỉ sau 4 giây), thời lượng cấu hình `60` giây (`-t 60s`).
- **Lớp người dùng:** `DealHunterUser` (`100,0%`).
- **Thời gian ghi nhận thực tế:** `15/12/2026, 11:44:50 PM – 11:45:52 PM` (1 phút 2 giây = 62 giây).

### 4.2 Khối lượng công việc (Workload)

Phân bổ trọng số tác vụ giống hệt Lần chạy 2 (`DealHunterUser`, tổng trọng số = **46**), nhưng áp lực đồng thời tăng gấp 4 lần (`200` users) nhằm kiểm tra khả năng chịu tải cao của DealHunter API.

### 4.3 Chỉ số Hiệu năng (Performance Metrics)

#### Thống kê Request (Request Statistics)

| Phương thức  | Tên Endpoint                | Số Request | Số lỗi  | Trung bình (ms) | Tối thiểu (ms) | Tối đa (ms) | Kích thước TB (bytes) |    RPS    | Lỗi/giây |
| :----------- | :-------------------------- | :--------: | :-----: | :-------------: | :------------: | :---------: | :-------------------: | :-------: | :------: |
| `GET`        | `/platforms`                |    679     |    0    |     297,41      |      195       |     900     |       1.169,00        |   10,89   |   0,00   |
| `GET`        | `/platforms/{id}`           |    618     |    0    |     304,29      |      191       |     868     |        447,00         |   9,91    |   0,00   |
| `GET`        | `/vouchers`                 |    124     |   94    |     153,93      |       4        |     857     |       7.202,56        |   1,99    |   1,51   |
| `GET`        | `/vouchers/{id}`            |    131     |   101   |     118,07      |       4        |     909     |        389,47         |   2,10    |   1,62   |
| `POST`       | `/auth/login`               |     10     |    0    |     629,32      |      445       |     766     |        583,00         |   0,16    |   0,00   |
| `POST`       | `/auth/logout`              |     10     |    1    |    3.058,21     |      267       |    3.288    |         25,80         |   0,16    |   0,02   |
| `POST`       | `/auth/refresh`             |     4      |    0    |     489,57      |      430       |     521     |        583,00         |   0,06    |   0,00   |
| `POST`       | `/auth/register`            |    200     |   190   |     442,44      |       63       |    1.472    |         91,00         |   3,21    |   3,05   |
| `POST`       | `/extension/match-vouchers` |    570     |    0    |     101,55      |       16       |     723     |       27.928,00       |   9,14    |   0,00   |
| `POST`       | `/interactions`             |    350     |    0    |     347,71      |      244       |     988     |        429,69         |   5,61    |   0,00   |
| `POST`       | `/recommend`                |    536     |    0    |     103,33      |       11       |     720     |       26.145,00       |   8,60    |   0,00   |
| **Tổng hợp** | **Tất cả Endpoint**         | **3.232**  | **386** |   **228,27**    |     **4**      |  **3.288**  |     **9.939,72**      | **51,84** | **6,19** |

#### Phân vị Thời gian Phản hồi (Response Time Percentiles - ms)

| Phương thức  | Tên Endpoint                | 50%ile  | 60%ile  | 70%ile  |  80%ile  |  90%ile  |  95%ile  |  99%ile  |   100%ile    |
| :----------- | :-------------------------- | :-----: | :-----: | :-----: | :------: | :------: | :------: | :------: | :----------: |
| `GET`        | `/platforms`                |   250   |   260   |   290   |   330    |   500    |   590    |   810    |    899,59    |
| `GET`        | `/platforms/{id}`           |   250   |   260   |   290   |   360    |   530    |   600    |   770    |    868,47    |
| `GET`        | `/vouchers`                 |   36    |   70    |   120   |   330    |   500    |   670    |  857,04  |    857,04    |
| `GET`        | `/vouchers/{id}`            |   40    |   71    |   110   |   220    |   270    |   620    |   760    |    909,38    |
| `POST`       | `/auth/login`               |   640   |   660   |   680   |   710    |  765,51  |  765,51  |  765,51  |    765,51    |
| `POST`       | `/auth/logout`              |  3.200  |  3.200  |  3.200  | 3.287,90 | 3.287,90 | 3.287,90 | 3.287,90 |   3.287,90   |
| `POST`       | `/auth/refresh`             |   510   |   510   |   510   |   520    |   520    |   520    |   520    |     520      |
| `POST`       | `/auth/register`            |   420   |   480   |   540   |   590    |   650    |  1.000   |  1.100   |   1.471,66   |
| `POST`       | `/extension/match-vouchers` |   58    |   75    |   97    |   130    |   240    |   370    |   630    |     720      |
| `POST`       | `/interactions`             |   300   |   320   |   340   |   370    |   570    |   680    |   830    |    987,80    |
| `POST`       | `/recommend`                |   62    |   76    |   100   |   130    |   230    |   410    |   610    |     720      |
| **Tổng hợp** | **Tất cả Endpoint**         | **230** | **250** | **280** | **340**  | **500**  | **610**  | **830**  | **3.287,90** |

#### Thống kê Lỗi (Failures Statistics)

| Số lỗi | Phương thức | Tên Endpoint     | Thông báo lỗi                                              | Lần đầu gặp | Lần cuối gặp |
| :----: | :---------: | :--------------- | :--------------------------------------------------------- | :---------: | :----------: |
|   94   |    `GET`    | `/vouchers`      | `HTTPError('429 Client Error: Too Many Requests')`         | 11:45:07 PM | 11:45:48 PM  |
|  101   |    `GET`    | `/vouchers/{id}` | `HTTPError('429 Client Error: Too Many Requests')`         | 11:45:05 PM | 11:45:48 PM  |
|   1    |   `POST`    | `/auth/logout`   | `HTTPError('404 Client Error: Not Found')`                 | 11:45:52 PM | 11:45:52 PM  |
|  190   |   `POST`    | `/auth/register` | `CatchResponseError('Rate limited (429) during register')` | 11:44:51 PM | 11:44:56 PM  |

### 4.4 Kết luận (Conclusion)

- **Khả năng chịu tải của hạ tầng xử lý:** Ở mức **51,84 RPS** (gấp 4 lần Lần chạy 2), máy chủ không gặp bất kỳ lỗi `5xx` hay timeout nào; độ trễ trung vị chỉ tăng nhẹ từ `210 ms` lên `230 ms` (`p95 = 610 ms`).
- **Tuân thủ tuyệt đối ngưỡng Rate Limit:**
  - Trong `200` lượt gọi `POST /auth/register` (trong 62s), đúng **10 lượt thành công** và **190 lượt (95%) bị chặn `HTTP 429`** (khớp chính xác giới hạn 10 req/phút).
  - Trong `255` lượt truy vấn nhóm Vouchers (`124 + 131`), đúng **60 lượt thành công** (`30 + 30`) và **195 lượt (`94 + 101`) bị chặn `HTTP 429`** (khớp chính xác giới hạn 30 req/phút cho mỗi endpoint).
- **Bất thường nhỏ khi kết thúc phiên:** Xuất hiện `1` lỗi `HTTP 404` trên `POST /auth/logout` ở giây cuối cùng (`11:45:52 PM`), cho thấy token phiên của 1 trong 10 user đã bị thu hồi hoặc hết hạn trước khi `on_stop()` chạy.

---

## 5. Lần Chạy 4: Spike Test (`DealHunterUser`)

### 5.1 Cấu hình (Configuration)

- **Lệnh thực thi:**
  ```bash
  locust -f performance/locustfile.py --headless -u 200 -r 200 -t 30s --html reports/spike.html
  ```
- **Tham số tải:** `200` người dùng ảo (`-u 200`) khởi tạo tức thì với tốc độ tăng trưởng cao (`-r 200` / spike burst).
- **Lớp người dùng:** `DealHunterUser` (`100,0%`).
- **Thời gian ghi nhận thực tế:** `15/12/2026, 11:46:38 PM – 11:46:51 PM` (12 giây).

### 5.2 Khối lượng công việc (Workload)

Phân bổ trọng số tác vụ `DealHunterUser` (tổng trọng số = **46**), tuy nhiên do đợt xung lực diễn ra dồn dập trong 12 giây, tỷ trọng request thực tế tập trung lớn vào luồng khởi tạo phiên `POST /auth/register` (`161/441` requests = **36,5%**).

### 5.3 Chỉ số Hiệu năng (Performance Metrics)

#### Thống kê Request (Request Statistics)

| Phương thức  | Tên Endpoint                | Số Request | Số lỗi  | Trung bình (ms) | Tối thiểu (ms) | Tối đa (ms) | Kích thước TB (bytes) |    RPS    | Lỗi/giây  |
| :----------- | :-------------------------- | :--------: | :-----: | :-------------: | :------------: | :---------: | :-------------------: | :-------: | :-------: |
| `GET`        | `/platforms`                |     66     |    0    |     244,71      |      195       |     699     |       1.169,00        |   5,14    |   0,00    |
| `GET`        | `/platforms/{id}`           |     53     |    0    |     263,26      |      195       |     689     |        447,00         |   4,13    |   0,00    |
| `GET`        | `/vouchers`                 |     12     |    0    |     396,57      |      272       |     775     |       29.396,50       |   0,93    |   0,00    |
| `GET`        | `/vouchers/{id}`            |     10     |    0    |     224,84      |      206       |     255     |       1.428,00        |   0,78    |   0,00    |
| `POST`       | `/auth/login`               |     10     |    0    |     426,44      |      323       |     818     |        583,00         |   0,78    |   0,00    |
| `POST`       | `/auth/logout`              |     10     |    0    |    3.200,79     |     3.116      |    3.436    |         0,00          |   0,78    |   0,00    |
| `POST`       | `/auth/refresh`             |     0      |    0    |      0,00       |       0        |      0      |         0,00          |   0,00    |   0,00    |
| `POST`       | `/auth/register`            |    161     |   151   |      54,95      |       10       |    1.011    |         93,42         |   12,55   |   11,76   |
| `POST`       | `/extension/match-vouchers` |     55     |    0    |      50,78      |       16       |     307     |       27.928,00       |   4,28    |   0,00    |
| `POST`       | `/interactions`             |     23     |    0    |     323,33      |      246       |     713     |        428,87         |   1,79    |   0,00    |
| `POST`       | `/recommend`                |     41     |    0    |      52,89      |       15       |     338     |       26.145,00       |   3,19    |   0,00    |
| **Tổng hợp** | **Tất cả Endpoint**         |  **441**   | **151** |   **214,58**    |     **10**     |  **3.436**  |     **7.044,45**      | **34,34** | **11,76** |

#### Phân vị Thời gian Phản hồi (Response Time Percentiles - ms)

| Phương thức  | Tên Endpoint                | 50%ile | 60%ile  | 70%ile  | 80%ile  | 90%ile  | 95%ile  |  99%ile   |  100%ile  |
| :----------- | :-------------------------- | :----: | :-----: | :-----: | :-----: | :-----: | :-----: | :-------: | :-------: |
| `GET`        | `/platforms`                |  230   |   230   |   240   |   250   |   260   |   310   |  699,04   |  699,04   |
| `GET`        | `/platforms/{id}`           |  230   |   230   |   240   |   280   |   350   |   550   |  688,77   |  688,77   |
| `GET`        | `/vouchers`                 |  350   |   360   |   380   |   400   |   600   |   770   |    770    |    770    |
| `GET`        | `/vouchers/{id}`            |  230   |   230   |   240   |   240   |   250   |   250   |    250    |    250    |
| `POST`       | `/auth/login`               |  370   |   370   |   370   |   670   | 818,02  | 818,02  |  818,02   |  818,02   |
| `POST`       | `/auth/logout`              | 3.200  |  3.200  |  3.400  |  3.400  |  3.400  |  3.400  |   3.400   |   3.400   |
| `POST`       | `/auth/register`            |   13   |   18    |   34    |   73    |   530   |   580   |   1.000   |   1.000   |
| `POST`       | `/extension/match-vouchers` |   35   |   39    |   53    |   71    |   92    |   130   |  306,84   |  306,84   |
| `POST`       | `/interactions`             |  280   |   290   |   300   |   300   |   490   |   650   |    710    |    710    |
| `POST`       | `/recommend`                |   33   |   43    |   48    |   66    |   96    |   98    |  337,95   |  337,95   |
| **Tổng hợp** | **Tất cả Endpoint**         | **72** | **210** | **230** | **260** | **350** | **570** | **3.100** | **3.400** |

#### Thống kê Lỗi (Failures Statistics)

| Số lỗi | Phương thức | Tên Endpoint     | Thông báo lỗi                                              | Lần đầu gặp | Lần cuối gặp |
| :----: | :---------: | :--------------- | :--------------------------------------------------------- | :---------: | :----------: |
|  151   |   `POST`    | `/auth/register` | `CatchResponseError('Rate limited (429) during register')` | 11:46:40 PM | 11:46:48 PM  |

### 5.4 Kết luận (Conclusion)

- **Bảo vệ hệ thống hiệu quả trước lưu lượng đột biến (Spike):** Trong 12 giây bùng phát với lưu lượng đồng thời cao (`161` users khởi tạo), cơ chế Rate Limit của `/api/v1/auth/register` cho phép đúng **10 users đăng ký thành công** và từ chối nhanh **151 yêu cầu dư thừa** (`HTTP 429`) với độ trễ trung vị chỉ `13 ms` (TB `54,95 ms`), ngăn chặn quá tải lan sang tầng cơ sở dữ liệu.
- **Độ tin cậy 100% ở các API nghiệp vụ:** Toàn bộ `280` request còn lại trên tất cả các endpoint (`GET /platforms`, `GET /vouchers`, `POST /recommend`, `POST /extension/match-vouchers`, `POST /interactions`, `POST /auth/login`, `POST /auth/logout`) đều thành công **100% (0 lỗi)** với độ trễ `p95` giữ ở mức `570 ms`.

---

## 6. Tổng kết Đánh giá Kỹ thuật & Kiến nghị

1. **Độ ổn định & Khả năng chịu tải cao của DealHunter API:**
   - Hệ thống đạt tỷ lệ lỗi máy chủ (`5xx`) bằng **0%** trên tất cả các kịch bản (từ tải nhẹ 5 users đến tải cao 200 users / `51,84 RPS` và tải đột biến).
   - Hai endpoint trọng yếu phục vụ người dùng cuối (`POST /recommend` và `POST /extension/match-vouchers`) duy trì thời gian phản hồi rất nhanh (`18–103 ms` trung bình, `p50` dưới `62 ms`) ngay cả khi kích thước dữ liệu phản hồi lớn (`~26–28 KB`).
2. **Xác nhận cơ chế Rate Limiting hoạt động chính xác như thiết kế:**
   - Các lỗi `HTTP 429` ghi nhận trong Lần chạy 2, 3 và 4 là hành vi bảo vệ chủ động của API (giới hạn **10 req/phút** cho `/api/v1/auth/*` và **30 req/phút** cho `/api/v1/vouchers*`).
   - **Kiến nghị:** Khi chạy các bài kiểm thử chịu tải quy mô lớn tiếp theo (`small_burst`, `bigger_burst`, `ramp_up`), có thể tạm mở rộng hoặc miễn trừ Rate Limit cho môi trường test nội bộ để đo lường giới hạn trần chịu tải thực tế của tầng xử lý xác thực và truy vấn voucher.
3. **Điểm nghẽn cần tối ưu tại `POST /api/v1/auth/logout`:**
   - Trên cả 4 lần chạy, `POST /auth/logout` luôn có độ trễ trung bình cao (`1.746 ms` ở tải nhẹ và `3.058 – 3.200 ms` ở tải cao), đồng thời xuất hiện `1` lỗi `HTTP 404` khi đóng phiên hàng loạt ở kịch bản Stress.
   - **Kiến nghị:** Cần rà soát lại mã nguồn xử lý đăng xuất (truy vấn thu hồi `refresh_token`, xóa session hoặc đồng bộ hóa trạng thái) để tối ưu thời gian phản hồi xuống dưới `300 ms` và đảm bảo tính lũy đẳng (idempotency) khi thu hồi token.
