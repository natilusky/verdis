/**
 * API client for the Verdis dashboard backend.
 *
 * All requests include the X-Session-Token header.
 * The token is injected via pywebview JS bridge or read from
 * a meta tag in dev mode.
 */

import type {
  AnalysisSession,
  FindingDetail,
  FindingSummary,
  FindingsStats,
  Project,
} from "./types";

// Cached token — resolved once from pywebview bridge (async) or sync fallbacks.
let _cachedToken: string | null = null;

async function resolveSessionToken(): Promise<string> {
  if (_cachedToken !== null) return _cachedToken;

  // Try pywebview JS bridge (returns Promise in pywebview >= 4.x)
  const bridge = (window as unknown as Record<string, unknown>).pywebview;
  if (bridge && typeof (bridge as Record<string, unknown>).api === "object") {
    const api = (bridge as { api: { get_token?: () => string | Promise<string> } }).api;
    if (typeof api.get_token === "function") {
      const result = api.get_token();
      _cachedToken = result instanceof Promise ? await result : result;
      return _cachedToken;
    }
  }
  // Fallback: meta tag (dev mode)
  const meta = document.querySelector('meta[name="session-token"]');
  if (meta) {
    _cachedToken = meta.getAttribute("content") ?? "";
    return _cachedToken;
  }
  // Fallback: localStorage (dev convenience)
  _cachedToken = localStorage.getItem("verdis-session-token") ?? "";
  return _cachedToken;
}

function getSessionTokenSync(): string {
  return _cachedToken ?? localStorage.getItem("verdis-session-token") ?? "";
}

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const token = await resolveSessionToken();
  const res = await fetch(path, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      "X-Session-Token": token,
      ...init?.headers,
    },
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(body.detail ?? `API error: ${res.status}`);
  }
  return res.json() as Promise<T>;
}

// -- Projects --

export function fetchProjects(): Promise<Project[]> {
  return apiFetch("/api/projects");
}

// -- Findings --

export interface FindingsParams {
  project_id: string;
  severity?: string;
  state?: string;
  agent_name?: string;
  search?: string;
  limit?: number;
  offset?: number;
}

export function fetchFindings(params: FindingsParams): Promise<FindingSummary[]> {
  const sp = new URLSearchParams();
  sp.set("project_id", params.project_id);
  if (params.severity) sp.set("severity", params.severity);
  if (params.state) sp.set("state", params.state);
  if (params.agent_name) sp.set("agent_name", params.agent_name);
  if (params.search) sp.set("search", params.search);
  if (params.limit) sp.set("limit", String(params.limit));
  if (params.offset) sp.set("offset", String(params.offset));
  return apiFetch(`/api/findings?${sp}`);
}

export function fetchFinding(id: string): Promise<FindingDetail> {
  return apiFetch(`/api/findings/${id}`);
}

export function fetchFindingHistory(id: string): Promise<FindingDetail["state_transitions"]> {
  return apiFetch(`/api/findings/${id}/history`);
}

export function fetchFindingsStats(projectId: string): Promise<FindingsStats> {
  return apiFetch(`/api/findings/stats/${projectId}`);
}

export function updateFindingState(
  findingId: string,
  state: string,
  reason = "",
): Promise<{ status: string }> {
  return apiFetch(`/api/findings/${findingId}/state`, {
    method: "PATCH",
    body: JSON.stringify({ state, reason }),
  });
}

export function bulkTriage(
  findingIds: string[],
  state: string,
  reason = "",
): Promise<{ updated: number; errors: Array<{ finding_id: string; error: string }> }> {
  return apiFetch("/api/findings/bulk-triage", {
    method: "POST",
    body: JSON.stringify({ finding_ids: findingIds, state, reason }),
  });
}

// -- Sessions --

export function fetchSessions(projectId: string, limit = 10): Promise<AnalysisSession[]> {
  return apiFetch(`/api/sessions?project_id=${projectId}&limit=${limit}`);
}

export function fetchRun(runId: string): Promise<AnalysisSession> {
  return apiFetch(`/api/runs/${runId}`);
}

// -- Analysis --

export function triggerAnalysis(
  projectPath: string,
  agents = ["cto", "secops", "qa"],
): Promise<{ run_id: string }> {
  return apiFetch("/api/analyze", {
    method: "POST",
    body: JSON.stringify({ project_path: projectPath, agents }),
  });
}

// -- SSE --

export function createFindingsStream(
  runId: string,
  onFinding: (finding: Record<string, unknown>) => void,
  onComplete: (status: string) => void,
  onError: (error: string) => void,
): () => void {
  // EventSource can't send custom headers — pass token as query param.
  const token = getSessionTokenSync();
  const es = new EventSource(
    `/api/stream/findings?run_id=${runId}&token=${encodeURIComponent(token)}`,
  );

  es.addEventListener("finding", (e) => {
    onFinding(JSON.parse(e.data));
  });

  es.addEventListener("complete", (e) => {
    const data = JSON.parse(e.data);
    onComplete(data.status);
    es.close();
  });

  es.addEventListener("error", () => {
    if (es.readyState === EventSource.CLOSED) return;
    onError("SSE connection error");
    es.close();
  });

  // Return cleanup function
  return () => es.close();
}
