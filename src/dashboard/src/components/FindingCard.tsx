import type { FindingSummary } from "@/api/types";
import { SeverityBadge } from "@/components/SeverityBadge";
import { ConfidenceBadge } from "@/components/ConfidenceBadge";
import { useUI } from "@/contexts/UIContext";

interface Props {
  finding: FindingSummary;
  style?: React.CSSProperties;
}

export function FindingCard({ finding, style }: Props) {
  const { activeFindingId, setActiveFindingId, selectedFindingIds, toggleFindingSelection } = useUI();
  const isActive = activeFindingId === finding.id;
  const isSelected = selectedFindingIds.has(finding.id);

  return (
    <div
      style={style}
      className={`flex w-full border-b border-verdis-border transition-colors hover:bg-blue-50 dark:border-verdis-dark-border dark:hover:bg-verdis-dark-hover ${
        isActive ? "bg-blue-50 ring-1 ring-inset ring-verdis-primary dark:bg-blue-950" : ""
      }`}
    >
      {/* Bulk select checkbox */}
      <label className="flex items-center px-2">
        <input
          type="checkbox"
          checked={isSelected}
          onChange={() => toggleFindingSelection(finding.id)}
          className="h-3.5 w-3.5 rounded border-verdis-border text-verdis-primary accent-verdis-primary dark:border-verdis-dark-border"
          aria-label={`Select ${finding.title}`}
        />
      </label>
      <button
        onClick={() => setActiveFindingId(finding.id)}
        className="flex-1 px-2 py-3 text-left"
        aria-current={isActive ? "true" : undefined}
      >
      <div className="flex items-center gap-2">
        <SeverityBadge severity={finding.severity} />
        <ConfidenceBadge confidence={finding.confidence} />
        <span className="ml-auto text-xs text-verdis-text-muted dark:text-verdis-dark-text-muted">
          {finding.agent_name}
        </span>
      </div>
      <p className="mt-1 text-sm font-medium text-verdis-text line-clamp-1 dark:text-verdis-dark-text">
        {finding.title}
      </p>
      <p className="mt-0.5 text-xs text-verdis-text-secondary line-clamp-1 dark:text-verdis-dark-text-secondary">
        {finding.file_path}:{finding.line_start}
        {finding.line_end > finding.line_start && `-${finding.line_end}`}
      </p>
      <div className="mt-1 flex items-center gap-2">
        <span className="rounded bg-gray-100 px-1.5 py-0.5 text-xs text-verdis-text-secondary dark:bg-gray-800 dark:text-verdis-dark-text-secondary">
          {finding.current_state}
        </span>
        <span className="text-xs text-verdis-text-muted dark:text-verdis-dark-text-muted">{finding.rule_id}</span>
      </div>
      </button>
    </div>
  );
}
