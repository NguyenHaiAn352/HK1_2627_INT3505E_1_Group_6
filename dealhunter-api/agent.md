
# Kế hoạch Google OAuth 2.0 - DealHunter

## Trạng thái triển khai

- OAuth 2.0 Authorization Code + OIDC cho đăng nhập Google.
- Giữ nguyên Flask/Connexion, SQLAlchemy repository và JWT hiện có.
- Không lưu Google access/refresh token.
- Không tự động liên kết tài khoản theo email trùng.

## Đã triển khai

- Cấu hình `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI`, scopes và redirect allowlist.
- Placeholder secrets trong `.env.example`; `.env` không lưu giá trị bí mật hiện tại.
- Model `UserIdentity` với identity subject Google và hai unique constraint.
- Model `OAuthLoginTicket` lưu hash ticket một lần, TTL và trạng thái đã dùng.
- Repository cho identity và login ticket.
- Migration Alembic cho password nullable, identity và ticket.
- `GoogleOAuthService`: state/nonce, exchange code, verify chữ ký/audience/nonce và `email_verified`.
- `AuthService.google_login()`: tạo user chỉ khi chưa có identity và chưa có email conflict.
- Cặp JWT/refresh token cũ được tái sử dụng; refresh token vẫn lưu dạng SHA-256.
- Login ticket ngắn hạn cho browser extension, chỉ đổi được một lần.
- Route Google initiate/callback/ticket-exchange và khai báo OpenAPI.

## Luồng bảo mật

1. Initiate sinh `state` và `nonce`, lưu trong Flask signed session.
2. Callback kiểm tra `state`, consume nonce/state, exchange code và verify ID Token.
3. Chỉ tài khoản Google có `email_verified=true` mới được đăng nhập.
4. Identity tồn tại thì đăng nhập; email trùng tài khoản local thì báo conflict.
5. Callback tạo login ticket random, không đưa DealHunter JWT lên URL.
6. Extension đổi ticket qua POST; ticket hết hạn hoặc replay bị từ chối.
7. Redirect callback chỉ cho phép destination exact-match trong allowlist.

## Cần hoàn tất trước production

- Đặt `SECRET_KEY`, `JWT_SECRET_KEY`, Google credentials và allowlist trong environment production.
- Revoke Google client secret cũ nếu đã từng được commit/chia sẻ.
- Chạy Alembic migration trên PostgreSQL.
- Cài dependencies: `google-auth` và `google-auth-oauthlib`.
- Bật `SESSION_COOKIE_SECURE=true` qua HTTPS.
- Thêm test integration cho nonce, replay, email conflict, ticket expiry và refresh/logout.
## Trạng thái hoàn tất

- Migration chain đã phục hồi marker `20261210_user_interactions` và database đã lên head `20261213_google_oauth`.
- Hai bảng OAuth `user_identities` và `oauth_login_tickets` đã tồn tại trên PostgreSQL.
- Docker Compose truyền Google OAuth environment vào web service.
- OAuth initiation, callback state và redirect allowlist có test route.
- Full test suite: 128 passed, 16 skipped.

## Phần còn phụ thuộc client/deployment

- Điền `GOOGLE_EXTENSION_REDIRECT_ALLOWLIST` bằng redirect URL exact-match của extension sau khi extension manifest cung cấp extension origin/ID.
- Production cần HTTPS và `SESSION_COOKIE_SECURE=true`.
- Nếu credentials đã từng hiển thị công khai/chia sẻ, revoke và tạo cặp OAuth credentials mới.