# DealHunter Voucher Assistant - Privacy Notice

DealHunter reads only visible Shopee page context needed to find relevant vouchers:

- Current URL and detected page type.
- Product title or selected seller/shop name.
- Cart total when it can be identified.

The extension sends this context to the configured DealHunter backend. It does not read passwords, checkout payment fields, Shopee account credentials or personal payment data.

The extension creates an anonymous random session ID in `chrome.storage` for interaction analytics. It sends:

- Voucher ID.
- Action type: VIEW, COPY_CODE or CLICK_LINK.
- Product title or shop name when available.
- Cart total when available.

Results are cached locally for 60 seconds. Users can change the backend URL in the popup. The backend URL must use HTTPS for production.

The extension does not sell personal data or use page context for advertising.
