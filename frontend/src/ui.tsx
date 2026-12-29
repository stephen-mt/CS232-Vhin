import type {ReactNode} from 'react'
import {Search,X} from 'lucide-react'
export type Row=Record<string,any>
export function Heading({title,description,action}:{title:string;description?:string;action?:ReactNode}){
 return <header className="heading"><div><h1>{title}</h1>{description&&<p>{description}</p>}</div>{action&&<div className="heading-actions">{action}</div>}</header>
}
export function ErrorMessage({message}:{message:string}){return message?<div className="error" role="alert">{message}</div>:null}
export function Spinner({label='Loading…'}:{label?:string}){return <div className="muted spinner" role="status"><span className="spin"/>{label}</div>}
export function Empty({title,children,icon,action}:{title:string;children?:ReactNode;icon?:ReactNode;action?:ReactNode}){
 return <div className="empty">{icon&&<span className="empty-icon">{icon}</span>}<strong>{title}</strong>{children&&<div>{children}</div>}{action&&<div>{action}</div>}</div>
}
export function Badge({value}:{value:string}){return <span className={'badge '+value.replaceAll(' ','-')}><span className="badge-dot"/>{value.replaceAll('_',' ')}</span>}
export function FilterInput({value,onChange,label,placeholder}:{value:string;onChange:(v:string)=>void;label:string;placeholder?:string}){
 return <div className="filter-input"><Search size={16}/><input aria-label={label} placeholder={placeholder||label} value={value} onChange={e=>onChange(e.target.value)}/>{value&&<button type="button" className="iconbtn" aria-label={'Clear '+label.toLowerCase()} onClick={()=>onChange('')}><X size={14}/></button>}</div>
}
export function Tabs({tabs,value,onChange,label}:{tabs:{id:string;label:string}[];value:string;onChange:(v:string)=>void;label:string}){
 return <div className="tabs" role="tablist" aria-label={label}>{tabs.map(t=><button key={t.id} type="button" role="tab" aria-selected={value===t.id} onClick={()=>onChange(t.id)}>{t.label}</button>)}</div>
}
export const fmt=(n:any)=>typeof n==='number'?n.toLocaleString(undefined,{maximumFractionDigits:3}):'—'
export const bytes=(n:any)=>typeof n==='number'?n>=1048576?(n/1048576).toFixed(2)+' MiB':(n/1024).toFixed(1)+' KiB':'—'
