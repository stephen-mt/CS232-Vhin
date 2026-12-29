export async function api<T=any>(path:string,body?:unknown,method?:string):Promise<T>{
  const res=await fetch('/api'+path,body===undefined&&!method?undefined:{method:method||'POST',headers:body instanceof FormData||body===undefined?{}:{'Content-Type':'application/json'},body:body===undefined?undefined:body instanceof FormData?body:JSON.stringify(body)})
  if(!res.ok){let msg=res.statusText;try{const data=await res.json();msg=typeof data.detail==='string'?data.detail:JSON.stringify(data.detail)}catch{}throw new Error(msg)}
  return res.json()
}
export async function stream(path:string,question:string,onEvent:(type:string,data:any)=>void,signal?:AbortSignal){
  const r=await fetch('/api'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question}),signal})
  if(!r.ok){let detail=r.statusText;try{const j=await r.json();detail=typeof j.detail==='string'?j.detail:JSON.stringify(j.detail)}catch{}throw new Error(detail)}
  if(!r.body)throw new Error('No event stream')
  const reader=r.body.getReader(),decoder=new TextDecoder()
  let buf='',terminal=false
  function consume(chunk:string){
    buf+=chunk
    let boundary:RegExpExecArray|null
    while((boundary=/\r?\n\r?\n/.exec(buf))){
      const raw=buf.slice(0,boundary.index);buf=buf.slice(boundary.index+boundary[0].length)
      const lines=raw.split(/\r?\n/)
      const type=lines.find(x=>x.startsWith('event:'))?.slice(6).trim()
      const data=lines.filter(x=>x.startsWith('data:')).map(x=>x.slice(5).replace(/^ /,'')).join('\n')
      if(type&&data){if(type==='final'||type==='error')terminal=true;onEvent(type,JSON.parse(data))}
    }
  }
  try{
    while(true){const {done,value}=await reader.read();if(done){consume(decoder.decode());break}consume(decoder.decode(value,{stream:true}))}
    if(!terminal)throw new Error('Agent stream ended before a final response. Check service logs.')
  }finally{reader.releaseLock()}
}
