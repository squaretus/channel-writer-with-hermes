/** Skeleton первой загрузки: размеры совпадают с контентом (без CLS). */
export function UsageSkeleton() {
  return (
    <div className="space-y-5" aria-hidden>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className="h-[104px] animate-pulse rounded-xl border border-border-subtle bg-bg-secondary" />
        ))}
      </div>
      <div className="grid gap-3 lg:grid-cols-3">
        <div className="h-[340px] animate-pulse rounded-xl border border-border-subtle bg-bg-secondary lg:col-span-2" />
        <div className="h-[340px] animate-pulse rounded-xl border border-border-subtle bg-bg-secondary" />
      </div>
      <div className="h-64 animate-pulse rounded-xl border border-border-subtle bg-bg-secondary" />
    </div>
  );
}
