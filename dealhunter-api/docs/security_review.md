
Đánh giá Bảo mật và Kiểm thử Xâm nhập DealHunter

Ngày: 13/12/2026
Phạm vi: Flask API, xác thực JWT, tùy chọn cá nhân (preferences), voucher đã lưu (saved vouchers), thông báo (notifications), /auth/*, /vouchers
Thực thi: HTTP test client cục bộ chạy trực tiếp trên ứng dụng Connexion

Tóm tắt Điều hành

Phiên bản triển khai hiện tại không ghi nhận lỗ hổng IDOR nào trên cả ba tài nguyên theo từng người dùng thuộc phạm vi kiểm thử: quyền sở hữu được trích xuất từ thực thể đã xác thực (authenticated principal) và các thao tác thay đổi dữ liệu đều ràng buộc theo user_id. Quá trình đánh giá phát hiện việc triển khai qua Docker có thể dùng giá trị mặc định dễ đoán cho các khóa bí mật (secret) và access JWT không bị thu hồi khi đăng xuất. Ngoài ra, hệ thống cũng thiếu cơ chế giới hạn tốc độ truy cập (rate limiting) ở tầng ứng dụng. Cả ba vấn đề đều đã được khắc phục trong mã nguồn: bắt buộc thiết lập secret cho Docker, đưa JTI của access token vào danh sách từ chối (denylist) khi đăng xuất, và tích hợp Flask-Limiter để bảo vệ các endpoint xác thực cùng endpoint voucher.

Các Phát hiện Bảo mật


#	Mức độ nghiêm trọng	Tệp	Dòng	Lỗ hổng	Độ tin cậy
1	🟠 CAO	docker-compose.yml	11-12	Secret ký JWT mặc định/dễ đoán có thể cho phép giả mạo token hợp lệ	10/10
2	🟡 TRUNG BÌNH	src/api/controllers/auth.py; src/api/services/auth_service.py	145-180; 173-180	Access JWT vẫn còn hiệu lực sau khi đăng xuất do chưa có JTI denylist	10/10
3	🟡 TRUNG BÌNH	requirements.txt; src/api/factory.py; src/api/controllers/auth.py; src/api/controllers/vouchers.py	1-18; 47-117	Các endpoint xác thực và voucher thiếu cơ chế rate limiting ở tầng ứng dụng	10/10

Các tệp src/api/models/access_token_denylist.py, src/api/repositories/access_token_denylist_repository.py và alembic/versions/20261213_access_token_denylist.py đã bổ sung chức năng thu hồi token khi đăng xuất. Giới hạn cho /auth/* là 10 yêu cầu/phút/IP và /vouchers là 30 yêu cầu/phút/IP. Cấu hình sử dụng lưu trữ qua Redis cho Docker; môi trường cục bộ/kiểm thử dùng lưu trữ tùy chỉnh với phương án dự phòng là memory://.

Kiểm thử Xâm nhập Thực nghiệm


Kịch bản kiểm thử	Yêu cầu / Kết quả	Kết quả trả về
Đọc tùy chọn cá nhân chéo người dùng	Người dùng A đọc ID tùy chọn của Người dùng B	404
Cập nhật tùy chọn cá nhân chéo người dùng	Người dùng A sửa (patch) ID tùy chọn của Người dùng B	404
Xóa tùy chọn cá nhân chéo người dùng	Người dùng A xóa ID tùy chọn của Người dùng B	404
Xóa voucher đã lưu chéo người dùng	Người dùng A xóa ID voucher đã lưu của Người dùng B	404
Cập nhật thông báo chéo người dùng	Người dùng A đánh dấu ID thông báo của Người dùng B	404
Sử dụng lại access token đã thu hồi	Thu hồi JTI và dùng lại access JWT cũ	401
Access token hết hạn	Access JWT có thời gian sống âm	401
Dò mật khẩu (brute-force) xác thực	Gửi 12 yêu cầu đăng nhập từ cùng một IP	429 từ yêu cầu thứ 11 trở đi
Cào dữ liệu (scraping) voucher	Gửi 31 yêu cầu lấy danh sách voucher từ một IP	429 ở yêu cầu thứ 31

Bộ kiểm thử chuyên biệt ghi nhận kết quả: 12/12 đạt (passed).
• Nhật ký kiểm thử
• Hình ảnh bằng chứng kiểm thử

Đánh giá IDOR ở Mức Mã nguồn

Không phát hiện lỗ hổng IDOR chéo người dùng nào có thể khai thác trong các luồng xử lý được rà soát:
• Tùy chọn cá nhân (Preferences) lấy user_id từ require_principal() và các truy vấn repository luôn kết hợp cả user_id lẫn ID của tùy chọn.
• Các thao tác thay đổi dữ liệu trên voucher đã lưu thực thi lệnh DELETE hoặc INSERT kèm theo user_id đã xác thực.
• Thao tác đọc và cập nhật thông báo đều thực thi dựa trên user_id đã xác thực.
Các bài kiểm thử giả lập HTTP (HTTP mock tests) cũng xác nhận việc truyền ID của người dùng khác không làm thay đổi hay làm lộ dữ liệu tài nguyên.

Cấu hình và Triển khai

yaml
SECRET_KEY: ${SECRET_KEY:?Set a strong SECRET_KEY in the environment}
JWT_SECRET_KEY: ${JWT_SECRET_KEY:?Set a strong JWT_SECRET_KEY in the environment}
RATELIMIT_STORAGE_URI: redis://redis:6379/2
AUTH_RATE_LIMIT: ${AUTH_RATE_LIMIT:-10 per minute}
VOUCHER_RATE_LIMIT: ${VOUCHER_RATE_LIMIT:-30 per minute}
Use code with caution.
Chạy migration cơ sở dữ liệu trước khi triển khai:
powershell
flask db upgrade
Use code with caution.
Đối với môi trường production, hãy thiết lập các secret có độ ngẫu nhiên cao (high-entropy) riêng biệt cho từng môi trường và duy trì SESSION_COOKIE_SECURE=true.

Rủi ro Tồn đọng và Khuyến nghị

1. Áp dụng kết thúc TLS (TLS termination) và HSTS tại lớp reverse proxy.
2. Chuyển từ giới hạn chỉ dựa trên IP sang hàm định danh kết hợp giữa danh tính đã xác thực và IP để chống lạm dụng sau khi đăng nhập. Duy trì giới hạn IP nghiêm ngặt cho /auth/login, /auth/register và luồng trao đổi OAuth.
3. Định kỳ dọn dẹp các bản ghi denylist đã hết hạn; có thể thiết lập tác vụ chạy ngầm gọi AccessTokenDenylistRepository.purge_expired().
4. Thiết lập cảnh báo khi xuất hiện liên tục các mã phản hồi 401, 403, 404 và 429 theo từng người dùng hoặc địa chỉ IP.
5. Tích hợp kiểm thử bảo mật tự động vào quy trình CI và giữ thời gian sống của access token ở mức ngắn (mức mặc định 15 phút hiện tại chỉ an toàn khi đi kèm cơ chế xoay vòng refresh token bảo mật).
6. Giới hạn danh sách nguồn được phép trong cấu hình CORS (allow origins) chỉ bao gồm các extension ID thực tế và các tên miền web đã được phê duyệt.
7. Xoay vòng (rotate) JWT_SECRET_KEY và các secret làm mới thông qua quy trình xử lý sự cố; lưu ý việc xoay vòng sẽ vô hiệu hóa toàn bộ token đang hoạt động.
