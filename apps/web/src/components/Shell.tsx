import {
  Activity,
  BarChart3,
  Beaker,
  BookOpenText,
  Bot,
  GitCompareArrows,
  Home,
  ListChecks,
  Menu,
  Plus,
  Settings,
  X,
} from 'lucide-react'
import { useState, type PropsWithChildren } from 'react'
import { NavLink } from 'react-router-dom'

const navigation = [
  { group: 'Start here', items: [
    { to: '/', label: 'Home', icon: Home },
    { to: '/reports', label: 'Evaluations', icon: BookOpenText },
    { to: '/tasks', label: 'Tasks', icon: ListChecks },
    { to: '/harnesses', label: 'Agent behavior', icon: Bot },
  ] },
  { group: 'Advanced', items: [
    { to: '/compare', label: 'Compare results', icon: GitCompareArrows },
    { to: '/experiments', label: 'Experiments', icon: Beaker },
    { to: '/settings', label: 'System', icon: Settings },
  ] },
]

export function Shell({ children }: PropsWithChildren) {
  const [open, setOpen] = useState(false)
  return (
    <div className="app-shell">
      <aside className={open ? 'sidebar sidebar-open' : 'sidebar'}>
        <div className="brand-row">
          <div className="brand-mark" aria-hidden="true"><BarChart3 size={20} /></div>
          <div><strong>HarnessForge</strong><span>Test coding agents</span></div>
          <button className="icon-button close-nav" onClick={() => setOpen(false)} aria-label="Close navigation"><X size={18} /></button>
        </div>
        <NavLink className="sidebar-create" to="/runs/new" onClick={() => setOpen(false)}><Plus size={16} />New evaluation</NavLink>
        <nav aria-label="Primary navigation">
          {navigation.map(({ group, items }) => <div className="nav-group" key={group}>
            <span>{group}</span>
            {items.map(({ to, label, icon: Icon }) => (
              <NavLink key={to} to={to} end={to === '/'} onClick={() => setOpen(false)}>
                <Icon aria-hidden="true" size={17} />{label}
              </NavLink>
            ))}
          </div>)}
        </nav>
        <div className="sidebar-foot"><Activity size={15} aria-hidden="true" /> Runs stay local</div>
      </aside>
      {open && <button className="scrim" aria-label="Close navigation" onClick={() => setOpen(false)} />}
      <div className="content-column">
        <header className="mobile-bar">
          <button className="icon-button" onClick={() => setOpen(true)} aria-label="Open navigation"><Menu size={20} /></button>
          <strong>HarnessForge</strong>
        </header>
        <main>{children}</main>
      </div>
    </div>
  )
}

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle: string; actions?: React.ReactNode }) {
  return <header className="page-header"><div><h1>{title}</h1><p>{subtitle}</p></div>{actions && <div className="page-actions">{actions}</div>}</header>
}
