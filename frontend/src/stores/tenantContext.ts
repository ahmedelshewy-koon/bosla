import { create } from 'zustand';

import type { User } from '@/types';

const STORAGE_KEY = 'bosla-store-selections';

function loadSelections(): Record<number, TenantSelection> {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY) ?? '{}') as Record<number, TenantSelection>;
  } catch {
    return {};
  }
}

function saveSelections(selections: Record<number, TenantSelection>) {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(selections));
}

export interface TenantSelection {
  organizationId: number;
  storeId: number;
}

interface TenantContextState {
  selectionsByUser: Record<number, TenantSelection>;
  select: (userId: number, selection: TenantSelection) => void;
  ensureDefault: (user: User) => TenantSelection | null;
  clearUser: (userId: number) => void;
}

function defaultSelection(user: User): TenantSelection | null {
  for (const organization of user.organizations ?? []) {
    const store = organization.stores?.find((candidate) => candidate.is_active);
    if (organization.is_active && store) {
      return { organizationId: organization.id, storeId: store.id };
    }
  }
  return null;
}

export const useTenantContextStore = create<TenantContextState>()((set, get) => ({
  selectionsByUser: loadSelections(),
  select: (userId, selection) =>
    set((state) => {
      const selectionsByUser = { ...state.selectionsByUser, [userId]: selection };
      saveSelections(selectionsByUser);
      return { selectionsByUser };
    }),
  ensureDefault: (user) => {
    const existing = get().selectionsByUser[user.id];
    const allowed = (user.organizations ?? []).some(
      (organization) =>
        organization.id === existing?.organizationId
        && organization.is_active
        && organization.stores?.some(
          (store) => store.id === existing.storeId && store.is_active,
        ),
    );
    if (allowed) return existing;
    const selection = defaultSelection(user);
    if (selection) get().select(user.id, selection);
    return selection;
  },
  clearUser: (userId) =>
    set((state) => {
      const next = { ...state.selectionsByUser };
      delete next[userId];
      saveSelections(next);
      return { selectionsByUser: next };
    }),
}));

export function selectedTenantFor(user: User | null): TenantSelection | null {
  if (!user) return null;
  return useTenantContextStore.getState().ensureDefault(user);
}
