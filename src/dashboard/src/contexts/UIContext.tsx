import {
  createContext,
  useContext,
  useState,
  type ReactNode,
} from "react";

export interface Filters {
  severity: string;
  state: string;
  search: string;
}

interface UIState {
  sidebarOpen: boolean;
  setSidebarOpen: (open: boolean | ((prev: boolean) => boolean)) => void;
  selectedProjectId: string | null;
  setSelectedProjectId: (id: string | null) => void;
  activeFindingId: string | null;
  setActiveFindingId: (id: string | null) => void;
  filters: Filters;
  setFilters: (filters: Filters) => void;
  selectedFindingIds: Set<string>;
  toggleFindingSelection: (id: string) => void;
  clearSelection: () => void;
  selectAll: (ids: string[]) => void;
}

const UIContext = createContext<UIState | null>(null);

const DEFAULT_FILTERS: Filters = { severity: "", state: "", search: "" };

export function UIProvider({ children }: { children: ReactNode }) {
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [selectedProjectId, setSelectedProjectId] = useState<string | null>(null);
  const [activeFindingId, setActiveFindingId] = useState<string | null>(null);
  const [filters, setFilters] = useState<Filters>(DEFAULT_FILTERS);
  const [selectedFindingIds, setSelectedFindingIds] = useState<Set<string>>(new Set());

  const toggleFindingSelection = (id: string) => {
    setSelectedFindingIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const clearSelection = () => setSelectedFindingIds(new Set());

  const selectAll = (ids: string[]) => setSelectedFindingIds(new Set(ids));

  return (
    <UIContext.Provider
      value={{
        sidebarOpen,
        setSidebarOpen,
        selectedProjectId,
        setSelectedProjectId,
        activeFindingId,
        setActiveFindingId,
        filters,
        setFilters,
        selectedFindingIds,
        toggleFindingSelection,
        clearSelection,
        selectAll,
      }}
    >
      {children}
    </UIContext.Provider>
  );
}

export function useUI(): UIState {
  const ctx = useContext(UIContext);
  if (!ctx) throw new Error("useUI must be used within UIProvider");
  return ctx;
}
