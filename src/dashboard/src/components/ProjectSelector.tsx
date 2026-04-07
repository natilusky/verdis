import { useQuery } from "@tanstack/react-query";
import { fetchProjects } from "@/api/client";
import { useUI } from "@/contexts/UIContext";
import { useEffect } from "react";

export function ProjectSelector() {
  const { selectedProjectId, setSelectedProjectId } = useUI();
  const { data: projects, isLoading } = useQuery({
    queryKey: ["projects"],
    queryFn: fetchProjects,
  });

  // Auto-select first project if none selected
  useEffect(() => {
    if (!selectedProjectId && projects && projects.length > 0) {
      setSelectedProjectId(projects[0].id);
    }
  }, [projects, selectedProjectId, setSelectedProjectId]);

  if (isLoading) {
    return (
      <div className="h-9 w-48 animate-pulse rounded bg-gray-200 dark:bg-gray-700" />
    );
  }

  if (!projects || projects.length === 0) {
    return (
      <span className="text-sm text-verdis-text-secondary dark:text-verdis-dark-text-secondary">
        No projects — run <code>verdis review</code> first
      </span>
    );
  }

  return (
    <select
      value={selectedProjectId ?? ""}
      onChange={(e) => setSelectedProjectId(e.target.value || null)}
      className="rounded-md border border-verdis-border bg-verdis-surface px-3 py-1.5 text-sm text-verdis-text focus:border-verdis-primary focus:outline-none focus:ring-1 focus:ring-verdis-primary dark:border-verdis-dark-border dark:bg-verdis-dark-bg dark:text-verdis-dark-text"
      aria-label="Select project"
    >
      {projects.map((p) => (
        <option key={p.id} value={p.id}>
          {p.name} ({p.findings_count} findings)
        </option>
      ))}
    </select>
  );
}
