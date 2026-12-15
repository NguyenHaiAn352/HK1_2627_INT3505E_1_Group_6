const DEFAULT_BACKEND_URL = 'http://localhost:8000';
const BACKEND_STORAGE_KEY = 'dealhunterBackendUrl';
const CACHE_TTL_MS = 60_000;

function normalizeBackendUrl(value) {
  const parsed = new URL(value);
  if (!['http:', 'https:'].includes(parsed.protocol)) {
    throw new Error('Backend URL phải dùng HTTP hoặc HTTPS.');
  }
  const hostname = parsed.hostname.toLowerCase();
  if (parsed.protocol === 'http:' && !['localhost', '127.0.0.1'].includes(hostname)) {
    throw new Error('Production backend phải dùng HTTPS.');
  }
  if (parsed.username || parsed.password || parsed.search || parsed.hash) {
    throw new Error('Backend URL không được chứa thông tin đăng nhập hoặc query.');
  }
  return parsed.href.replace(/\/+$/, '');
}

async function getBackendUrl() {
  const stored = await chrome.storage.local.get(BACKEND_STORAGE_KEY);
  return normalizeBackendUrl(
    stored[BACKEND_STORAGE_KEY] || DEFAULT_BACKEND_URL,
  );
}

async function getSessionId() {
  const stored = await chrome.storage.local.get('dealhunterSessionId');
  if (stored.dealhunterSessionId) return stored.dealhunterSessionId;
  const sessionId = crypto.randomUUID();
  await chrome.storage.local.set({ dealhunterSessionId: sessionId });
  return sessionId;
}

async function logInteraction(interaction) {
  const backendUrl = await getBackendUrl();
  const sessionId = await getSessionId();
  const response = await fetch(`${backendUrl}/api/v1/interactions`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ...interaction, session_id: sessionId }),
  });
  const payload = await response.json();
  if (!response.ok || payload?.success !== true) {
    throw new Error(
      payload?.error?.message ||
        `Không ghi nhận được tương tác (HTTP ${response.status}).`,
    );
  }
  return payload.data;
}

async function cacheKey(backendUrl, pageUrl) {
  const bytes = new TextEncoder().encode(`${backendUrl}\n${pageUrl}`);
  const digest = await crypto.subtle.digest('SHA-256', bytes);
  const hash = Array.from(new Uint8Array(digest), byte =>
    byte.toString(16).padStart(2, '0'),
  ).join('');
  return `voucherMatch:${hash}`;
}

function contextSignature(context) {
  return JSON.stringify([
    context.page_type,
    context.product_title,
    context.shop_name,
    context.cart_total,
  ]);
}

async function matchVouchers(context, force = false) {
  const backendUrl = await getBackendUrl();
  const key = await cacheKey(backendUrl, context.url);
  const signature = contextSignature(context);
  const now = Date.now();

  if (!force) {
    const stored = await chrome.storage.session.get(key);
    const cached = stored[key];
    if (
      cached &&
      cached.signature === signature &&
      now - cached.cachedAt < CACHE_TTL_MS
    ) {
      return { ok: true, data: cached.data, cached: true };
    }
  }

  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 15_000);
  let response;
  try {
    response = await fetch(`${backendUrl}/api/v1/extension/match-vouchers`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(context),
      signal: controller.signal,
    });
  } catch (error) {
    if (error.name === 'AbortError') {
      throw new Error('Backend phản hồi quá lâu (quá 15 giây).');
    }
    throw new Error(`Không kết nối được backend: ${error.message}`);
  } finally {
    clearTimeout(timeout);
  }

  let payload;
  try {
    payload = await response.json();
  } catch {
    throw new Error(`Backend trả về dữ liệu không phải JSON (HTTP ${response.status}).`);
  }

  if (!response.ok || payload?.success !== true) {
    throw new Error(
      payload?.error?.message ||
        `Không lấy được voucher từ backend (HTTP ${response.status}).`,
    );
  }

  const data = payload.data;
  await chrome.storage.session.set({
    [key]: { cachedAt: now, signature, data },
  });
  return { ok: true, data, cached: false };
}

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (message?.type === 'MATCH_VOUCHERS') {
    matchVouchers(message.context, Boolean(message.force))
      .then(sendResponse)
      .catch(error => sendResponse({ ok: false, error: error.message }));
    return true;
  }

  if (message?.type === 'LOG_INTERACTION') {
    logInteraction(message.interaction)
      .then(data => sendResponse({ ok: true, data }))
      .catch(error => sendResponse({ ok: false, error: error.message }));
    return true;
  }

  if (message?.type === 'GET_BACKEND_URL') {
    getBackendUrl()
      .then(url => sendResponse({ ok: true, url }))
      .catch(error => sendResponse({ ok: false, error: error.message }));
    return true;
  }

  if (message?.type === 'SET_BACKEND_URL') {
    try {
      const url = normalizeBackendUrl(message.url);
      const origin = `${new URL(url).origin}/*`;
      chrome.permissions
        .request({ origins: [origin] })
        .then(granted =>
          granted
            ? chrome.storage.local.set({ [BACKEND_STORAGE_KEY]: url }).then(() =>
              sendResponse({ ok: true, url }),
            )
            : sendResponse({ ok: false, error: 'Quyền truy cập backend đã bị từ chối.' }),
        )
        .catch(error => sendResponse({ ok: false, error: error.message }));
    } catch (error) {
      sendResponse({ ok: false, error: error.message });
    }
    return true;
  }

  return false;
});
