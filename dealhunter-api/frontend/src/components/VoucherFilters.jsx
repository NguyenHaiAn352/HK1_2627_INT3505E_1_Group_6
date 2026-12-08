import React from 'react';

export const DEFAULT_VOUCHER_FILTERS = {
  q: '', platform_id: '', status: 'ACTIVE', discount_type: '',
  min_discount: '', max_min_order: '', sort_by: 'created_at',
  sort_order: 'desc', page: 1, page_size: 20,
};

const discountTypes = [
  ['', 'Tất cả loại giảm giá'], ['FIXED_AMOUNT', 'Giảm tiền'],
  ['PERCENTAGE', 'Giảm phần trăm'], ['FREE_SHIPPING', 'Miễn phí vận chuyển'],
];
const sortFields = [
  ['created_at', 'Ngày tạo'], ['expiry_date', 'Ngày hết hạn'],
  ['discount_value', 'Mức giảm'], ['min_order_value', 'Đơn tối thiểu'], ['title', 'Tên voucher'],
];
function Field({label, children}) {
  return <label className="dh-filter-field"><span>{label}</span>{children}</label>;
}
function Options({items}) {
  return items.map(([value,label]) => <option key={value} value={value}>{label}</option>);
}
export default function VoucherFilters({filters, setFilters, platforms}) {
  const change = (key, value) => setFilters(old => {
    const next = {...old, [key]: value, page: 1};
    if (key === 'discount_type') {
      next.min_discount = '';
      if (!['FIXED_AMOUNT','PERCENTAGE'].includes(value) && next.sort_by === 'discount_value') {
        next.sort_by = 'created_at';
      }
    }
    return next;
  });
  const comparable = ['FIXED_AMOUNT','PERCENTAGE'].includes(filters.discount_type);
  return <section className="panel dh-advanced-filters" aria-label="Bộ lọc voucher">
    <div className="dh-filter-grid">
      <Field label="Tìm kiếm"><input value={filters.q} placeholder="Tên hoặc mã voucher…" onChange={e=>change('q',e.target.value)}/></Field>
      <Field label="Sàn"><select value={filters.platform_id} onChange={e=>change('platform_id',e.target.value)}><Options items={[["","Tất cả sàn"],...platforms]}/></select></Field>
      <Field label="Trạng thái"><select value={filters.status} onChange={e=>change('status',e.target.value)}><Options items={[["ALL","Tất cả"],["ACTIVE","Còn hiệu lực"],["EXPIRED","Hết hạn"],["INACTIVE","Ngừng hoạt động"]]}/></select></Field>
      <Field label="Loại giảm giá"><select value={filters.discount_type} onChange={e=>change('discount_type',e.target.value)}><Options items={discountTypes}/></select></Field>
      <Field label={filters.discount_type==='PERCENTAGE'?'Mức giảm tối thiểu (%)':'Mức giảm tối thiểu (đ)'}><input type="number" min="0" max={filters.discount_type==='PERCENTAGE'?100:undefined} step="any" disabled={!comparable} value={filters.min_discount} placeholder={comparable?'Không giới hạn':'Chọn loại giảm giá'} onChange={e=>{if(e.target.validity.valid)change('min_discount',e.target.value)}}/></Field>
      <Field label="Ngưỡng đơn tối thiểu tối đa (đ)"><input type="number" min="0" step="any" value={filters.max_min_order} placeholder="Không giới hạn" onChange={e=>{if(e.target.validity.valid)change('max_min_order',e.target.value)}}/></Field>
      <Field label="Sắp xếp theo"><select value={filters.sort_by} onChange={e=>change('sort_by',e.target.value)}>{sortFields.map(([v,l])=><option key={v} value={v} disabled={v==='discount_value'&&!comparable}>{l}</option>)}</select></Field>
      <Field label="Thứ tự"><select value={filters.sort_order} onChange={e=>change('sort_order',e.target.value)}><Options items={[["desc","Giảm dần"],["asc","Tăng dần"]]}/></select></Field>
    </div>
    <div className="dh-filter-footer"><small>Chọn giảm tiền hoặc giảm phần trăm để lọc và sắp xếp mức giảm cùng đơn vị.</small><button type="button" onClick={()=>setFilters({...DEFAULT_VOUCHER_FILTERS})}>Đặt lại bộ lọc</button></div>
  </section>;
}
