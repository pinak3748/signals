/**
 * Zustand store for client-side state
 * Handles UI state, filters, and non-API state
 */

import { create } from 'zustand';
import type { Priority, SenderType } from '@/lib/api/types';

type LayoutMode = 'default' | 'focused';

interface AppState {
  // Filter state
  filters: {
    senderType?: SenderType;
    priority?: Priority;
    needsReply?: boolean;
    projectName?: string;
    tags?: string[];
    searchQuery?: string;
  };

  // UI state
  sidebarOpen: boolean;
  selectedSignalId?: string;
  selectedTaskId?: string;
  layoutMode: LayoutMode;

  // Actions
  setFilter: <K extends keyof AppState['filters']>(
    key: K,
    value: AppState['filters'][K]
  ) => void;
  clearFilters: () => void;
  setSidebarOpen: (open: boolean) => void;
  setSelectedSignalId: (id?: string) => void;
  setSelectedTaskId: (id?: string) => void;
  setLayoutMode: (mode: LayoutMode) => void;
  toggleLayoutMode: () => void;
}

const initialState = {
  filters: {},
  sidebarOpen: true,
  layoutMode: 'default' as LayoutMode,
};

export const useAppStore = create<AppState>((set) => ({
  ...initialState,

  setFilter: (key, value) =>
    set((state) => ({
      filters: {
        ...state.filters,
        [key]: value,
      },
    })),

  clearFilters: () =>
    set({
      filters: {},
    }),

  setSidebarOpen: (open) =>
    set({
      sidebarOpen: open,
    }),

  setSelectedSignalId: (id) =>
    set({
      selectedSignalId: id,
    }),

  setSelectedTaskId: (id) =>
    set({
      selectedTaskId: id,
    }),

  setLayoutMode: (mode) =>
    set({
      layoutMode: mode,
    }),

  toggleLayoutMode: () =>
    set((state) => ({
      layoutMode: state.layoutMode === 'default' ? 'focused' : 'default',
    })),
}));
