import { Link, useLocation } from 'react-router-dom'
import { useUIStore } from '../../store/uiStore'
import clsx from 'clsx'

const nav = [
  { label: 'Overview', to: '/dashboard' },
  { label: 'Steps', to: '/dashboard/steps' },
  { label: 'Workouts', to: '/dashboard/workouts' },
  { label: 'Sleep', to: '/dashboard/sleep' },
  { label: 'Heart', to: '/dashboard/heart' },
  { label: 'Weight', to: '/dashboard/weight' },
  { label: 'Assistant', to: '/dashboard/assistant' },
  { label: 'Settings', to: '/dashboard/settings' },
]

export function Sidebar() {
  const { pathname } = useLocation()
  const collapsed = useUIStore((s) => s.sidebarCollapsed)

  return (
    <aside className={clsx(
      'flex flex-col bg-gray-900 border-r border-gray-800 transition-all duration-200',
      collapsed ? 'w-16' : 'w-56'
    )}>
      <div className="px-4 py-5 border-b border-gray-800">
        <span className={clsx('font-bold text-brand-500', collapsed ? 'text-sm' : 'text-lg')}>
          {collapsed ? 'HD' : 'Health Dashboard'}
        </span>
      </div>
      <nav className="flex-1 py-4 space-y-1 px-2">
        {nav.map((item) => (
          <Link
            key={item.to}
            to={item.to}
            className={clsx(
              'flex items-center px-3 py-2 rounded-md text-sm font-medium transition-colors',
              pathname === item.to
                ? 'bg-brand-500/20 text-brand-400'
                : 'text-gray-400 hover:bg-gray-800 hover:text-gray-100'
            )}
          >
            {!collapsed && item.label}
            {collapsed && item.label[0]}
          </Link>
        ))}
      </nav>
    </aside>
  )
}
