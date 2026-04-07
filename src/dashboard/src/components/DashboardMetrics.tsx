import { useQuery } from "@tanstack/react-query";
import { fetchFindingsStats, fetchSessions } from "@/api/client";
import { useUI } from "@/contexts/UIContext";
import {
  AreaChart,
  Area,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { FindingsStats } from "@/api/types";

function KpiCard({
  title,
  value,
  subtitle,
  colorClass,
}: {
  title: string;
  value: string | number;
  subtitle?: string;
  colorClass?: string;
}) {
  return (
    <div className="rounded-lg border border-verdis-border bg-verdis-surface p-4 transition-colors dark:border-verdis-dark-border dark:bg-verdis-dark-surface">
      <p className="text-xs font-medium text-verdis-text-secondary dark:text-verdis-dark-text-secondary">
        {title}
      </p>
      <p className={`mt-1 text-2xl font-semibold ${colorClass ?? "text-verdis-text dark:text-verdis-dark-text"}`}>
        {value}
      </p>
      {subtitle && (
        <p className="mt-0.5 text-xs text-verdis-text-muted dark:text-verdis-dark-text-muted">
          {subtitle}
        </p>
      )}
    </div>
  );
}

function SeverityBreakdown({ stats }: { stats: FindingsStats }) {
  const severities = [
    { key: "CRITICAL", label: "Critical", color: "#ef4444" },
    { key: "HIGH", label: "High", color: "#f97316" },
    { key: "MEDIUM", label: "Medium", color: "#a16207" },
    { key: "LOW", label: "Low", color: "#3b82f6" },
    { key: "INFO", label: "Info", color: "#6b7280" },
  ];

  const total = stats.total_count || 1; // avoid division by zero

  return (
    <div className="rounded-lg border border-verdis-border bg-verdis-surface p-4 transition-colors dark:border-verdis-dark-border dark:bg-verdis-dark-surface">
      <p className="mb-3 text-xs font-medium text-verdis-text-secondary dark:text-verdis-dark-text-secondary">
        Severity Distribution
      </p>
      {/* Stacked bar */}
      <div className="mb-3 flex h-2.5 overflow-hidden rounded-full bg-gray-100 dark:bg-gray-800">
        {severities.map((s) => {
          const count = stats.by_severity[s.key] ?? 0;
          if (count === 0) return null;
          return (
            <div
              key={s.key}
              style={{ width: `${(count / total) * 100}%`, backgroundColor: s.color }}
              title={`${s.label}: ${count}`}
            />
          );
        })}
      </div>
      {/* Legend */}
      <div className="flex flex-wrap gap-x-4 gap-y-1">
        {severities.map((s) => {
          const count = stats.by_severity[s.key] ?? 0;
          if (count === 0) return null;
          return (
            <div key={s.key} className="flex items-center gap-1.5 text-xs">
              <span
                className="inline-block h-2 w-2 rounded-full"
                style={{ backgroundColor: s.color }}
              />
              <span className="text-verdis-text-secondary dark:text-verdis-dark-text-secondary">
                {s.label}
              </span>
              <span className="font-medium text-verdis-text dark:text-verdis-dark-text">
                {count}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

function AgentBreakdown({ stats }: { stats: FindingsStats }) {
  const agents = Object.entries(stats.by_agent).sort(([, a], [, b]) => b - a);
  if (agents.length === 0) return null;

  return (
    <div className="rounded-lg border border-verdis-border bg-verdis-surface p-4 transition-colors dark:border-verdis-dark-border dark:bg-verdis-dark-surface">
      <p className="mb-3 text-xs font-medium text-verdis-text-secondary dark:text-verdis-dark-text-secondary">
        Findings by Agent
      </p>
      <div className="space-y-2">
        {agents.map(([agent, count]) => (
          <div key={agent} className="flex items-center gap-2">
            <span className="w-16 text-xs font-medium text-verdis-text dark:text-verdis-dark-text truncate">
              {agent}
            </span>
            <div className="flex-1">
              <div className="h-2 overflow-hidden rounded-full bg-gray-100 dark:bg-gray-800">
                <div
                  className="h-full rounded-full bg-verdis-primary"
                  style={{
                    width: `${(count / Math.max(...agents.map(([, c]) => c))) * 100}%`,
                  }}
                />
              </div>
            </div>
            <span className="w-8 text-right text-xs font-medium text-verdis-text dark:text-verdis-dark-text">
              {count}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

function FindingsSparkline({ projectId }: { projectId: string }) {
  const { data: sessions } = useQuery({
    queryKey: ["sessions", projectId],
    queryFn: () => fetchSessions(projectId, 20),
    enabled: !!projectId,
  });

  if (!sessions || sessions.length < 2) return null;

  const chartData = sessions
    .filter((s) => s.status === "COMPLETED")
    .reverse()
    .map((s) => ({
      date: new Date(s.started_at).toLocaleDateString("en-US", {
        month: "short",
        day: "numeric",
      }),
      findings: s.findings_count,
    }));

  if (chartData.length < 2) return null;

  return (
    <div className="rounded-lg border border-verdis-border bg-verdis-surface p-4 transition-colors dark:border-verdis-dark-border dark:bg-verdis-dark-surface">
      <p className="mb-2 text-xs font-medium text-verdis-text-secondary dark:text-verdis-dark-text-secondary">
        Findings Trend
      </p>
      <ResponsiveContainer width="100%" height={120}>
        <AreaChart data={chartData}>
          <defs>
            <linearGradient id="findingsGradient" x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor="#2563eb" stopOpacity={0.3} />
              <stop offset="95%" stopColor="#2563eb" stopOpacity={0} />
            </linearGradient>
          </defs>
          <XAxis
            dataKey="date"
            tick={{ fontSize: 10, fill: "currentColor" }}
            tickLine={false}
            axisLine={false}
            className="text-verdis-text-muted dark:text-verdis-dark-text-muted"
          />
          <YAxis
            tick={{ fontSize: 10, fill: "currentColor" }}
            tickLine={false}
            axisLine={false}
            width={30}
            className="text-verdis-text-muted dark:text-verdis-dark-text-muted"
          />
          <Tooltip
            contentStyle={{
              backgroundColor: "var(--color-verdis-surface, #fff)",
              borderColor: "var(--color-verdis-border, #e2e8f0)",
              borderRadius: "0.5rem",
              fontSize: "0.75rem",
            }}
          />
          <Area
            type="monotone"
            dataKey="findings"
            stroke="#2563eb"
            fill="url(#findingsGradient)"
            strokeWidth={2}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}

export function DashboardMetrics() {
  const { selectedProjectId } = useUI();
  const { data: stats } = useQuery({
    queryKey: ["findingsStats", selectedProjectId],
    queryFn: () => fetchFindingsStats(selectedProjectId!),
    enabled: !!selectedProjectId,
  });

  if (!stats || !selectedProjectId) return null;

  const openCount =
    stats.total_count - stats.fixed_count - stats.closed_count;

  return (
    <div className="border-b border-verdis-border bg-verdis-bg p-4 transition-colors dark:border-verdis-dark-border dark:bg-verdis-dark-bg">
      {/* KPI row */}
      <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard title="Total Findings" value={stats.total_count} />
        <KpiCard
          title="Open"
          value={openCount}
          subtitle={`${stats.fixed_count} fixed, ${stats.closed_count} closed`}
        />
        <KpiCard
          title="Critical"
          value={stats.by_severity["CRITICAL"] ?? 0}
          colorClass="text-severity-critical dark:text-severity-text-critical"
        />
        <KpiCard
          title="High"
          value={stats.by_severity["HIGH"] ?? 0}
          colorClass="text-severity-high dark:text-severity-text-high"
        />
      </div>
      {/* Charts row */}
      <div className="grid grid-cols-1 gap-3 lg:grid-cols-3">
        <SeverityBreakdown stats={stats} />
        <AgentBreakdown stats={stats} />
        <FindingsSparkline projectId={selectedProjectId} />
      </div>
    </div>
  );
}
