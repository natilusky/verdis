/** Reusable loading skeleton components. */

export function SkeletonLine({ className = "" }: { className?: string }) {
  return (
    <div
      className={`animate-pulse rounded bg-gray-200 dark:bg-gray-700 ${className}`}
      role="status"
      aria-label="Loading"
    />
  );
}

export function FindingCardSkeleton() {
  return (
    <div className="border-b border-verdis-border p-4 dark:border-verdis-dark-border">
      <div className="flex items-center gap-3">
        <SkeletonLine className="h-5 w-16" />
        <SkeletonLine className="h-5 flex-1" />
      </div>
      <SkeletonLine className="mt-2 h-4 w-3/4" />
      <SkeletonLine className="mt-1 h-3 w-1/2" />
    </div>
  );
}

export function FindingsPanelSkeleton() {
  return (
    <div>
      {Array.from({ length: 8 }, (_, i) => (
        <FindingCardSkeleton key={i} />
      ))}
    </div>
  );
}

export function DetailSkeleton() {
  return (
    <div className="p-6">
      <SkeletonLine className="mb-4 h-7 w-2/3" />
      <SkeletonLine className="mb-2 h-4 w-full" />
      <SkeletonLine className="mb-2 h-4 w-5/6" />
      <SkeletonLine className="mb-6 h-4 w-4/6" />
      <SkeletonLine className="h-48 w-full rounded-lg" />
    </div>
  );
}
