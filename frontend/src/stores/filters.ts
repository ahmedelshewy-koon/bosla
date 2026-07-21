import { create } from 'zustand';

import type { Filters } from '@/types';

// Draft vs applied (section 34): only applied filters drive dashboard queries.
interface FilterState {
  draft: Filters;
  applied: Filters;
  setDraft: (partial: Partial<Filters>) => void;
  apply: () => void;
  reset: () => void;
  removeFilter: (key: keyof Filters) => void;
}

const initial: Filters = { sales_status_scope: 'completed_only' };

export const useFilterStore = create<FilterState>((set, get) => ({
  draft: { ...initial },
  applied: { ...initial },

  setDraft: (partial) => set({ draft: { ...get().draft, ...partial } }),
  apply: () => set({ applied: { ...get().draft } }),
  reset: () => set({ draft: { ...initial }, applied: { ...initial } }),

  removeFilter: (key) => {
    const draft = { ...get().draft };
    const applied = { ...get().applied };
    delete draft[key];
    delete applied[key];
    set({ draft, applied });
  },
}));
