export async function api<T=any>(path:string,body?:unknown,method?:string):Promise<T>{
  const res=await fetch('/api'+path,body===undefined&&!method?undefined:{method:method||'POST',headers:body instanceof FormData||body===undefined?{}:{'Content-Type':'application/json'},body:body===undefined?undefined:body instanceof FormData?body:JSON.stringify(body)})
  if(!res.ok){let msg=res.statusText;try{const data=await res.json();msg=typeof data.detail==='string'?data.detail:JSON.stringify(data.detail)}catch{}throw new Error(msg)}
  return res.json()
}
export async function stream(path:string,question:string,onEvent:(type:string,data:any)=>void,signal?:AbortSignal){
  const r=await fetch('/api'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question}),signal})
  if(!r.ok){const j=await r.json();throw new Error(j.detail||r.statusText)}
  if(!r.body)throw new Error('No event stream')
  const reader=r.body.getReader(),decoder=new TextDecoder();let buf='',terminal=false
  while(true){const {done,value}=await reader.read();if(done)break;buf+=decoder.decode(value,{stream:true});let end:number
    while((end=buf.indexOf('\n\n'))>=0){const raw=buf.slice(0,end);buf=buf.slice(end+2);const type=raw.split('\n').find(x=>x.startsWith('event: '))?.slice(7);const data=raw.split('\n').find(x=>x.startsWith('data: '))?.slice(6);if(type&&data){if(type==='final'||type==='error')terminal=true;onEvent(type,JSON.parse(data))}}
  }
  if(!terminal)throw new Error('Agent stream ended before a final response. Check service logs.')
}
