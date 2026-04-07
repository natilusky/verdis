import { useUI } from "@/contexts/UIContext";
import { ProjectSelector } from "@/components/ProjectSelector";
import { QualityGateBanner } from "@/components/QualityGateBanner";
import { FindingsPanel } from "@/components/FindingsPanel";
import { FindingDetail } from "@/components/FindingDetail";
import { FilterBar } from "@/components/FilterBar";
import { DarkModeToggle } from "@/components/DarkModeToggle";
import { DashboardMetrics } from "@/components/DashboardMetrics";
import { CommandPalette } from "@/components/CommandPalette";
import { KeyboardHelp } from "@/components/KeyboardHelp";
import { BulkTriageBar } from "@/components/BulkTriageBar";
import { useKeyboardNav } from "@/hooks/useKeyboardNav";

export function Layout() {
  const { sidebarOpen, setSidebarOpen, activeFindingId } = useUI();
  useKeyboardNav();

  return (
    <div className="flex min-h-screen bg-verdis-bg transition-colors dark:bg-verdis-dark-bg">
      <CommandPalette />
      <KeyboardHelp />
      {/* Sidebar */}
      {sidebarOpen && (
        <aside className="flex w-56 flex-col border-r border-verdis-border bg-verdis-sidebar transition-colors dark:border-verdis-dark-border dark:bg-verdis-dark-sidebar">
          <div className="flex items-center gap-2 border-b border-verdis-border px-4 py-3 dark:border-verdis-dark-border">
            <svg
              viewBox="0 0 24 24"
              className="h-6 w-6 text-verdis-primary"
              fill="none"
              stroke="currentColor"
              strokeWidth={2}
            >
              <path d="M12 2L2 7l10 5 10-5-10-5zM2 17l10 5 10-5M2 12l10 5 10-5" />
            </svg>
            <span className="font-semibold text-verdis-text dark:text-verdis-dark-text">Verdis</span>
          </div>
          <nav className="flex-1 p-3" aria-label="Main navigation">
            <ul className="space-y-1">
              <NavItem label="Findings" active />
              <NavItem label="Sessions" />
            </ul>
          </nav>
        </aside>
      )}

      {/* Main content */}
      <div className="flex flex-1 flex-col">
        {/* Header */}
        <header className="flex items-center gap-4 border-b border-verdis-border bg-verdis-surface px-4 py-2 transition-colors dark:border-verdis-dark-border dark:bg-verdis-dark-surface">
          <button
            onClick={() => setSidebarOpen(!sidebarOpen)}
            className="rounded p-1 text-verdis-text-secondary hover:bg-verdis-hover dark:text-verdis-dark-text-secondary dark:hover:bg-verdis-dark-hover"
            aria-label={sidebarOpen ? "Close sidebar" : "Open sidebar"}
          >
            <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth={2}>
              <path d="M3 12h18M3 6h18M3 18h18" />
            </svg>
          </button>
          <ProjectSelector />
          <div className="ml-auto">
            <DarkModeToggle />
          </div>
        </header>

        {/* Quality gate */}
        <QualityGateBanner />

        {/* Dashboard metrics */}
        <DashboardMetrics />

        {/* Content area */}
        <div className="flex flex-1 overflow-hidden">
          {/* Findings list */}
          <div className="flex w-96 flex-col border-r border-verdis-border dark:border-verdis-dark-border">
            <FilterBar />
            <BulkTriageBar />
            <div className="flex-1 overflow-hidden">
              <FindingsPanel />
            </div>
          </div>

          {/* Detail panel */}
          <div className="flex-1 overflow-auto bg-verdis-bg transition-colors dark:bg-verdis-dark-bg">
            {activeFindingId ? (
              <FindingDetail findingId={activeFindingId} />
            ) : (
              <div className="flex h-full items-center justify-center text-verdis-text-muted dark:text-verdis-dark-text-muted">
                Select a finding to view details
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

function NavItem({ label, active = false }: { label: string; active?: boolean }) {
  return (
    <li>
      <button
        className={`w-full rounded-md px-3 py-1.5 text-left text-sm ${
          active
            ? "bg-blue-50 font-medium text-verdis-primary dark:bg-blue-950"
            : "text-verdis-text-secondary hover:bg-verdis-hover dark:text-verdis-dark-text-secondary dark:hover:bg-verdis-dark-hover"
        }`}
      >
        {label}
      </button>
    </li>
  );
}
