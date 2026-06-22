import { create } from 'zustand'
import type { OverviewStats, InspectionBatch, Turbine } from '../types'

interface AppState {
  stats: OverviewStats | null
  selectedBatch: InspectionBatch | null
  selectedTurbine: Turbine | null
  loading: Record<string, boolean>
  setStats: (s: OverviewStats | null) => void
  setSelectedBatch: (b: InspectionBatch | null) => void
  setSelectedTurbine: (t: Turbine | null) => void
  setLoading: (key: string, v: boolean) => void
}

export const useAppStore = create<AppState>((set) => ({
  stats: null,
  selectedBatch: null,
  selectedTurbine: null,
  loading: {},
  setStats: (s) => set({ stats: s }),
  setSelectedBatch: (b) => set({ selectedBatch: b }),
  setSelectedTurbine: (t) => set({ selectedTurbine: t }),
  setLoading: (key, v) => set((state) => ({ loading: { ...state.loading, [key]: v } })),
}))
