import { useQuery } from "@tanstack/react-query";
import { fetchFinding } from "@/api/client";
import { SeverityBadge } from "@/components/SeverityBadge";
import { ConfidenceBadge } from "@/components/ConfidenceBadge";
import { TriageActions } from "@/components/TriageActions";
import { CodeBlock } from "@/components/CodeBlock";
import { DetailSkeleton } from "@/components/Skeleton";

interface Props {
  findingId: string;
}

export function FindingDetail({ findingId }: Props) {
  const { data: finding, isLoading, error } = useQuery({
    queryKey: ["finding", findingId],
    queryFn: () => fetchFinding(findingId),
  });

  if (isLoading) return <DetailSkeleton />;
  if (error) {
    return (
      <div className="p-6 text-red-600">
        Failed to load finding: {(error as Error).message}
      </div>
    );
  }
  if (!finding) return null;

  return (
    <div className="p-6">
      {/* Header */}
      <div className="mb-4">
        <div className="flex items-center gap-2">
          <SeverityBadge severity={finding.severity} />
          <ConfidenceBadge confidence={finding.confidence} />
          <span className="rounded bg-gray-100 px-2 py-0.5 text-xs text-gray-600">
            {finding.current_state}
          </span>
        </div>
        <h2 className="mt-2 text-xl font-semibold text-gray-900">
          {finding.title}
        </h2>
        <p className="mt-1 text-sm text-gray-500">
          {finding.file_path}:{finding.line_start}
          {finding.line_end > finding.line_start && `-${finding.line_end}`}
          <span className="mx-2">·</span>
          {finding.rule_id}
          <span className="mx-2">·</span>
          {finding.agent_name}
        </p>
      </div>

      {/* Triage actions */}
      <TriageActions findingId={findingId} currentState={finding.current_state} />

      {/* Description */}
      <section className="mt-6">
        <h3 className="mb-2 text-sm font-semibold text-gray-700">Description</h3>
        <p className="text-sm text-gray-600 whitespace-pre-wrap">{finding.description}</p>
      </section>

      {/* Suggestion */}
      {finding.suggestion && (
        <section className="mt-4">
          <h3 className="mb-2 text-sm font-semibold text-gray-700">Suggestion</h3>
          <p className="text-sm text-gray-600 whitespace-pre-wrap">{finding.suggestion}</p>
        </section>
      )}

      {/* Evidence code blocks */}
      {finding.evidence && (
        <section className="mt-4">
          <h3 className="mb-2 text-sm font-semibold text-gray-700">Evidence</h3>
          <CodeBlock
            code={finding.evidence}
            lang={detectLang(finding.file_path)}
            startLine={finding.line_start}
          />
        </section>
      )}

      {/* Additional evidence records */}
      {finding.evidence_records.length > 0 && (
        <section className="mt-4">
          <h3 className="mb-2 text-sm font-semibold text-gray-700">
            Code Snippets ({finding.evidence_records.length})
          </h3>
          {finding.evidence_records.map((ev, i) => (
            <div key={i} className="mb-3">
              <CodeBlock
                code={ev.code_snippet}
                lang={detectLang(finding.file_path)}
                startLine={ev.start_line}
              />
            </div>
          ))}
        </section>
      )}

      {/* State history */}
      {finding.state_transitions.length > 0 && (
        <section className="mt-6">
          <h3 className="mb-2 text-sm font-semibold text-gray-700">History</h3>
          <div className="space-y-2">
            {finding.state_transitions.map((t, i) => (
              <div
                key={i}
                className="flex items-center gap-2 text-xs text-gray-500"
              >
                <span className="rounded bg-gray-100 px-1.5 py-0.5">
                  {t.from_state}
                </span>
                <span>→</span>
                <span className="rounded bg-gray-100 px-1.5 py-0.5">
                  {t.to_state}
                </span>
                {t.reason && (
                  <span className="italic text-gray-400">"{t.reason}"</span>
                )}
                <span className="ml-auto">
                  {new Date(t.transitioned_at).toLocaleString()}
                </span>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}

function detectLang(filePath: string): string {
  const ext = filePath.split(".").pop()?.toLowerCase() ?? "";
  const map: Record<string, string> = {
    py: "python",
    ts: "typescript",
    tsx: "tsx",
    js: "javascript",
    jsx: "jsx",
    rs: "rust",
    go: "go",
    java: "java",
    rb: "ruby",
    sql: "sql",
    sh: "bash",
    yml: "yaml",
    yaml: "yaml",
    json: "json",
    toml: "toml",
    md: "markdown",
  };
  return map[ext] ?? "text";
}
