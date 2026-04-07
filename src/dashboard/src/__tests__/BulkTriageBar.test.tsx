import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { UIProvider } from "@/contexts/UIContext";
import { BulkTriageBar } from "@/components/BulkTriageBar";

// Mock the API client
vi.mock("@/api/client", () => ({
  bulkTriage: vi.fn().mockResolvedValue({ updated: 2, errors: [] }),
}));

function renderBar(selectedIds: string[] = []) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const result = render(
    <QueryClientProvider client={queryClient}>
      <UIProvider>
        <BulkTriageBar />
      </UIProvider>
    </QueryClientProvider>,
  );
  return result;
}

beforeEach(() => {
  vi.spyOn(Storage.prototype, "getItem").mockReturnValue(null);
  vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {});
});

describe("BulkTriageBar", () => {
  it("renders nothing when no findings are selected", () => {
    const { container } = renderBar();
    expect(container.childElementCount).toBe(0);
  });
});
