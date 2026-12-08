import React, {useEffect, useState} from 'react';
import {get, send, id, date} from '../api';

const STATUS = {PENDING:'Đang chờ', RUNNING:'Đang chạy', SUCCESS:'Thành công', FAILED:'Thất bại'};
const PAGE_SIZE = 20;
const inProgress = row => ['PENDING','RUNNING'].includes(row?.status);
const origin = value => ({ADMIN:'Quản trị viên', SCHEDULER:'Lịch tự động'}[value] || value || '—');
function Status({value}) {
  return <span className={'dh-job-status dh-job-'+String(value).toLowerCase()}>{STATUS[value] || value || '—'}</span>;
}
export default function CollectionJobs({platforms, action, reload, notify, busy}) {
  const [platform,setPlatform] = useState('');
  const [status,setStatus] = useState('');
  const [page,setPage] = useState(1);
  const [data,setData] = useState(null);
  const [error,setError] = useState('');
  const [refresh,setRefresh] = useState(0);
  const [selected,setSelected] = useState(null);
  const [detail,setDetail] = useState(null);
  const [detailError,setDetailError] = useState('');
  useEffect(()=>{
    let live=true, timer;
    setData(null); setError('');
    async function load(){
      let delay=15000;
      try {
        const result=await get('/collection-jobs',{platform_id:platform,status,page,page_size:PAGE_SIZE});
        if(!live)return;
        if(!Array.isArray(result?.data))throw new Error('Phản hồi danh sách job không hợp lệ.');
        const last=Math.max(1,Math.ceil((result.meta?.total??0)/PAGE_SIZE));
        if(page>last){setPage(last);return;}
        setData(result);setError('');
        if(result.data.some(inProgress))delay=5000;
      } catch(e){if(live)setError(e.message);}
      finally{if(live)timer=setTimeout(load,delay);}
    }
    load(); return()=>{live=false;clearTimeout(timer);};
  },[platform,status,page,reload,refresh]);
  useEffect(()=>{
    setDetail(null);setDetailError('');
    if(!selected)return;
    let live=true,timer;
    async function load(){
      try{
        const result=await get('/collection-jobs/'+id(selected));
        if(!live)return;
        const row=result?.data??result;
        setDetail(row);setDetailError('');
        if(inProgress(row))timer=setTimeout(load,5000);
      }catch(e){if(live)setDetailError(e.message);}
    }
    load();return()=>{live=false;clearTimeout(timer);};
  },[selected,reload,refresh]);
  const rows=data?.data??[];
  const total=data?.meta?.total??0;
  const platformName=value=>value?(platforms.find(p=>p[0]===value)?.[1]||value):'Tất cả sàn';
  return <>
    <div className="page-intro"><div><span className="eyebrow">DEALHUNTER</span><h1>Đồng bộ AccessTrade</h1><p>Quản lý và theo dõi các job đồng bộ dữ liệu.</p></div></div>
    <div className="panel dh-advanced-filters">
      <div className="dh-toolbar">
        <label className="dh-filter-field"><span>Sàn</span><select value={platform} onChange={e=>{setPlatform(e.target.value);setPage(1);}}><option value="">Tất cả sàn</option>{platforms.map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>
        <label className="dh-filter-field"><span>Trạng thái</span><select value={status} onChange={e=>{setStatus(e.target.value);setPage(1);}}><option value="">Tất cả trạng thái</option>{Object.entries(STATUS).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>
        <button type="button" disabled={busy} className="primary-btn" onClick={()=>action(async()=>{const result=await send('POST','/collection-runs',platform?{platform_id:platform}:{});const row=result?.data??result;setStatus('');setPage(1);if(row?.id)setSelected(row.id);},'Đã gửi yêu cầu đồng bộ vào hàng đợi.')}>Tạo phiên bất đồng bộ</button>
        <button type="button" disabled={busy} className="primary-btn" onClick={()=>action(async()=>{const result=await send('POST','/collection-jobs/sync-now');const r=result?.data??result;setPlatform('');setStatus('');setPage(1);if(r.collection_run_id)setSelected(r.collection_run_id);notify(`Đã lấy ${r.total_fetched??0}, thêm ${r.inserted_count??0}, cập nhật ${r.updated_count??0}, bỏ qua ${r.skipped_count??0}`);})}>Đồng bộ ngay (tất cả sàn)</button>
        <button type="button" onClick={()=>setRefresh(x=>x+1)}>Làm mới</button>
      </div>
      <small>Job đang chờ hoặc đang chạy được cập nhật mỗi 5 giây; các trang khác mỗi 15 giây. Tổng số theo bộ lọc: {total}.</small>
    </div>
    {busy&&<p role="status">Đang xử lý yêu cầu…</p>}
    {error&&<p role="alert" className="error-banner">{error}</p>}
    {!data&&!error&&<p role="status">Đang tải danh sách job…</p>}
    {data&&!rows.length&&<div className="empty">Không có job phù hợp.</div>}
    {rows.map(r=><div className="dh-row" key={r.id}>
      <div className="dh-grow"><strong><Status value={r.status}/> · {r.source_type} · {origin(r.triggered_by)}</strong><p>{platformName(r.platform_id)} · {date(r.started_at)}</p><small>Thu thập {r.total_fetched} · Thêm {r.inserted_count} · Cập nhật {r.updated_count}</small>{r.error_message&&<p className="dh-job-error">{r.error_message}</p>}</div>
      <button type="button" onClick={()=>setSelected(r.id)}>Chi tiết</button>
    </div>)}
    <div className="dh-pager"><button disabled={page<=1||!data} onClick={()=>setPage(p=>p-1)}>Trang trước</button><span>{page} / {Math.max(1,Math.ceil(total/PAGE_SIZE))}</span><button disabled={!data||page*PAGE_SIZE>=total} onClick={()=>setPage(p=>p+1)}>Trang sau</button></div>
    {selected&&<div className="panel dh-job-detail"><div className="dh-filter-footer"><h2>Chi tiết job</h2><button onClick={()=>setSelected(null)}>Đóng</button></div>{detailError&&<p role="alert">{detailError}</p>}{!detail&&!detailError&&<p>Đang tải…</p>}{detail&&<><Status value={detail.status}/><dl>{[['ID',detail.id],['Sàn',platformName(detail.platform_id)],['Nguồn',detail.source_type],['Kích hoạt bởi',origin(detail.triggered_by)],['Bắt đầu',date(detail.started_at)],['Kết thúc',date(detail.finished_at)],['Thu thập',detail.total_fetched],['Thêm mới',detail.inserted_count],['Cập nhật',detail.updated_count],['Lỗi',detail.error_message||'Không có']].map(([k,v])=><React.Fragment key={k}><dt>{k}</dt><dd>{v??'—'}</dd></React.Fragment>)}</dl></>}</div>}
  </>;
}
