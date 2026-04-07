/** Severity and confidence display helpers. */

import type { Confidence, Severity } from "@/api/types";

export const SEVERITY_CONFIG: Record<
  Severity,
  { color: string; bg: string; icon: string; label: string }
> = {
  CRITICAL: { color: "text-white", bg: "bg-severity-critical", icon: "⊗", label: "Critical" },
  HIGH: { color: "text-white", bg: "bg-severity-high", icon: "△", label: "High" },
  MEDIUM: { color: "text-white", bg: "bg-severity-medium", icon: "◇", label: "Medium" },
  LOW: { color: "text-white", bg: "bg-severity-low", icon: "ⓘ", label: "Low" },
  INFO: { color: "text-white", bg: "bg-severity-info", icon: "·", label: "Info" },
};

export const CONFIDENCE_CONFIG: Record<
  Confidence,
  { color: string; bg: string; label: string }
> = {
  Verified: { color: "text-confidence-verified", bg: "bg-green-50 dark:bg-green-950/40", label: "Verified" },
  Likely: { color: "text-confidence-likely", bg: "bg-yellow-50 dark:bg-yellow-950/40", label: "Likely" },
  Possible: { color: "text-confidence-possible", bg: "bg-orange-50 dark:bg-orange-950/40", label: "Possible" },
  Uncertain: { color: "text-confidence-uncertain", bg: "bg-gray-50 dark:bg-gray-800", label: "Uncertain" },
};
