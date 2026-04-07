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
  setSidebarOpen: (open: boolean) => void;
  selectedProjectId: string | null;
  setSelectedProjectId: (id: string | null) => void;
  activeFindingId: string | null;
  setActiveFindingId: (id: string | null) => void;
  filters: Filters;
  setFilters: (filters: Filters) => void;
}

const UIContext = createContext<UIState | null>(null);

const DEFAULT_FILTERS: Filters = { severity: "", state: "", search: "" };

export function UIProvider({ children }: { children: ReactNode }) {
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [selectedProjectId, setSelectedProjectId] = useState<string | null>(null);
  const [activeFindingId, setActiveFindingId] = useState<string | null>(null);
  const [filters, setFilters] = useState<Filters>(DEFAULT_FILTERS);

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
