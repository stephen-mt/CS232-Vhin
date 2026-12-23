export type Column={name:string,type:string}
export type Dataset={id:string,name:string,description:string,columns:Column[]}
export type Profile={id:string,name:string,description:string,instructions:string,domains:string[],datasets:string[],active:boolean}
export type Domain={name:string,display_name?:string,description?:string}
export type Health={omni:boolean,unity:boolean,inference_enabled:boolean,model:string,admin_configured:boolean,harness?:string,host_ready?:boolean,model_ready?:boolean}
export type Item={id:string,kind:string,role?:string,text?:string,name?:string,status?:string,result_id?:string,chart_id?:string,call_id?:string,sources?:{title:string,url:string}[]}
export type Conversation={id:string,profile_id:string,title:string,status:string,created_at:number,updated_at:number,items?:Item[],history_truncated?:boolean}
export type Result={id:string,profile_id:string,sql:string,datasets:string[],columns:string[],rows:unknown[][],row_count:number,truncated:boolean,elapsed_ms:number,created_at:number}
export type ResultSummary={id:string,sql:string,row_count:number,elapsed_ms:number,created_at:number}
export type Knowledge={kind:string,id:string,title:string,body?:string,description?:string,source?:string,rank?:number,domains?:string[],links?:{category:string,asset_type:string,asset_id:string}[]}
export async function api<T>(path:string,init?:RequestInit):Promise<T>{
 const response=await fetch('/api'+path,{...init,headers:{...init?.headers,...(init?.body instanceof FormData?{}:{'Content-Type':'application/json'})}})
 const body=await response.json().catch(()=>({detail:'The API returned an invalid response.'}))
 if(!response.ok)throw new Error(typeof body.detail==='string'?body.detail:JSON.stringify(body.detail))
 return body as T
}
export const post=<T,>(path:string,body:unknown)=>api<T>(path,{method:'POST',body:JSON.stringify(body)})
export function display(v:unknown):string{return v===null?'—':typeof v==='object'?JSON.stringify(v):String(v)}
