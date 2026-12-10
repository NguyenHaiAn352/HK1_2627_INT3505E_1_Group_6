const statusElement = document.getElementById('status');
const pageInfoElement = document.getElementById('page-info');
const eligibleList = document.getElementById('eligible-list');
const buyMoreList = document.getElementById('buy-more-list');
const otherList = document.getElementById('other-list');
const backendInput = document.getElementById('backend-url');
let statePoll = 0;

function formatMoney(value) {
  return new Intl.NumberFormat('vi-VN', {
    style: 'currency',
    currency: 'VND',
    maximumFractionDigits: 0,
  }).format(Number(value) || 0);
}

function clear(element) {
  element.replaceChildren();
}

async function copyCode(code, button) {
  await navigator.clipboard.writeText(code);
  button.textContent = 'Đã copy';
  button.disabled = true;
}

async function logInteraction(voucher, actionType) {
  const context = currentState?.context;
  const result = await chrome.runtime.sendMessage({
    type: 'LOG_INTERACTION',
    interaction: {
      voucher_id: voucher.id,
      product_title: context?.product_title || context?.shop_name || null,
      cart_total: context?.cart_total ?? null,
      action_type: actionType,
    },
  });
  if (!result?.ok) {
    throw new Error(result?.error || 'Không ghi nhận được tương tác.');
  }
}

let currentState = null;

function renderVoucher(voucher, container) {
  const card = document.createElement('article');
  card.className = 'voucher-card';
  const title = document.createElement('strong');
  title.textContent = voucher.title;
  const discount = document.createElement('p');
  discount.className = 'saving';
  discount.textContent =
    voucher.discount_type === 'PERCENTAGE'
      ? `Giảm ${voucher.discount_value ?? 0}% · Tiết kiệm ${formatMoney(voucher.estimated_saving)}`
      : voucher.discount_type === 'FREE_SHIPPING'
        ? `Miễn phí vận chuyển · Tiết kiệm ${formatMoney(voucher.estimated_saving)}`
        : `Giảm ${formatMoney(voucher.discount_value)} · Tiết kiệm ${formatMoney(voucher.estimated_saving)}`;
  const minimum = document.createElement('p');
  minimum.textContent = `Đơn tối thiểu ${formatMoney(voucher.min_order_value)}`;
  const reason = document.createElement('p');
  reason.textContent =
    `${voucher.match_reason} · Độ phù hợp ${Math.round((voucher.relevance_score || 0) * 100)}%`;
  card.append(title, discount, reason, minimum);

  if (!voucher.is_eligible) {
    const missing = document.createElement('p');
    missing.textContent = `Cần mua thêm ${formatMoney(voucher.missing_amount)}`;
    card.append(missing);
  }

  if (voucher.code) {
    const code = document.createElement('p');
    code.textContent = `Mã: ${voucher.code}`;
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = 'Copy mã';
    button.addEventListener('click', () => {
      copyCode(voucher.code, button)
        .then(() =>
          logInteraction(voucher, 'COPY_CODE').catch(error => {
            statusElement.textContent = `Đã copy nhưng không ghi nhận được: ${error.message}`;
          }),
        )
        .catch(error => {
          statusElement.textContent = `Không copy được mã: ${error.message}`;
        });
    });
    card.append(code, button);
  } else {
    const noCode = document.createElement('p');
    noCode.textContent = 'Không cần mã';
    card.append(noCode);
  }

  if (voucher.source_url) {
    try {
      const source = new URL(voucher.source_url);
      if (['http:', 'https:'].includes(source.protocol)) {
        const link = document.createElement('a');
        link.href = source.href;
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
        link.textContent = 'Đến ưu đãi';
        link.addEventListener('click', () => {
          logInteraction(voucher, 'CLICK_LINK').catch(error => {
            statusElement.textContent = `Không ghi nhận được lượt bấm: ${error.message}`;
          });
        });
        card.append(link);
      }
    } catch {
      // Ignore malformed third-party URLs; the voucher can still be copied.
    }
  }
  container.append(card);
}

function renderList(container, rows, emptyMessage) {
  clear(container);
  if (!rows.length) {
    const empty = document.createElement('p');
    empty.className = 'empty';
    empty.textContent = emptyMessage;
    container.append(empty);
    return;
  }
  rows.forEach(voucher => renderVoucher(voucher, container));
}

function renderState(state) {
  currentState = state;
  if (!state) {
    statusElement.textContent = 'Không nhận được trạng thái từ trang Shopee.';
    return;
  }
  if (state.loading) {
    statusElement.textContent = 'Đang tìm voucher…';
    return;
  }
  if (state.error) {
    statusElement.textContent = state.error;
    renderList(eligibleList, [], 'Không tải được voucher.');
    renderList(buyMoreList, [], 'Hãy kiểm tra kết nối backend.');
    renderList(otherList, [], 'Hãy kiểm tra kết nối backend.');
    return;
  }

  const context = state.context;
  const result = state.result;
  if (context) {
    const labels = [context.shop_name, context.product_title].filter(Boolean);
    const emptyContext =
      ['CART', 'CHECKOUT'].includes(context.page_type)
        ? 'Không đọc được tên shop'
        : 'Không đọc được sản phẩm/shop';
    pageInfoElement.textContent =
      `${context.page_type} · ${labels.join(' · ') || emptyContext} · ${formatMoney(context.cart_total)}`;
  } else {
    pageInfoElement.textContent = 'Mở một trang Shopee để bắt đầu.';
  }
  const missingCartContext =
    context &&
    ['CART', 'CHECKOUT'].includes(context.page_type) &&
    !context.shop_name;
  statusElement.textContent = missingCartContext
    ? 'Chưa đọc được tên shop; đã ẩn voucher không liên quan.'
    : result
      ? `Tìm thấy ${result.total_matches || 0} voucher${state.cached ? ' · cache 60 giây' : ''}.`
      : 'Chưa có kết quả.';
  const groupedIds = new Set(
    [
      ...(result?.eligible_vouchers || []),
      ...(result?.buy_more_vouchers || []),
    ].map(voucher => voucher.id),
  );
  const other = (result?.matches || []).filter(
    voucher => !groupedIds.has(voucher.id),
  );
  renderList(
    eligibleList,
    result?.eligible_vouchers || [],
    'Chưa có mã đủ điều kiện.',
  );
  renderList(
    buyMoreList,
    result?.buy_more_vouchers || [],
    'Không có mã gần mức đơn tối thiểu.',
  );
  renderList(otherList, other, 'Không có voucher phù hợp khác.');
}

async function sendToActiveTab(message) {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  let hostname = '';
  try {
    hostname = new URL(tab?.url || '').hostname.toLowerCase();
  } catch {
    hostname = '';
  }
  if (
    !tab?.id ||
    (hostname !== 'shopee.vn' && !hostname.endsWith('.shopee.vn'))
  ) {
    throw new Error('Hãy mở một trang Shopee trước.');
  }
  return chrome.tabs.sendMessage(tab.id, message);
}

async function loadState() {
  try {
    const state = await sendToActiveTab({ type: 'GET_PAGE_STATE' });
    renderState(state);
    if (state?.loading) {
      clearTimeout(statePoll);
      statePoll = setTimeout(loadState, 400);
    }
  } catch (error) {
    statusElement.textContent = error.message || 'Không kết nối được content script.';
  }
}

window.addEventListener('unload', () => clearTimeout(statePoll));

document.getElementById('refresh').addEventListener('click', async () => {
  statusElement.textContent = 'Đang làm mới…';
  try {
    renderState(await sendToActiveTab({ type: 'REFRESH_PAGE' }));
  } catch (error) {
    statusElement.textContent = error.message || 'Không thể làm mới voucher.';
  }
});

document.getElementById('backend-form').addEventListener('submit', async event => {
  event.preventDefault();
  statusElement.textContent = 'Đang lưu cấu hình…';
  try {
    const result = await chrome.runtime.sendMessage({
      type: 'SET_BACKEND_URL',
      url: backendInput.value.trim(),
    });
    if (!result?.ok) throw new Error(result?.error || 'Không lưu được URL backend.');
    backendInput.value = result.url;
    statusElement.textContent = 'Đã lưu URL backend.';
    try {
      renderState(await sendToActiveTab({ type: 'REFRESH_PAGE' }));
    } catch (error) {
      statusElement.textContent = `Đã lưu URL; không làm mới được: ${error.message}`;
    }
  } catch (error) {
    statusElement.textContent = error.message || 'Không lưu được URL backend.';
  }
});

chrome.runtime
  .sendMessage({ type: 'GET_BACKEND_URL' })
  .then(result => {
    if (result?.ok) backendInput.value = result.url;
    else statusElement.textContent = result?.error || 'Không đọc được cấu hình backend.';
  })
  .catch(error => {
    statusElement.textContent = error.message || 'Không đọc được cấu hình backend.';
  });

loadState();
