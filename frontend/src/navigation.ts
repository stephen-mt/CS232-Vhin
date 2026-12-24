import {
  MessageSquare,
  Database,
  BookOpen,
  FileText,
  Settings,
  FlaskConical,
  Activity,
} from 'lucide-react'
export type Page =
  | 'Workspace'
  | 'Explorer'
  | 'Ontology'
  | 'Documents'
  | 'Agents'
  | 'Evaluation'
  | 'Sources'
export type Role = 'analyst' | 'steward' | 'admin'
export const roles: Record<
  Role,
  {
    label: string
    home: Page
    nav: { page: Page; label: string; icon: typeof Activity }[]
  }
> = {
  analyst: {
    label: 'Business analyst',
    home: 'Workspace',
    nav: [
      { page: 'Workspace', label: 'Ask Vhin', icon: MessageSquare },
      { page: 'Explorer', label: 'Explore data', icon: Database },
    ],
  },
  steward: {
    label: 'Knowledge steward',
    home: 'Ontology',
    nav: [
      { page: 'Ontology', label: 'Knowledge', icon: BookOpen },
      { page: 'Documents', label: 'Documents', icon: FileText },
    ],
  },
  admin: {
    label: 'AI administrator',
    home: 'Agents',
    nav: [
      { page: 'Agents', label: 'Agent profiles', icon: Settings },
      { page: 'Evaluation', label: 'Evaluation', icon: FlaskConical },
      { page: 'Sources', label: 'Sources & services', icon: Activity },
    ],
  },
}
export function initialRole(): Role {
  try {
    const v = localStorage.getItem('vhin-role')
    return v && v in roles ? (v as Role) : 'analyst'
  } catch {
    return 'analyst'
  }
}
