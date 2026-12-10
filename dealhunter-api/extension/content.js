(() => {
  if (window.top !== window.self || document.getElementById('dealhunter-extension-host')) {
    return;
  }

  const host = document.createElement('div');
  host.id = 'dealhunter-extension-host';

  const badge = document.createElement('button');
  badge.id = 'dealhunter-floating-badge';
  badge.type = 'button';
  badge.textContent = 'DealHunter: Đang quét…';

  const panel = document.createElement('section');
  panel.id = 'dealhunter-panel';
  panel.hidden = true;
  panel.setAttribute('aria-label', 'Voucher phù hợp');

  const header = document.createElement('header');
  header.className = 'dh-header';
  const heading = document.createElement('strong');
  heading.textContent = 'DealHunter';
  const closeButton = document.createElement('button');
  closeButton.type = 'button';
  closeButton.className = 'dh-close';
  closeButton.textContent = 'Đóng';
  header.append(heading, closeButton);

  const status = document.createElement('p');
  status.className = 'dh-status';
  status.textContent = 'Đang đọc thông tin trang…';

  const eligibleSection = document.createElement('section');
  eligibleSection.className = 'dh-section';
  const eligibleHeading = document.createElement('h3');
  eligibleHeading.textContent = 'Dùng được ngay';
  const eligibleList = document.createElement('div');
  eligibleList.className = 'dh-list';
  eligibleSection.append(eligibleHeading, eligibleList);

  const buyMoreSection = document.createElement('section');
  buyMoreSection.className = 'dh-section';
  const buyMoreHeading = document.createElement('h3');
  buyMoreHeading.textContent = 'Mua thêm để áp dụng';
  const buyMoreList = document.createElement('div');
  buyMoreList.className = 'dh-list';
  buyMoreSection.append(buyMoreHeading, buyMoreList);

  const otherSection = document.createElement('section');
  otherSection.className = 'dh-section';
  const otherHeading = document.createElement('h3');
  otherHeading.textContent = 'Voucher phù hợp khác';
  const otherList = document.createElement('div');
  otherList.className = 'dh-list';
  otherSection.append(otherHeading, otherList);

  panel.append(header, status, eligibleSection, buyMoreSection, otherSection);
  host.append(badge, panel);
  document.documentElement.append(host);

  let pageState = {
    context: null,
    result: null,
    loading: true,
    error: null,
  };
  let lastSignature = '';
  let scanTimer = 0;
  let selectionTimer = 0;
  let selectedShopOverride = '';
  let scanSequence = 0;
  const loggedViewKeys = new Set();

  function pageTypeForLocation() {
    const path = location.pathname.toLowerCase();
    if (/\/cart(?:\/|$)/u.test(path)) return 'CART';
    if (/\/checkout(?:\/|$)/u.test(path)) return 'CHECKOUT';
    if (/-i\.\d+\.\d+/u.test(path) || /\/product\/\d+\/\d+/u.test(path)) {
      return 'PRODUCT';
    }
    return 'OTHER';
  }

  function parseVnd(value, preferLast = false) {
    const matches = String(value || '').matchAll(
      /(?:₫|đ)?\s*([\d][\d.,]*)\s*(?:₫|đ)?/giu,
    );
    const amounts = Array.from(matches, match => match[1]);
    const amountText = preferLast ? amounts.at(-1) : amounts[0];
    if (!amountText) return 0;
    const amount = Number(amountText.replace(/[^\d]/gu, ''));
    return Number.isFinite(amount) ? amount : 0;
  }

  function firstText(selectors) {
    for (const selector of selectors) {
      const element = document.querySelector(selector);
      const value = element?.textContent?.trim();
      if (value) return value;
    }
    return '';
  }

  function productTitle() {
    return (
      firstText([
        '[data-testid="pdp-product-name"]',
        'h1',
        '[class*="product-briefing"] [class*="title"]',
      ]) ||
      document.querySelector('meta[property="og:title"]')?.content?.trim() ||
      ''
    );
  }

  function shopName() {
    if (['CART', 'CHECKOUT'].includes(pageTypeForLocation())) {
      const selectedShop = selectedShopOverride || selectedShopName();
      if (selectedShop) return selectedShop;
    }
    return shopNames()[0] || shopNameNearSellerBadge();
  }

  function selectedShopName() {
    const selection = window.getSelection();
    if (!selection || selection.isCollapsed) return '';
    const anchor = selection.anchorNode?.parentElement || selection.anchorNode;
    const focus = selection.focusNode?.parentElement || selection.focusNode;
    if ((anchor && host.contains(anchor)) || (focus && host.contains(focus))) {
      return '';
    }
    const selected = selection
      .toString()
      .replace(/\s+/gu, ' ')
      .trim()
      .replace(/^(mall|yêu thích\+)\s*/iu, '')
      .trim();
    if (
      selected.length < 2 ||
      selected.length > 100 ||
      /^(thông báo|tin nhắn|notifications?|messages?|chat|mall|yêu thích\+)$/iu.test(
        selected,
      )
    ) {
      return '';
    }
    return selected;
  }

  function shopNames() {
    const selectors = [
      '[data-testid*="shop-name"]',
      '[data-sqe="shop-name"]',
      '[class*="shop-name"]',
      'a[href*="/shop/"]',
    ];
    const names = new Set();
    for (const selector of selectors) {
      for (const element of document.querySelectorAll(selector)) {
        const value = element.textContent?.trim();
        if (
          value &&
          value.length <= 100 &&
          !/^(thông báo|tin nhắn|notifications?|messages?|chat)$/iu.test(value) &&
          element.getClientRects().length > 0
        ) {
          names.add(value);
        }
      }
    }
    return Array.from(names);
  }

  function shopNameNearSellerBadge() {
    const badges = Array.from(
      document.querySelectorAll(
        [
          'img[alt*="mall" i]',
          'img[alt*="yêu thích" i]',
          '[aria-label*="mall" i]',
          '[aria-label*="yêu thích" i]',
          '[title*="mall" i]',
          '[title*="yêu thích" i]',
          'span',
          'div',
        ].join(', '),
      ),
    ).filter(element => {
      const label =
        element.getAttribute('alt') ||
        element.getAttribute('aria-label') ||
        element.getAttribute('title') ||
        element.textContent;
      return (
        /^(mall|yêu thích\+)$/iu.test(label?.trim() || '') &&
        element.getClientRects().length > 0
      );
    });

    for (const badge of badges) {
      let parent = badge.parentElement;
      for (let depth = 0; parent && depth < 3; depth += 1) {
        const name = parent.textContent
          ?.trim()
          .replace(/^(mall|yêu thích\+)\s*/iu, '')
          .replace(/\s+/gu, ' ')
          .trim();
        if (
          name &&
          name.length <= 100 &&
          !/^(thông báo|tin nhắn|notifications?|messages?|chat)$/iu.test(name)
        ) {
          return name;
        }
        parent = parent.parentElement;
      }
    }
    return '';
  }

  function explicitVndAmounts(text) {
    const matches = String(text || '').matchAll(
      /(?:₫|đ)\s*([\d][\d.,]*)|([\d][\d.,]*)\s*(?:₫|đ)/giu,
    );
    return Array.from(matches, match => match[1] || match[2])
      .filter(Boolean)
      .map(value => Number(value.replace(/[^\d]/gu, '')))
      .filter(value => Number.isFinite(value) && value > 0);
  }

  function productPrice() {
    const metaPrice = document.querySelector(
      'meta[property="product:price:amount"], meta[itemprop="price"]',
    )?.content;
    if (metaPrice) {
      const value = parseVnd(metaPrice);
      if (value > 0) return value;
    }

    const selectors = [
      '[data-testid*="price"]',
      '[class*="product-price"]',
      '[class*="price"]',
    ];
    for (const selector of selectors) {
      for (const element of document.querySelectorAll(selector)) {
        const value = parseVnd(element.textContent);
        if (value > 0) return value;
      }
    }
    return 0;
  }

  function cartTotal() {
    const candidates = Array.from(
      document.querySelectorAll('div, span, strong, p'),
    )
      .filter(element => {
        const text = element.textContent?.trim() || '';
        return (
          element.children.length <= 1 &&
          text.length <= 160 &&
          /tổng thanh toán|tổng cộng|thành tiền|order total|grand total/iu.test(text)
        );
      })
      .sort((left, right) => left.textContent.length - right.textContent.length);

    for (const element of candidates) {
      const amounts = explicitVndAmounts(element.textContent);
      if (amounts.length) return amounts[amounts.length - 1];
    }

    for (const selector of [
      '[data-testid*="total"]',
      '[class*="checkout-summary"]',
      '[class*="total"]',
    ]) {
      const elements = Array.from(document.querySelectorAll(selector)).sort(
        (left, right) => left.textContent.length - right.textContent.length,
      );
      for (const element of elements) {
        if (
          !/tổng thanh toán|tổng cộng|thành tiền|order total|grand total/iu.test(
            element.textContent || '',
          )
        ) {
          continue;
        }
        const amounts = explicitVndAmounts(element.textContent);
        if (amounts.length) return amounts[amounts.length - 1];
      }
    }
    return 0;
  }

  function readContext() {
    const page_type = pageTypeForLocation();
    const isCartPage = page_type === 'CART' || page_type === 'CHECKOUT';
    return {
      url: location.href,
      page_type,
      product_title:
        page_type === 'PRODUCT'
          ? productTitle() || null
          : null,
      shop_name:
        page_type === 'PRODUCT'
          ? shopName() || null
          : isCartPage
            ? shopName() || null
            : null,
      cart_total:
        page_type === 'PRODUCT'
          ? productPrice()
          : isCartPage
            ? cartTotal()
            : 0,
    };
  }

  function formatMoney(value) {
    return new Intl.NumberFormat('vi-VN', {
      style: 'currency',
      currency: 'VND',
      maximumFractionDigits: 0,
    }).format(Number(value) || 0);
  }

  async function copyCode(code, button) {
    try {
      await navigator.clipboard.writeText(code);
    } catch {
      const input = document.createElement('textarea');
      input.value = code;
      input.style.position = 'fixed';
      input.style.opacity = '0';
      document.body.append(input);
      input.select();
      const copied = document.execCommand('copy');
      input.remove();
      if (!copied) throw new Error('Clipboard is unavailable.');
    }
    button.textContent = 'Đã copy';
    button.disabled = true;
  }

  async function logInteraction(voucher, actionType) {
    const response = await chrome.runtime.sendMessage({
      type: 'LOG_INTERACTION',
      interaction: {
        voucher_id: voucher.id,
        product_title:
          pageState.context?.product_title ||
          pageState.context?.shop_name ||
          null,
        cart_total: pageState.context?.cart_total ?? null,
        action_type: actionType,
      },
    });
    if (!response?.ok) {
      throw new Error(response?.error || 'Không ghi nhận được tương tác.');
    }
  }

  function safeVoucherUrl(value) {
    try {
      const url = new URL(value);
      return ['http:', 'https:'].includes(url.protocol) ? url.href : null;
    } catch {
      return null;
    }
  }

  function renderVoucher(voucher, container) {
    const card = document.createElement('article');
    card.className = 'dh-voucher';
    const title = document.createElement('strong');
    title.className = 'dh-voucher-title';
    title.textContent = voucher.title;

    const discount = document.createElement('p');
    discount.className = 'dh-discount';
    discount.textContent =
      voucher.discount_type === 'PERCENTAGE'
        ? `Giảm ${voucher.discount_value ?? 0}%`
        : voucher.discount_type === 'FREE_SHIPPING'
          ? 'Miễn phí vận chuyển'
          : `Giảm ${formatMoney(voucher.discount_value)}`;

    const saving = document.createElement('p');
    saving.textContent = `Ước tính tiết kiệm: ${formatMoney(voucher.estimated_saving)}`;

    const reason = document.createElement('p');
    reason.className = 'dh-reason';
    reason.textContent =
      `${voucher.match_reason} · Độ phù hợp ${Math.round((voucher.relevance_score || 0) * 100)}%`;

    const minimum = document.createElement('p');
    minimum.textContent = `Đơn tối thiểu: ${formatMoney(voucher.min_order_value)}`;

    card.append(title, discount, saving, reason, minimum);
    if (!voucher.is_eligible) {
      const missing = document.createElement('p');
      missing.className = 'dh-missing';
      missing.textContent = `Cần mua thêm ${formatMoney(voucher.missing_amount)}`;
      card.append(missing);
    }

    if (voucher.code) {
      const codeText = document.createElement('p');
      codeText.className = 'dh-code';
      codeText.textContent = `Mã: ${voucher.code}`;
      const copyButton = document.createElement('button');
      copyButton.type = 'button';
      copyButton.className = 'dh-copy';
      copyButton.textContent = 'Copy mã';
      copyButton.addEventListener('click', () => {
        copyCode(voucher.code, copyButton).then(() =>
          logInteraction(voucher, 'COPY_CODE').catch(() => {
            status.textContent = 'Đã copy mã nhưng không ghi nhận được tương tác.';
          }),
        ).catch(() => {
          status.textContent = 'Không thể sao chép mã vào clipboard.';
        });
      });
      card.append(codeText, copyButton);
    } else {
      const noCode = document.createElement('p');
      noCode.className = 'dh-no-code';
      noCode.textContent = 'Không cần mã';
      card.append(noCode);
    }
    const offerUrl = safeVoucherUrl(voucher.source_url);
    if (offerUrl) {
      const offerLink = document.createElement('a');
      offerLink.className = 'dh-offer-link';
      offerLink.href = offerUrl;
      offerLink.target = '_blank';
      offerLink.rel = 'noopener noreferrer';
      offerLink.textContent = 'Đến ưu đãi';
      offerLink.addEventListener('click', () => {
        logInteraction(voucher, 'CLICK_LINK').catch(() => {
          status.textContent = 'Không ghi nhận được lượt bấm ưu đãi.';
        });
      });
      card.append(offerLink);
    }
    container.append(card);
  }

  function renderList(container, rows, emptyMessage) {
    container.replaceChildren();
    if (!rows.length) {
      const empty = document.createElement('p');
      empty.className = 'dh-empty';
      empty.textContent = emptyMessage;
      container.append(empty);
      return;
    }
    rows.forEach(voucher => renderVoucher(voucher, container));
  }

  function renderState() {
    if (pageState.loading) {
      status.textContent = 'Đang tìm voucher…';
      badge.textContent = 'DealHunter: Đang tìm…';
      return;
    }
    if (pageState.error) {
      status.textContent = pageState.error;
      badge.textContent = 'DealHunter: Có lỗi';
      renderList(eligibleList, [], 'Không tải được voucher.');
      renderList(buyMoreList, [], 'Hãy thử lại sau.');
      renderList(otherList, [], 'Hãy thử lại sau.');
      return;
    }

    const data = pageState.result;
    const eligible = data?.eligible_vouchers || [];
    const buyMore = data?.buy_more_vouchers || [];
    const context = pageState.context;
    const groupedIds = new Set(
      [...eligible, ...buyMore].map(voucher => voucher.id),
    );
    const other = (data?.matches || []).filter(
      voucher => !groupedIds.has(voucher.id),
    );
    badge.textContent = `DealHunter: Tìm thấy ${data?.total_matches || 0} mã`;
    status.textContent =
      context &&
      ['CART', 'CHECKOUT'].includes(context.page_type) &&
      !context.shop_name
        ? 'Không đọc được tên shop trong giỏ hàng; đã ẩn voucher không liên quan.'
        : context &&
            ['CART', 'CHECKOUT'].includes(context.page_type) &&
            context.shop_name
          ? `Đang lọc voucher cho shop: ${context.shop_name} · Đơn hiện tại: ${formatMoney(data?.cart_total)}`
        : `Trang ${data?.page_type || ''} · Đơn hiện tại: ${formatMoney(data?.cart_total)}`;
    renderList(eligibleList, eligible, 'Chưa có mã đủ điều kiện.');
    renderList(buyMoreList, buyMore, 'Không có mã gần mức đơn tối thiểu.');
    renderList(otherList, other, 'Không có voucher phù hợp khác.');
    for (const voucher of data?.matches || []) {
      const key = `${context?.url}:${context?.shop_name}:${voucher.id}`;
      if (loggedViewKeys.has(key)) continue;
      loggedViewKeys.add(key);
      logInteraction(voucher, 'VIEW').catch(() => {
        status.textContent = 'Không ghi nhận được một số lượt xem voucher.';
      });
    }
  }

  async function scanAndFetch(force = false) {
    const context = readContext();
    const signature = JSON.stringify(context);
    if (!force && signature === lastSignature) return pageState;
    const requestSequence = ++scanSequence;
    lastSignature = signature;
    pageState = { context, result: null, loading: true, error: null };
    renderState();

    try {
      const response = await chrome.runtime.sendMessage({
        type: 'MATCH_VOUCHERS',
        context,
        force,
      });
      if (requestSequence !== scanSequence) return pageState;
      if (!response?.ok) throw new Error(response?.error || 'Không gọi được backend.');
      pageState = {
        context,
        result: response.data,
        loading: false,
        error: null,
        cached: response.cached,
      };
    } catch (error) {
      if (requestSequence !== scanSequence) return pageState;
      pageState = {
        context,
        result: null,
        loading: false,
        error: error.message || 'Không kết nối được backend.',
      };
    }
    renderState();
    return pageState;
  }

  function scheduleScan() {
    clearTimeout(scanTimer);
    scanTimer = setTimeout(() => {
      scanAndFetch().catch(error => {
        pageState = { ...pageState, loading: false, error: error.message };
        renderState();
      });
    }, 500);
  }

  badge.addEventListener('click', () => {
    panel.hidden = !panel.hidden;
    if (!panel.hidden && !pageState.result && !pageState.loading) {
      scanAndFetch(true).catch(error => {
        pageState = { ...pageState, loading: false, error: error.message };
        renderState();
      });
    }
  });
  closeButton.addEventListener('click', () => {
    panel.hidden = true;
  });

  chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
    if (message?.type === 'GET_PAGE_STATE') {
      sendResponse(pageState);
      return false;
    }
    if (message?.type === 'REFRESH_PAGE') {
      scanAndFetch(true).then(sendResponse);
      return true;
    }
    return false;
  });

  window.addEventListener('popstate', scheduleScan);
  window.addEventListener('hashchange', scheduleScan);
  document.addEventListener('selectionchange', () => {
    clearTimeout(selectionTimer);
    selectionTimer = setTimeout(() => {
      const selectedShop = selectedShopName();
      if (!selectedShop || selectedShop === selectedShopOverride) return;
      selectedShopOverride = selectedShop;
      scheduleScan();
    }, 350);
  });
  let observedUrl = location.href;
  setInterval(() => {
    if (location.href !== observedUrl) {
      observedUrl = location.href;
      selectedShopOverride = '';
      scheduleScan();
    }
  }, 800);

  const observer = new MutationObserver(scheduleScan);
  observer.observe(document.documentElement, {
    childList: true,
    subtree: true,
    characterData: true,
  });

  scanAndFetch().catch(error => {
    pageState = { ...pageState, loading: false, error: error.message };
    renderState();
  });
})();
