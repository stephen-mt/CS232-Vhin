import {
  MessageSquare,
  Database,
  BookOpen,
  FileText,
  Settings,
  FlaskConical,
  Activity,
  ChartNoAxesCombined,
} from 'lucide-react'

export type Page =
  | 'Workspace'
  | 'Explorer'
  | 'Ontology'
  | 'Documents'
  | 'Agents'
  | 'Evaluation'
  | 'Sources'

// Workspace views change presentation, never API permissions.
export type Role = 'business' | 'analyst' | 'studio'
export const roles: Record<
  Role,
  {
    label: string
    home: Page
    nav: { page: Page; label: string; icon: typeof Activity }[]
  }
> = {
  business: {
    label: 'Business',
    home: 'Workspace',
    nav: [
      { page: 'Workspace', label: 'Ask Vhin', icon: MessageSquare },
      {
        page: 'Explorer',
        label: 'Business metrics',
        icon: ChartNoAxesCombined,
      },
    ],
  },
  analyst: {
    label: 'Analysis',
    home: 'Workspace',
    nav: [
      { page: 'Workspace', label: 'Ask Vhin', icon: MessageSquare },
      { page: 'Explorer', label: 'Data explorer', icon: Database },
    ],
  },
  studio: {
    label: 'Studio',
    home: 'Ontology',
    nav: [
      { page: 'Ontology', label: 'Knowledge', icon: BookOpen },
      { page: 'Documents', label: 'Documents', icon: FileText },
      { page: 'Agents', label: 'Data spaces', icon: Settings },
      { page: 'Evaluation', label: 'Evaluation', icon: FlaskConical },
      { page: 'Sources', label: 'Connections & services', icon: Activity },
    ],
  },
}
export function initialRole(): Role {
  try {
    const v = localStorage.getItem('vhin-workspace-view')
    return v && Object.hasOwn(roles, v) ? (v as Role) : 'business'
  } catch {
    return 'business'
  }
}
