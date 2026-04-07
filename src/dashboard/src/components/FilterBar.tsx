import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useUI } from "@/contexts/UIContext";

const SEVERITIES = ["", "CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"] as const;
const STATES = [
  "",
  "NEW",
  "ACKNOWLEDGED",
  "DISMISSED",
  "FALSE_POSITIVE",
  "WONT_FIX",
  "IN_PROGRESS",
  "FIXED",
  "CLOSED",
] as const;

export function FilterBar() {
  const { selectedProjectId } = useUI();
  const queryClient = useQueryClient();
  const [severity, setSeverity] = useState("");
  const [state, setState] = useState("");
  const [search, setSearch] = useState("");

  // Apply filters reactively when filter state changes
  useEffect(() => {
    if (!selectedProjectId) return;
    queryClient.invalidateQueries({ queryKey: ["findings", selectedProjectId] });
  }, [severity, state, selectedProjectId, queryClient]);

  return (
    <div className="border-b border-verdis-border bg-white p-3">
      <div className="flex flex-wrap gap-2">
        <select
          value={severity}
          onChange={(e) => setSeverity(e.target.value)}
          className="rounded border border-verdis-border px-2 py-1 text-xs focus:border-verdis-primary focus:outline-none"
          aria-label="Filter by severity"
        >
          <option value="">All severities</option>
          {SEVERITIES.filter(Boolean).map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>

        <select
          value={state}
          onChange={(e) => setState(e.target.value)}
          className="rounded border border-verdis-border px-2 py-1 text-xs focus:border-verdis-primary focus:outline-none"
          aria-label="Filter by state"
        >
          <option value="">All states</option>
          {STATES.filter(Boolean).map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>

        <input
          type="search"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && selectedProjectId) {
              queryClient.invalidateQueries({
                queryKey: ["findings", selectedProjectId],
              });
            }
          }}
          placeholder="Search file path..."
          className="flex-1 rounded border border-verdis-border px-2 py-1 text-xs placeholder:text-gray-400 focus:border-verdis-primary focus:outline-none"
          aria-label="Search findings by file path"
        />
      </div>
    </div>
  );
}
