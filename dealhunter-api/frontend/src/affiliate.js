function isHost(hostname, domain) {
  return hostname === domain || hostname.endsWith(`.${domain}`);
}

export function offerUrl(voucher) {
  try {
    const sourceUrl = new URL(voucher?.source_url ?? '');
    if (!['http:', 'https:'].includes(sourceUrl.protocol)) return null;

    let targetUrl = sourceUrl;
    if (isHost(sourceUrl.hostname.toLowerCase(), 'isclix.com')) {
      const targetValue = sourceUrl.searchParams.get('url');
      if (!sourceUrl.pathname.startsWith('/deep_link/') || !targetValue) {
        return sourceUrl.href;
      }

      targetUrl = new URL(targetValue);
    }

    if (!isHost(targetUrl.hostname.toLowerCase(), 'shopee.vn')) {
      return sourceUrl.href;
    }

    if (
      targetUrl.pathname.replace(/\/+$/, '') === '/search' &&
      targetUrl.searchParams.has('promotionId')
    ) {
      const bracketMatch = (voucher.title ?? '').match(/^\[([^\]]+)\]/u);
      let keyword = bracketMatch?.[1]
        .replace(/[^\p{L}\p{N}_\s]/gu, ' ')
        .replace(/\s+/gu, ' ')
        .trim();

      if (!keyword && voucher.category_name && voucher.category_name !== 'Other') {
        keyword = voucher.category_name;
      }

      targetUrl = new URL('https://shopee.vn/search');
      if (keyword) {
        targetUrl.searchParams.set('keyword', keyword);
      } else {
        targetUrl.pathname = '/m/ma-giam-gia';
      }
    }

    return targetUrl.href;
  } catch {
    return null;
  }
}
