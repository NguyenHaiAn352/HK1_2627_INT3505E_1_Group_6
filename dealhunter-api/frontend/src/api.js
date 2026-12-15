const BASE='/api/v1';
const SESSION_KEY='dealhunter.session';
let tokens=null, refreshing=null;

function loadSession(){
  try{
    const value=sessionStorage.getItem(SESSION_KEY);
    if(!value)return null;
    const parsed=JSON.parse(value);
    if(!parsed?.access_token||!parsed?.refresh_token)return null;
    return parsed;
  }catch{
    sessionStorage.removeItem(SESSION_KEY);
    return null;
  }
}

tokens=loadSession();

export const session={
  get:()=>tokens,
  set:t=>{
    tokens=t;
    if(t){
      try{
        sessionStorage.setItem(SESSION_KEY,JSON.stringify(t));
      }catch{
        sessionStorage.removeItem(SESSION_KEY);
      }
    }
  },
  clear:()=>{
    tokens=null;
    refreshing=null;
    sessionStorage.removeItem(SESSION_KEY);
  }
};
export function query(params={}){const q=new URLSearchParams(Object.entries(params).filter(([,v])=>v!==''&&v!==null&&v!==undefined));return q.size?'?'+q:''}
async function raw(path,method,body,token){const headers={Accept:'application/json'};if(body!==undefined)headers['Content-Type']='application/json';if(token)headers.Authorization='Bearer '+token;let r;try{r=await fetch(BASE+path,{method,headers,body:body===undefined?undefined:JSON.stringify(body)})}catch{throw new Error('Không kết nối được backend. Kiểm tra máy chủ và Vite proxy.')};let data=null;if(r.status!==204){const text=await r.text();try{data=JSON.parse(text)}catch{data={detail:text.slice(0,200)}}}if(!r.ok){const e=new Error(data?.error?.message||data?.detail||data?.message||`HTTP ${r.status}`);e.status=r.status;throw e}return data}
export async function request(path,{method='GET',body,auth=true}={}){const used=auth?tokens?.access_token:null;try{return await raw(path,method,body,used)}catch(e){if(e.status!==401||!auth||!tokens?.refresh_token)throw e;if(tokens.access_token===used){if(!refreshing){const original=tokens;refreshing=raw('/auth/refresh','POST',{grant_type:'refresh_token',refresh_token:original.refresh_token},null).then(t=>{if(tokens===original)tokens=t;return t}).catch(err=>{if(tokens===original){session.clear();window.dispatchEvent(new Event('session-expired'))}throw err}).finally(()=>{refreshing=null})}await refreshing}if(!tokens)throw e;const retryBody=path==='/auth/logout'?{refresh_token:tokens.refresh_token}:body;return raw(path,method,retryBody,tokens.access_token)}}
export const get=(path,params,auth=true)=>request(path+query(params),{auth});
export const send=(method,path,body,auth=true)=>request(path,{method,body,auth});
export const id=v=>encodeURIComponent(v);
export const money=v=>v==null?'—':new Intl.NumberFormat('vi-VN',{style:'currency',currency:'VND'}).format(v);
export const date=v=>v?new Date(v).toLocaleString('vi-VN'):'—';

function getInteractionSessionId(){
  const key='dealhunter.interaction.session';
  let value=localStorage.getItem(key);
  if(!value){value=crypto.randomUUID();localStorage.setItem(key,value)}
  return value;
}

export async function logInteraction({voucher_id,product_title=null,cart_total=null,action_type}){
  return send('POST','/interactions',{
    session_id:getInteractionSessionId(),
    voucher_id,
    product_title,
    cart_total,
    action_type
  },false);
}
