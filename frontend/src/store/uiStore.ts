import { create } from 'zustand'

type DateRange = '7d' | '30d' | '90d' | '180d' | '365d' | 'all'

interface UIStore {
  dateRange: DateRange
  setDateRange: (range: DateRange) => void
  intradayDate: string | null
  setIntradayDate: (date: string | null) => void
  sidebarCollapsed: boolean
  toggleSidebar: () => void
  sidebarOpen: boolean
  toggleSidebarMobile: () => void
}

export const useUIStore = create<UIStore>((set) => ({
  dateRange: '30d',
  setDateRange: (range) => set({ dateRange: range }),
  intradayDate: null,
  setIntradayDate: (date) => set({ intradayDate: date }),
  sidebarCollapsed: false,
  toggleSidebar: () => set((s) => ({ sidebarCollapsed: !s.sidebarCollapsed })),
  sidebarOpen: false,
  toggleSidebarMobile: () => set((s) => ({ sidebarOpen: !s.sidebarOpen })),
}))
