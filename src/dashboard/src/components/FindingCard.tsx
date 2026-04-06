import type { FindingSummary } from "@/api/types";
import { SeverityBadge } from "@/components/SeverityBadge";
import { ConfidenceBadge } from "@/components/ConfidenceBadge";
import { useUI } from "@/contexts/UIContext";

interface Props {
  finding: FindingSummary;
  style?: React.CSSProperties;
}

export function FindingCard({ finding, style }: Props) {
  const { activeFindingId, setActiveFindingId } = useUI();
  const isActive = activeFindingId === finding.id;

  return (
    <button
      style={style}
      onClick={() => setActiveFindingId(finding.id)}
      className={`w-full border-b border-verdis-border px-4 py-3 text-left transition-colors hover:bg-blue-50 ${
        isActive ? "bg-blue-50 ring-1 ring-inset ring-verdis-primary" : ""
      }`}
      aria-current={isActive ? "true" : undefined}
    >
      <div className="flex items-center gap-2">
        <SeverityBadge severity={finding.severity} />
        <ConfidenceBadge confidence={finding.confidence} />
        <span className="ml-auto text-xs text-gray-400">
          {finding.agent_name}
        </span>
      </div>
      <p className="mt-1 text-sm font-medium text-gray-900 line-clamp-1">
        {finding.title}
      </p>
      <p className="mt-0.5 text-xs text-gray-500 line-clamp-1">
        {finding.file_path}:{finding.line_start}
        {finding.line_end > finding.line_start && `-${finding.line_end}`}
      </p>
      <div className="mt-1 flex items-center gap-2">
        <span className="rounded bg-gray-100 px-1.5 py-0.5 text-xs text-gray-600">
          {finding.current_state}
        </span>
        <span className="text-xs text-gray-400">{finding.rule_id}</span>
      </div>
    </button>
  );
}
