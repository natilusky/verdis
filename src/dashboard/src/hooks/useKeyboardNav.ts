import { useHotkeys } from "react-hotkeys-hook";
import { useQueryClient } from "@tanstack/react-query";
import { useUI } from "@/contexts/UIContext";
import type { FindingSummary, TriageAction } from "@/api/types";
import { updateFindingState } from "@/api/client";

export function useKeyboardNav() {
  const {
    selectedProjectId,
    activeFindingId,
    setActiveFindingId,
    filters,
    sidebarOpen,
    setSidebarOpen,
  } = useUI();
  const queryClient = useQueryClient();

  const getFindings = (): FindingSummary[] => {
    return (
      queryClient.getQueryData<FindingSummary[]>([
        "findings",
        selectedProjectId,
        filters.severity,
        filters.state,
        filters.search,
      ]) ?? []
    );
  };

  const getCurrentIndex = (): number => {
    if (!activeFindingId) return -1;
    return getFindings().findIndex((f) => f.id === activeFindingId);
  };

  const navigate = (delta: number) => {
    const findings = getFindings();
    if (findings.length === 0) return;
    const currentIdx = getCurrentIndex();
    const nextIdx = Math.max(0, Math.min(findings.length - 1, currentIdx + delta));
    setActiveFindingId(findings[nextIdx].id);
  };

  const triageActive = async (action: TriageAction) => {
    if (!activeFindingId) return;
    await updateFindingState(activeFindingId, action);
    queryClient.invalidateQueries({ queryKey: ["finding", activeFindingId] });
    queryClient.invalidateQueries({ queryKey: ["findings"] });
    queryClient.invalidateQueries({ queryKey: ["findingsStats"] });
  };

  // j/k — navigate findings list
  useHotkeys("j", () => navigate(1), { preventDefault: true });
  useHotkeys("k", () => navigate(-1), { preventDefault: true });

  // Enter — (no-op here, handled by active card focus)
  // Esc — deselect active finding
  useHotkeys("escape", () => setActiveFindingId(null));

  // g>f — go to findings (focus findings list)
  useHotkeys("g>f", () => {
    // Scroll findings panel into view
    document
      .querySelector('[aria-label="Findings list"]')
      ?.scrollIntoView({ behavior: "smooth" });
  }, { sequenceTimeoutMs: 800 });

  // g>d — go to dashboard
  useHotkeys("g>d", () => {
    window.scrollTo({ top: 0, behavior: "smooth" });
  }, { sequenceTimeoutMs: 800 });

  // / — focus search input
  useHotkeys(
    "/",
    (e) => {
      e.preventDefault();
      const searchInput = document.querySelector<HTMLInputElement>(
        '[aria-label="Search findings by file path"]',
      );
      searchInput?.focus();
    },
  );

  // Toggle sidebar
  useHotkeys("b", () => setSidebarOpen(!sidebarOpen), [sidebarOpen]);

  // Quick triage shortcuts
  useHotkeys("a", () => triageActive("ACKNOWLEDGED"), { preventDefault: true });
  useHotkeys("d", () => triageActive("DISMISSED"), { preventDefault: true });
  useHotkeys("f", () => triageActive("FALSE_POSITIVE"), { preventDefault: true });
}
