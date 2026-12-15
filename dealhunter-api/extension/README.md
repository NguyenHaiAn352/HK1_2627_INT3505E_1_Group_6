# DealHunter Chrome Extension

## Production packaging

Không phân phối thư mục bằng private `.pem` hoặc `.crx`.
Đóng gói source extension bằng ZIP:

```powershell
.\scripts\package_extension.ps1
```

Gói đầu ra nằm trong thư mục `artifacts/dealhunter-extension.zip`.

## Cài đặt backend

1. Cấu hình `DATABASE_URL` để backend truy cập PostgreSQL.
2. Chạy backend ở `http://localhost:8000` (hoặc chọn một cổng localhost khác trong popup).
3. Endpoint công khai, chỉ đọc voucher:

   `POST http://localhost:8000/api/v1/extension/match-vouchers`

4. CORS chỉ phản hồi origin Chrome extension có ID hợp lệ. Không cần JWT cho endpoint gợi ý voucher.

## Nạp extension vào Chrome

1. Mở `chrome://extensions`.
2. Bật **Developer mode**.
3. Chọn **Load unpacked** và chọn thư mục `dealhunter-api/extension`.
4. Mở Shopee, bấm biểu tượng DealHunter trên thanh công cụ.
5. Để backend URL là `http://localhost:8000` hoặc nhập URL localhost cùng cổng backend đang chạy.
6. Trên Shopee, badge nổi hiển thị số mã tìm được. Bấm badge để mở panel; dùng **Copy mã** để sao chép coupon.

Match patterns trong Chrome không cho phép chỉ định port. Vì vậy manifest cấp host permission cho `localhost` và `127.0.0.1` theo scheme, còn popup cho phép cấu hình port.

## Kiểm tra end-to-end

1. Đảm bảo database có platform `slug="shopee"` và voucher `ACTIVE` còn hạn.
2. Mở trang chi tiết sản phẩm Shopee hoặc giỏ hàng.
3. Trong popup, xác nhận trang được nhận diện và backend URL chính xác.
4. Trong giỏ hàng có nhiều shop, bôi đen đúng tên shop muốn tra; extension sẽ lọc lại theo shop đó. Bôi đen tên shop khác để chuyển kết quả. Sau đó kiểm tra tên shop/tổng tiền trong popup, xem nhóm voucher và thử **Copy mã**.
5. Có thể kiểm tra endpoint trực tiếp bằng PowerShell:

   ```powershell
   $body = @{
     url = "https://shopee.vn/"
     page_type = "OTHER"
     product_title = $null
     shop_name = $null
     cart_total = 0
   } | ConvertTo-Json

   Invoke-RestMethod `
     -Method Post `
     -Uri "http://localhost:8000/api/v1/extension/match-vouchers" `
     -ContentType "application/json" `
     -Body $body
   ```

The extension reads visible Shopee page text only. In the cart it reads the shop name from seller-name elements or the row beside a “Mall”/“Yêu thích+” badge, uses that name as the matching keyword, ignores generic suffixes such as “Official” and “Store”, and reads the total only when it has a VND symbol. It does not match cart vouchers against product-image text. If it cannot identify the shop or a voucher does not contain the remaining shop-name tokens, it returns no match rather than showing unrelated vouchers. Shopee may change its DOM selectors; if extraction fails, update selectors in `content.js`.
