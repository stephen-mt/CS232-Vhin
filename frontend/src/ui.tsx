import type { ReactNode } from 'react'
export type Row = Record<string, any>
export function Heading({title,description,action}:{title:string;description:string;action?:ReactNode}){return <header className="heading"><div><h1>{title}</h1><p>{description}</p></div>{action}</header>}
export function ErrorMessage({message}:{message:string}){return message?<div className="error" role="alert">{message}</div>:null}
export function Spinner({label='Loading…'}:{label?:string}){return <div className="muted spinner" role="status"><span className="spin"/>{label}</div>}
export function Empty({title,children}:{title:string;children?:ReactNode}){return <div className="empty"><strong>{title}</strong><div>{children}</div></div>}
export function Badge({value}:{value:string}){return <span className={'badge '+value}>{value.replaceAll('_',' ')}</span>}
export const fmt=(n:any)=>typeof n==='number'?n.toLocaleString(undefined,{maximumFractionDigits:3}):'—'
export const bytes=(n:any)=>typeof n==='number'?n>=1048576?(n/1048576).toFixed(2)+' MiB':(n/1024).toFixed(1)+' KiB':'—'
