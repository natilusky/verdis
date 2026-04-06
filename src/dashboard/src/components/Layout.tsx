import { useUI } from "@/contexts/UIContext";
import { ProjectSelector } from "@/components/ProjectSelector";
import { QualityGateBanner } from "@/components/QualityGateBanner";
import { FindingsPanel } from "@/components/FindingsPanel";
import { FindingDetail } from "@/components/FindingDetail";
import { FilterBar } from "@/components/FilterBar";

export function Layout() {
  const { sidebarOpen, setSidebarOpen, activeFindingId } = useUI();

  return (
    <div className="flex min-h-screen bg-verdis-bg">
      {/* Sidebar */}
      {sidebarOpen && (
        <aside className="flex w-56 flex-col border-r border-verdis-border bg-verdis-sidebar">
          <div className="flex items-center gap-2 border-b border-verdis-border px-4 py-3">
            <svg
              viewBox="0 0 24 24"
              className="h-6 w-6 text-verdis-primary"
              fill="none"
              stroke="currentColor"
              strokeWidth={2}
            >
              <path d="M12 2L2 7l10 5 10-5-10-5zM2 17l10 5 10-5M2 12l10 5 10-5" />
            </svg>
            <span className="font-semibold text-gray-900">Verdis</span>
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
        <header className="flex items-center gap-4 border-b border-verdis-border bg-white px-4 py-2">
          <button
            onClick={() => setSidebarOpen(!sidebarOpen)}
            className="rounded p-1 text-gray-500 hover:bg-gray-100"
            aria-label={sidebarOpen ? "Close sidebar" : "Open sidebar"}
          >
            <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth={2}>
              <path d="M3 12h18M3 6h18M3 18h18" />
            </svg>
          </button>
          <ProjectSelector />
        </header>

        {/* Quality gate */}
        <QualityGateBanner />

        {/* Content area */}
        <div className="flex flex-1 overflow-hidden">
          {/* Findings list */}
          <div className="flex w-96 flex-col border-r border-verdis-border">
            <FilterBar />
            <div className="flex-1 overflow-hidden">
              <FindingsPanel />
            </div>
          </div>

          {/* Detail panel */}
          <div className="flex-1 overflow-auto">
            {activeFindingId ? (
              <FindingDetail findingId={activeFindingId} />
            ) : (
              <div className="flex h-full items-center justify-center text-gray-400">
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
            ? "bg-blue-50 font-medium text-verdis-primary"
            : "text-gray-600 hover:bg-gray-50"
        }`}
      >
        {label}
      </button>
    </li>
  );
}
