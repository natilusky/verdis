import { useRef } from "react";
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
    setSidebarOpen,
  } = useUI();
  const queryClient = useQueryClient();

  // Use a ref to avoid stale closures in hotkey callbacks
  const activeFindingIdRef = useRef(activeFindingId);
  activeFindingIdRef.current = activeFindingId;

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
    if (!activeFindingIdRef.current) return -1;
    return getFindings().findIndex((f) => f.id === activeFindingIdRef.current);
  };

  const navigate = (delta: number) => {
    const findings = getFindings();
    if (findings.length === 0) return;
    const currentIdx = getCurrentIndex();
    const nextIdx = Math.max(0, Math.min(findings.length - 1, currentIdx + delta));
    setActiveFindingId(findings[nextIdx].id);
  };

  const triageActive = (action: TriageAction) => {
    const findingId = activeFindingIdRef.current;
    if (!findingId) return;
    updateFindingState(findingId, action)
      .then(() => {
        queryClient.invalidateQueries({ queryKey: ["finding", findingId] });
        queryClient.invalidateQueries({ queryKey: ["findings"] });
        queryClient.invalidateQueries({ queryKey: ["findingsStats"] });
      })
      .catch(() => {
        // Invalidate to resync UI state on error
        queryClient.invalidateQueries({ queryKey: ["finding", findingId] });
      });
  };

  // j/k — navigate findings list
  useHotkeys("j", () => navigate(1), { preventDefault: true });
  useHotkeys("k", () => navigate(-1), { preventDefault: true });

  // Enter — (no-op here, handled by active card focus)
  // Esc — deselect active finding
  useHotkeys("escape", () => setActiveFindingId(null));

  // g>f — go to findings (focus findings list)
  useHotkeys("g>f", () => {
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
    "slash",
    (e) => {
      e.preventDefault();
      const searchInput = document.querySelector<HTMLInputElement>(
        '[aria-label="Search findings by file path"]',
      );
      searchInput?.focus();
    },
  );

  // Toggle sidebar — functional updater avoids stale closure
  useHotkeys("b", () => setSidebarOpen((prev: boolean) => !prev));

  // Quick triage shortcuts
  useHotkeys("a", () => triageActive("ACKNOWLEDGED"), { preventDefault: true });
  useHotkeys("d", () => triageActive("DISMISSED"), { preventDefault: true });
  useHotkeys("f", () => triageActive("FALSE_POSITIVE"), { preventDefault: true });
}
