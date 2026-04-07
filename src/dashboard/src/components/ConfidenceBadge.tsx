import type { Confidence } from "@/api/types";
import { CONFIDENCE_CONFIG } from "@/lib/severity";

export function ConfidenceBadge({ confidence }: { confidence: Confidence }) {
  const config = CONFIDENCE_CONFIG[confidence];
  return (
    <span
      className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ${config.bg} ${config.color}`}
      aria-label={`Confidence: ${config.label}`}
    >
      {config.label}
    </span>
  );
}
