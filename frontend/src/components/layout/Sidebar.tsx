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
  { label: 'Profile', to: '/dashboard/profile' },
  { label: 'Memories', to: '/dashboard/memories' },
  { label: 'Settings', to: '/dashboard/settings' },
]

export function Sidebar() {
  const { pathname } = useLocation()
  const collapsed = useUIStore((s) => s.sidebarCollapsed)
  const { sidebarOpen, toggleSidebarMobile } = useUIStore()

  return (
    <aside className={clsx(
      'flex flex-col bg-gray-900 border-r border-gray-800 transition-all duration-300',
      // mobile: slide in/out as fixed overlay; desktop: always visible in flow
      'fixed inset-y-0 left-0 z-50 md:relative md:translate-x-0 md:z-auto',
      sidebarOpen ? 'translate-x-0' : '-translate-x-full md:translate-x-0',
      // desktop collapse width
      collapsed ? 'w-56 md:w-16' : 'w-56'
    )}>
      <div className="px-4 py-5 border-b border-gray-800 flex items-center">
        <span className={clsx('font-bold text-brand-500', collapsed ? 'md:text-sm text-lg' : 'text-lg')}>
          {collapsed ? <span className="hidden md:inline">HD</span> : null}
          {!collapsed ? 'Health Dashboard' : <span className="md:hidden">Health Dashboard</span>}
        </span>
        <button
          className="md:hidden ml-auto text-gray-400 hover:text-white transition-colors"
          onClick={toggleSidebarMobile}
          aria-label="Close menu"
        >
          ✕
        </button>
      </div>
      <nav className="flex-1 py-4 space-y-1 px-2">
        {nav.map((item) => (
          <Link
            key={item.to}
            to={item.to}
            onClick={() => { if (sidebarOpen) toggleSidebarMobile() }}
            className={clsx(
              'flex items-center px-3 py-2 rounded-md text-sm font-medium transition-colors',
              pathname === item.to
                ? 'bg-brand-500/20 text-brand-400'
                : 'text-gray-400 hover:bg-gray-800 hover:text-gray-100'
            )}
          >
            {!collapsed && item.label}
            {collapsed && <span className="hidden md:inline">{item.label[0]}</span>}
            {collapsed && <span className="md:hidden">{item.label}</span>}
          </Link>
        ))}
      </nav>
    </aside>
  )
}
