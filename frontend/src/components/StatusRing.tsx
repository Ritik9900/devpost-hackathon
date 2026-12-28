/** A ring that fills by how much of the promise was kept. Always shown beside its word. */
import { statusTone, type RingStatus } from './status';

export function StatusRing({ status, size = 22 }: { status: RingStatus; size?: number }) {
  const tone = statusTone(status);
  const filled = { kept: 100, partial: 50, waiting: 0, broken: 0, neutral: 0 }[status];
  return (
    <span
      aria-hidden="true"
      style={{
        flex: 'none',
        width: size,
        height: size,
        borderRadius: '50%',
        border: `${Math.max(2, Math.round(size / 8))}px solid ${tone}`,
        background: `linear-gradient(90deg, ${tone} ${filled}%, #fff ${filled}%)`,
      }}
    />
  );
}
