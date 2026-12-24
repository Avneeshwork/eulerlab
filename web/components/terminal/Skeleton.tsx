/** The shape of a page while its code or its figures arrive, so nothing jumps. */
export function Skeleton({ label = 'Loading' }: { label?: string }) {
  return (
    <div className="tskel" role="status" aria-label={label}>
      <i style={{ height: 88 }} />
      <i style={{ height: 320 }} />
      <i style={{ height: 220 }} />
    </div>
  );
}
