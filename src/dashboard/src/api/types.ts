/** API types matching the FastAPI Pydantic schemas. */

export type Severity = "CRITICAL" | "HIGH" | "MEDIUM" | "LOW" | "INFO";

export type Confidence = "Verified" | "Likely" | "Possible" | "Uncertain";

export type FindingState =
  | "NEW"
  | "REVIEWED"
  | "ACKNOWLEDGED"
  | "IN_PROGRESS"
  | "FIXED"
  | "VERIFIED"
  | "CLOSED"
  | "DISMISSED"
  | "FALSE_POSITIVE"
  | "WONT_FIX"
  | "SNOOZED";

export type TriageAction =
  | "ACKNOWLEDGED"
  | "DISMISSED"
  | "FALSE_POSITIVE"
  | "WONT_FIX"
  | "SNOOZED"
  | "NEW"; // reopen

export type SessionStatus = "IN_PROGRESS" | "COMPLETED" | "FAILED";

export interface FindingSummary {
  id: string;
  rule_id: string;
  severity: Severity;
  confidence: Confidence;
  title: string;
  file_path: string;
  line_start: number;
  line_end: number;
  agent_name: string;
  current_state: FindingState;
  created_at: string;
}

export interface EvidenceRecord {
  code_snippet: string;
  start_line: number;
  end_line: number;
  context_before: string;
  context_after: string;
}

export interface StateTransition {
  from_state: FindingState;
  to_state: FindingState;
  reason: string;
  transitioned_at: string;
}

export interface FindingDetail {
  id: string;
  rule_id: string;
  severity: Severity;
  confidence: Confidence;
  title: string;
  description: string;
  evidence: string;
  suggestion: string;
  agent_name: string;
  file_path: string;
  line_start: number;
  line_end: number;
  fingerprint: string;
  current_state: FindingState;
  created_at: string;
  updated_at: string;
  evidence_records: EvidenceRecord[];
  state_transitions: StateTransition[];
}

export interface Project {
  id: string;
  name: string;
  path: string;
  language: string;
  file_count: number;
  findings_count: number;
  updated_at: string;
}

export interface AnalysisSession {
  id: string;
  project_id: string;
  status: SessionStatus;
  started_at: string;
  completed_at: string | null;
  findings_count: number;
  error_message: string | null;
  duration_seconds: number;
}

export interface FindingsStats {
  total_count: number;
  by_severity: Record<string, number>;
  by_state: Record<string, number>;
  by_agent: Record<string, number>;
  fixed_count: number;
  closed_count: number;
}
