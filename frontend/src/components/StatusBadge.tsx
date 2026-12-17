import type { DigestSummary } from '../lib/api'

export function StatusBadge({ status, emailed }: { status: DigestSummary['status']; emailed: boolean }) {
  const styles: Record<DigestSummary['status'], string> = {
    pending: 'bg-blaze/40 text-ink',
    running: 'bg-blaze text-ink',
    complete: 'bg-sign/10 text-sign-deep',
    failed: 'bg-alert/10 text-alert',
  }
  const label =
    status === 'complete' ? (emailed ? 'Emailed' : 'Preview') : status === 'failed' ? 'Failed' : 'Running'
  return <span className={`rounded px-2 py-0.5 text-xs font-bold ${styles[status]}`}>{label}</span>
}
