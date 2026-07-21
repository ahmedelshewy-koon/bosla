import { useState } from 'react';

import { extractError } from '@/api/client';
import { downloadBlob, exportsApi } from '@/api/endpoints';
import { toast } from '@/components/common/Toast';
import { useFilterStore } from '@/stores/filters';

export function useExport() {
  const applied = useFilterStore((s) => s.applied);
  const [busy, setBusy] = useState(false);

  async function run(path: string, filename: string) {
    setBusy(true);
    try {
      const blob = await exportsApi.download(path, applied);
      downloadBlob(blob, filename);
      toast.success('تم إنشاء التقرير');
    } catch (err) {
      toast.error(extractError(err));
    } finally {
      setBusy(false);
    }
  }

  return { run, busy };
}
