import {Activity,BookOpen,ChartNoAxesCombined,Database,FileText,FlaskConical,ListChecks,MessageSquare,Settings,Layers,GitCompareArrows,Table2} from 'lucide-react'

export type Page='Workspace'|'Explorer'|'Catalog'|'ContextLab'|'Overview'|'Ontology'|'Snippets'|'Review'|'Documents'|'Sources'|'Agents'|'Evaluation'
export type Role='analyst'|'steward'|'admin'
export const roles:Record<Role,{label:string,home:Page,nav:{page:Page,label:string,icon:typeof Activity}[]}>={
 analyst:{label:'Business analyst',home:'Workspace',nav:[{page:'Workspace',label:'Ask Vhin',icon:MessageSquare},{page:'Explorer',label:'Data explorer',icon:ChartNoAxesCombined},{page:'Catalog',label:'Data catalog',icon:Table2}]},
 steward:{label:'Knowledge steward',home:'Overview',nav:[{page:'Overview',label:'Overview',icon:Activity},{page:'Ontology',label:'Pages & domains',icon:BookOpen},{page:'Snippets',label:'Learned snippets',icon:Layers},{page:'Review',label:'Review queue',icon:ListChecks},{page:'Documents',label:'Documents',icon:FileText},{page:'Sources',label:'Knowledge sources',icon:Database},{page:'ContextLab',label:'Context lab',icon:GitCompareArrows}]},
 admin:{label:'AI administrator',home:'Agents',nav:[{page:'Agents',label:'Agent profiles',icon:Settings},{page:'Overview',label:'Ontology health',icon:Activity},{page:'Sources',label:'Knowledge sources',icon:Database},{page:'ContextLab',label:'Context lab',icon:GitCompareArrows},{page:'Evaluation',label:'Evaluation',icon:FlaskConical}]}
}
export function initialRole():Role{try{const v=localStorage.getItem('vhin-role');return v&&v in roles?v as Role:'analyst'}catch{return 'analyst'}}
