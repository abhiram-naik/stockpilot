export type NoticeState = { kind: 'ok' | 'error'; text: string } | null

export function Notice({ notice, onClose }: { notice: NoticeState; onClose: () => void }) {
  if (!notice) return null
  return (
    <div className={`notice ${notice.kind}`} role={notice.kind === 'error' ? 'alert' : 'status'}>
      <span>{notice.text}</span>
      <button className="link" onClick={onClose} aria-label="Dismiss">×</button>
    </div>
  )
}
