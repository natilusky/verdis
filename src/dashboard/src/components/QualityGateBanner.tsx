import { useQuery } from "@tanstack/react-query";
import { fetchFindingsStats } from "@/api/client";
import { useUI } from "@/contexts/UIContext";

export function QualityGateBanner() {
  const { selectedProjectId } = useUI();
  const { data: stats } = useQuery({
    queryKey: ["findingsStats", selectedProjectId],
    queryFn: () => fetchFindingsStats(selectedProjectId!),
    enabled: !!selectedProjectId,
  });

  if (!stats) return null;

  const criticalCount = stats.by_severity["CRITICAL"] ?? 0;
  const highCount = stats.by_severity["HIGH"] ?? 0;
  const hasCritical = criticalCount > 0;
  const hasHigh = highCount > 0;

  const status = hasCritical ? "fail" : hasHigh ? "warning" : "pass";
  const config = {
    fail: {
      bg: "bg-red-50 border-red-200 dark:bg-red-950/30 dark:border-red-900",
      text: "text-red-800 dark:text-red-400",
      icon: "✗",
      label: "Quality Gate: FAIL",
    },
    warning: {
      bg: "bg-yellow-50 border-yellow-200 dark:bg-yellow-950/30 dark:border-yellow-900",
      text: "text-yellow-800 dark:text-yellow-400",
      icon: "⚠",
      label: "Quality Gate: WARNING",
    },
    pass: {
      bg: "bg-green-50 border-green-200 dark:bg-green-950/30 dark:border-green-900",
      text: "text-green-800 dark:text-green-400",
      icon: "✓",
      label: "Quality Gate: PASS",
    },
  }[status];

  return (
    <div
      className={`border-b transition-colors ${config.bg} px-4 py-2`}
      role="status"
      aria-label={config.label}
    >
      <div className="flex items-center gap-3">
        <span className={`text-lg ${config.text}`} aria-hidden="true">
          {config.icon}
        </span>
        <span className={`text-sm font-semibold ${config.text}`}>
          {config.label}
        </span>
        <div className="flex gap-4 text-xs text-verdis-text-secondary dark:text-verdis-dark-text-secondary">
          <span>Total: {stats.total_count}</span>
          {criticalCount > 0 && (
            <span className="font-medium text-severity-text-critical">
              Critical: {criticalCount}
            </span>
          )}
          {highCount > 0 && (
            <span className="font-medium text-severity-text-high">
              High: {highCount}
            </span>
          )}
          <span>
            Medium: {stats.by_severity["MEDIUM"] ?? 0}
          </span>
          <span>
            Low: {stats.by_severity["LOW"] ?? 0}
          </span>
          <span>
            Fixed: {stats.fixed_count}
          </span>
        </div>
      </div>
    </div>
  );
}
