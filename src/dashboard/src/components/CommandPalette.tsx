import { useState, useEffect } from "react";
import { Command } from "cmdk";
import { useQuery } from "@tanstack/react-query";
import { fetchFindings } from "@/api/client";
import { useUI } from "@/contexts/UIContext";
import { useTheme } from "@/contexts/ThemeContext";
import { SEVERITY_CONFIG } from "@/lib/severity";
import type { Severity } from "@/api/types";

export function CommandPalette() {
  const [open, setOpen] = useState(false);
  const {
    selectedProjectId,
    setActiveFindingId,
    filters,
    setFilters,
    sidebarOpen,
    setSidebarOpen,
  } = useUI();
  const { setPreference } = useTheme();

  // Toggle with Cmd+K / Ctrl+K
  useEffect(() => {
    const down = (e: KeyboardEvent) => {
      if (e.key === "k" && (e.metaKey || e.ctrlKey)) {
        e.preventDefault();
        setOpen((o) => !o);
      }
    };
    document.addEventListener("keydown", down);
    return () => document.removeEventListener("keydown", down);
  }, []);

  // Search findings when palette is open
  const [search, setSearch] = useState("");
  const { data: findings, isLoading } = useQuery({
    queryKey: ["commandSearch", selectedProjectId, search],
    queryFn: () =>
      fetchFindings({
        project_id: selectedProjectId!,
        search: search || undefined,
        limit: 10,
      }),
    enabled: open && !!selectedProjectId && search.length > 0,
  });

  const selectFinding = (id: string) => {
    setActiveFindingId(id);
    setOpen(false);
  };

  return (
    <Command.Dialog
      open={open}
      onOpenChange={setOpen}
      label="Command palette"
      className="fixed inset-0 z-50"
      overlayClassName="fixed inset-0 bg-black/50"
      contentClassName="fixed left-1/2 top-[20%] w-full max-w-lg -translate-x-1/2 rounded-xl border border-verdis-border bg-verdis-surface shadow-2xl dark:border-verdis-dark-border dark:bg-verdis-dark-surface"
    >
      <Command.Input
        value={search}
        onValueChange={setSearch}
        placeholder="Type a command or search findings..."
        className="w-full border-b border-verdis-border bg-transparent px-4 py-3 text-sm text-verdis-text outline-none placeholder:text-verdis-text-muted dark:border-verdis-dark-border dark:text-verdis-dark-text dark:placeholder:text-verdis-dark-text-muted"
      />
      <Command.List className="max-h-80 overflow-y-auto p-2">
        <Command.Empty className="py-6 text-center text-sm text-verdis-text-muted dark:text-verdis-dark-text-muted">
          No results found.
        </Command.Empty>

        {isLoading && (
          <Command.Loading className="py-2 text-center text-xs text-verdis-text-muted dark:text-verdis-dark-text-muted">
            Searching...
          </Command.Loading>
        )}

        {/* Finding search results */}
        {findings && findings.length > 0 && (
          <Command.Group
            heading="Findings"
            className="[&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1.5 [&_[cmdk-group-heading]]:text-xs [&_[cmdk-group-heading]]:font-medium [&_[cmdk-group-heading]]:text-verdis-text-muted dark:[&_[cmdk-group-heading]]:text-verdis-dark-text-muted"
          >
            {findings.map((f) => (
              <Command.Item
                key={f.id}
                value={`${f.title} ${f.file_path}`}
                onSelect={() => selectFinding(f.id)}
                className="flex cursor-pointer items-center gap-2 rounded-md px-2 py-1.5 text-sm text-verdis-text aria-selected:bg-verdis-hover dark:text-verdis-dark-text dark:aria-selected:bg-verdis-dark-hover"
              >
                <span className="text-xs">{SEVERITY_CONFIG[f.severity as Severity]?.icon}</span>
                <span className="flex-1 truncate">{f.title}</span>
                <span className="text-xs text-verdis-text-muted dark:text-verdis-dark-text-muted">
                  {f.file_path.split("/").pop()}
                </span>
              </Command.Item>
            ))}
          </Command.Group>
        )}

        {/* Navigation */}
        <Command.Group
          heading="Navigation"
          className="[&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1.5 [&_[cmdk-group-heading]]:text-xs [&_[cmdk-group-heading]]:font-medium [&_[cmdk-group-heading]]:text-verdis-text-muted dark:[&_[cmdk-group-heading]]:text-verdis-dark-text-muted"
        >
          <CommandItem
            label="Go to Findings"
            shortcut="G F"
            onSelect={() => {
              setOpen(false);
            }}
          />
          <CommandItem
            label="Go to Dashboard"
            shortcut="G D"
            onSelect={() => {
              setOpen(false);
            }}
          />
          <CommandItem
            label="Toggle Sidebar"
            onSelect={() => {
              setSidebarOpen(!sidebarOpen);
              setOpen(false);
            }}
          />
        </Command.Group>

        {/* Filters */}
        <Command.Group
          heading="Filters"
          className="[&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1.5 [&_[cmdk-group-heading]]:text-xs [&_[cmdk-group-heading]]:font-medium [&_[cmdk-group-heading]]:text-verdis-text-muted dark:[&_[cmdk-group-heading]]:text-verdis-dark-text-muted"
        >
          <CommandItem
            label="Show Critical Only"
            onSelect={() => {
              setFilters({ ...filters, severity: "CRITICAL" });
              setOpen(false);
            }}
          />
          <CommandItem
            label="Show High Only"
            onSelect={() => {
              setFilters({ ...filters, severity: "HIGH" });
              setOpen(false);
            }}
          />
          <CommandItem
            label="Clear Filters"
            onSelect={() => {
              setFilters({ severity: "", state: "", search: "" });
              setOpen(false);
            }}
          />
        </Command.Group>

        {/* Theme */}
        <Command.Group
          heading="Theme"
          className="[&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1.5 [&_[cmdk-group-heading]]:text-xs [&_[cmdk-group-heading]]:font-medium [&_[cmdk-group-heading]]:text-verdis-text-muted dark:[&_[cmdk-group-heading]]:text-verdis-dark-text-muted"
        >
          <CommandItem
            label="Light Mode"
            onSelect={() => {
              setPreference("light");
              setOpen(false);
            }}
          />
          <CommandItem
            label="Dark Mode"
            onSelect={() => {
              setPreference("dark");
              setOpen(false);
            }}
          />
          <CommandItem
            label="System Theme"
            onSelect={() => {
              setPreference("system");
              setOpen(false);
            }}
          />
        </Command.Group>
      </Command.List>

      {/* Footer with hint */}
      <div className="flex items-center gap-3 border-t border-verdis-border px-4 py-2 text-xs text-verdis-text-muted dark:border-verdis-dark-border dark:text-verdis-dark-text-muted">
        <span>↑↓ Navigate</span>
        <span>↵ Select</span>
        <span>Esc Close</span>
      </div>
    </Command.Dialog>
  );
}

function CommandItem({
  label,
  shortcut,
  onSelect,
}: {
  label: string;
  shortcut?: string;
  onSelect: () => void;
}) {
  return (
    <Command.Item
      onSelect={onSelect}
      className="flex cursor-pointer items-center justify-between rounded-md px-2 py-1.5 text-sm text-verdis-text aria-selected:bg-verdis-hover dark:text-verdis-dark-text dark:aria-selected:bg-verdis-dark-hover"
    >
      <span>{label}</span>
      {shortcut && (
        <kbd className="rounded bg-gray-100 px-1.5 py-0.5 text-[10px] font-medium text-verdis-text-secondary dark:bg-gray-800 dark:text-verdis-dark-text-secondary">
          {shortcut}
        </kbd>
      )}
    </Command.Item>
  );
}
