import React, { useRef, useState } from 'react';
import { Copy } from 'lucide-react';
import { logInteraction, money, send } from '../api';
import { offerUrl } from '../affiliate';
import './RecommendationPanel.css';

const PAGE_SIZE = 6;

export default function RecommendationPanel() {
  const [query, setQuery] = useState('');
  const [cartTotal, setCartTotal] = useState('');
  const [vouchers, setVouchers] = useState([]);
  const [totalMatches, setTotalMatches] = useState(0);
  const [activeSearch, setActiveSearch] = useState(null);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState('');
  const loggedViews = useRef(new Set());

  async function loadPage(search, pageNumber) {
    setLoading(true);
    setMessage('');
    try {
      const response = await send(
        'POST',
        '/recommend',
        {
          query: search.query,
          cart_total: search.cartTotal,
          page_type: 'OTHER',
          limit: PAGE_SIZE,
          offset: (pageNumber - 1) * PAGE_SIZE,
        },
        false,
      );
      const rows = response.data.matches || [];
      const total = response.data.total_matches || 0;
      setVouchers(rows);
      setTotalMatches(total);
      setPage(pageNumber);
      setMessage(`Tìm thấy ${total} voucher phù hợp.`);
      for (const voucher of rows) {
        const key = `${search.query}:${voucher.id}`;
        if (loggedViews.current.has(key)) continue;
        loggedViews.current.add(key);
        logInteraction({
          voucher_id: voucher.id,
          product_title: search.query,
          cart_total: search.cartTotal,
          action_type: 'VIEW',
        }).catch(() => {
          setMessage('Đã có kết quả nhưng không ghi nhận được lượt xem.');
        });
      }
    } catch (error) {
      setVouchers([]);
      setTotalMatches(0);
      setMessage(error.message || 'Không thể lấy gợi ý voucher.');
    } finally {
      setLoading(false);
    }
  }

  async function recommend(event) {
    event.preventDefault();
    if (!query.trim()) {
      setMessage('Nhập tên sản phẩm, shop hoặc từ khóa muốn tìm.');
      setVouchers([]);
      setTotalMatches(0);
      setActiveSearch(null);
      setPage(1);
      return;
    }

    const search = {
      query: query.trim(),
      cartTotal: cartTotal === '' ? 0 : Number(cartTotal),
    };
    setActiveSearch(search);
    await loadPage(search, 1);
  }

  async function changePage(nextPage) {
    if (!activeSearch || loading) return;
    const pageCount = Math.ceil(totalMatches / PAGE_SIZE);
    if (nextPage < 1 || nextPage > pageCount) return;
    await loadPage(activeSearch, nextPage);
  }

  function getInteractionContext() {
    return activeSearch || {
      query: query.trim(),
      cartTotal: cartTotal === '' ? 0 : Number(cartTotal),
    };
  }

  async function copyCode(voucher) {
    try {
      await navigator.clipboard.writeText(voucher.code);
    } catch {
      setMessage('Không thể sao chép mã vào clipboard.');
      return;
    }
    try {
      const context = getInteractionContext();
      await logInteraction({
        voucher_id: voucher.id,
        product_title: context.query,
        cart_total: context.cartTotal,
        action_type: 'COPY_CODE',
      });
      setMessage('Đã sao chép mã và ghi nhận tương tác.');
    } catch {
      setMessage('Đã sao chép mã nhưng không ghi nhận được tương tác.');
    }
  }

  function trackClick(voucher) {
    const context = getInteractionContext();
    logInteraction({
      voucher_id: voucher.id,
      product_title: context.query,
      cart_total: context.cartTotal,
      action_type: 'CLICK_LINK',
    }).catch(() => {
      setMessage('Không ghi nhận được lượt bấm ưu đãi.');
    });
  }

  return (
    <section className="panel recommendation-panel">
      <div className="page-intro">
        <div>
          <span className="eyebrow">MACHINE LEARNING</span>
          <h2>Gợi ý voucher thông minh</h2>
          <p>Nhập sản phẩm, tên shop hoặc từ khóa để xếp hạng ưu đãi.</p>
        </div>
      </div>
      <form className="dh-toolbar recommendation-form" onSubmit={recommend}>
        <label>
          Sản phẩm / shop / từ khóa
          <input
            value={query}
            maxLength={500}
            onChange={event => setQuery(event.target.value)}
            placeholder="Ví dụ: Nhạc cụ Tiến Đạt"
          />
        </label>
        <label>
          Giá trị đơn hàng
          <input
            type="number"
            min="0"
            step="1"
            value={cartTotal}
            onChange={event => setCartTotal(event.target.value)}
            placeholder="0"
          />
        </label>
        <button className="primary-btn" disabled={loading}>
          {loading ? 'Đang tìm…' : 'Gợi ý voucher'}
        </button>
      </form>
      {message && <p role="status">{message}</p>}
      {!!vouchers.length && (
        <>
          <div className="voucher-grid recommendation-grid">
            {vouchers.map(voucher => {
              const voucherUrl = offerUrl(voucher);
              return (
                <article
                  className="voucher-card recommendation-card"
                  key={voucher.id}
                >
                  <strong>{voucher.title}</strong>
                  <p>{voucher.match_reason}</p>
                  <p>
                    Độ phù hợp: {Math.round(voucher.relevance_score * 100)}% ·
                    Ước tính tiết kiệm: {money(voucher.estimated_saving)}
                  </p>
                  <p>Đơn tối thiểu: {money(voucher.min_order_value)}</p>
                  {(voucher.code || voucherUrl) && (
                    <div className="recommendation-card-actions">
                      {voucher.code && (
                        <button
                          type="button"
                          className="coupon-code"
                          aria-label={`Sao chép mã ${voucher.code}`}
                          onClick={() => copyCode(voucher)}
                        >
                          <span>{voucher.code}</span>
                          <Copy size={14} aria-hidden="true" />
                        </button>
                      )}
                      {voucherUrl && (
                        <a
                          className="primary-btn"
                          href={voucherUrl}
                          target="_blank"
                          rel="noopener noreferrer"
                          onClick={() => trackClick(voucher)}
                        >
                          Đến ưu đãi
                        </a>
                      )}
                    </div>
                  )}
                </article>
              );
            })}
          </div>
          {totalMatches > PAGE_SIZE && (
            <nav className="recommendation-pagination" aria-label="Phân trang voucher">
              <button
                type="button"
                className="recommendation-page-button"
                disabled={page <= 1 || loading}
                onClick={() => changePage(page - 1)}
              >
                Trang trước
              </button>
              <span>
                Trang {page} / {Math.ceil(totalMatches / PAGE_SIZE)}
              </span>
              <button
                type="button"
                className="recommendation-page-button"
                disabled={page >= Math.ceil(totalMatches / PAGE_SIZE) || loading}
                onClick={() => changePage(page + 1)}
              >
                Trang sau
              </button>
            </nav>
          )}
        </>
      )}
    </section>
  );
}
