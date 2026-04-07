import { useRef } from "react";
import { useQuery } from "@tanstack/react-query";
import { useVirtualizer } from "@tanstack/react-virtual";
import { fetchFindings } from "@/api/client";
import { useUI } from "@/contexts/UIContext";
import { FindingCard } from "@/components/FindingCard";
import { FindingsPanelSkeleton } from "@/components/Skeleton";

export function FindingsPanel() {
  const { selectedProjectId, filters } = useUI();
  const parentRef = useRef<HTMLDivElement>(null);

  // Include filters in query key so changes trigger refetch
  const { data: findings, isLoading, error } = useQuery({
    queryKey: [
      "findings",
      selectedProjectId,
      filters.severity,
      filters.state,
      filters.search,
    ],
    queryFn: () =>
      fetchFindings({
        project_id: selectedProjectId!,
        severity: filters.severity || undefined,
        state: filters.state || undefined,
        search: filters.search || undefined,
        limit: 500,
      }),
    enabled: !!selectedProjectId,
  });

  const virtualizer = useVirtualizer({
    count: findings?.length ?? 0,
    getScrollElement: () => parentRef.current,
    estimateSize: () => 100,
    overscan: 10,
  });

  if (!selectedProjectId) {
    return (
      <div className="flex h-full items-center justify-center p-4 text-sm text-verdis-text-muted dark:text-verdis-dark-text-muted">
        Select a project
      </div>
    );
  }

  if (isLoading) return <FindingsPanelSkeleton />;

  if (error) {
    return (
      <div className="p-4 text-sm text-red-600">
        Failed to load findings: {(error as Error).message}
      </div>
    );
  }

  if (!findings || findings.length === 0) {
    return (
      <div className="flex h-full items-center justify-center p-4 text-sm text-verdis-text-muted dark:text-verdis-dark-text-muted">
        No findings found
      </div>
    );
  }

  const virtualItems = virtualizer.getVirtualItems();

  return (
    <div
      ref={parentRef}
      className="h-full overflow-auto"
      role="list"
      aria-rowcount={findings.length}
      aria-label="Findings list"
    >
      <div
        style={{
          height: `${virtualizer.getTotalSize()}px`,
          width: "100%",
          position: "relative",
        }}
      >
        {virtualItems.map((virtualRow) => {
          const finding = findings[virtualRow.index];
          return (
            <div
              key={finding.id}
              role="listitem"
              aria-rowindex={virtualRow.index + 1}
              style={{
                position: "absolute",
                top: 0,
                left: 0,
                width: "100%",
                transform: `translateY(${virtualRow.start}px)`,
              }}
              ref={virtualizer.measureElement}
              data-index={virtualRow.index}
            >
              <FindingCard finding={finding} />
            </div>
          );
        })}
      </div>
      {/* Live region for count updates */}
      <div
        role="status"
        aria-live="polite"
        className="sr-only"
      >
        {findings.length} findings loaded
      </div>
    </div>
  );
}
