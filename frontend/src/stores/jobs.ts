import { create } from 'zustand';

import { downloadBlob, jobsApi, type JobRow } from '@/api/endpoints';

/**
 * Tracks background export/import jobs and polls them to completion.
 *
 * Only non-sensitive job *ids* are persisted (localStorage) so a page reload
 * restores the in-flight/finished jobs the user was watching — no tokens or
 * personal data are stored. Auth remains memory-only (see stores/auth).
 */
const STORAGE_KEY = 'bosla-jobs';
const TERMINAL = new Set(['completed', 'failed', 'cancelled']);

interface JobsState {
  jobs: Record<string, JobRow>;
  track: (job: JobRow) => void;
  restore: () => void;
  download: (id: string) => Promise<void>;
  retry: (id: string) => Promise<void>;
  cancel: (id: string) => Promise<void>;
  dismiss: (id: string) => void;
}

let pollTimer: ReturnType<typeof setInterval> | null = null;

function persist(ids: string[]) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(ids));
  } catch {
    /* storage may be unavailable — polling still works this session */
  }
}

export const useJobsStore = create<JobsState>()((set, get) => {
  function ensurePolling() {
    if (pollTimer) return;
    pollTimer = setInterval(async () => {
      const active = Object.values(get().jobs).filter((j) => !TERMINAL.has(j.status));
      if (!active.length) {
        if (pollTimer) clearInterval(pollTimer);
        pollTimer = null;
        return;
      }
      await Promise.all(
        active.map(async (j) => {
          try {
            const fresh = await jobsApi.get(j.id);
            set((s) => ({ jobs: { ...s.jobs, [fresh.id]: fresh } }));
          } catch {
            /* transient error — try again next tick */
          }
        }),
      );
    }, 1500);
  }

  return {
    jobs: {},

    track: (job) => {
      set((s) => ({ jobs: { ...s.jobs, [job.id]: job } }));
      persist(Object.keys(get().jobs));
      ensurePolling();
    },

    restore: () => {
      let ids: string[] = [];
      try {
        ids = JSON.parse(localStorage.getItem(STORAGE_KEY) || '[]');
      } catch {
        ids = [];
      }
      if (!ids.length) return;
      void Promise.all(
        ids.map(async (id) => {
          try {
            const job = await jobsApi.get(id);
            set((s) => ({ jobs: { ...s.jobs, [job.id]: job } }));
          } catch {
            /* job expired/removed — drop it silently */
          }
        }),
      ).then(() => {
        persist(Object.keys(get().jobs));
        ensurePolling();
      });
    },

    download: async (id) => {
      const job = get().jobs[id];
      const blob = await jobsApi.download(id);
      downloadBlob(blob, job?.output?.filename || 'export');
    },

    retry: async (id) => {
      const fresh = await jobsApi.retry(id);
      get().track(fresh);
    },

    cancel: async (id) => {
      const fresh = await jobsApi.cancel(id);
      set((s) => ({ jobs: { ...s.jobs, [fresh.id]: fresh } }));
    },

    dismiss: (id) => {
      set((s) => {
        const next = { ...s.jobs };
        delete next[id];
        return { jobs: next };
      });
      persist(Object.keys(get().jobs));
    },
  };
});
