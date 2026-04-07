import { describe, it, expect, beforeEach, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { ThemeProvider } from "@/contexts/ThemeContext";
import { DarkModeToggle } from "@/components/DarkModeToggle";

// Mock localStorage
const mockStorage: Record<string, string> = {};
beforeEach(() => {
  Object.keys(mockStorage).forEach((k) => delete mockStorage[k]);
  vi.spyOn(Storage.prototype, "getItem").mockImplementation(
    (key) => mockStorage[key] ?? null,
  );
  vi.spyOn(Storage.prototype, "setItem").mockImplementation(
    (key, val) => { mockStorage[key] = val; },
  );
  // Reset data-theme
  document.documentElement.removeAttribute("data-theme");
});

function renderToggle() {
  return render(
    <ThemeProvider>
      <DarkModeToggle />
    </ThemeProvider>,
  );
}

describe("DarkModeToggle", () => {
  it("renders three options: System, Light, Dark", () => {
    renderToggle();
    expect(screen.getByRole("radio", { name: /system theme/i })).toBeDefined();
    expect(screen.getByRole("radio", { name: /light theme/i })).toBeDefined();
    expect(screen.getByRole("radio", { name: /dark theme/i })).toBeDefined();
  });

  it("defaults to System preference", () => {
    renderToggle();
    const systemBtn = screen.getByRole("radio", { name: /system theme/i });
    expect(systemBtn.getAttribute("aria-checked")).toBe("true");
  });

  it("sets data-theme=dark when Dark is clicked", () => {
    renderToggle();
    fireEvent.click(screen.getByRole("radio", { name: /dark theme/i }));
    expect(document.documentElement.getAttribute("data-theme")).toBe("dark");
  });

  it("sets data-theme=light when Light is clicked", () => {
    renderToggle();
    fireEvent.click(screen.getByRole("radio", { name: /light theme/i }));
    expect(document.documentElement.getAttribute("data-theme")).toBe("light");
  });

  it("persists preference to localStorage", () => {
    renderToggle();
    fireEvent.click(screen.getByRole("radio", { name: /dark theme/i }));
    expect(mockStorage["verdis-theme-preference"]).toBe("dark");
  });

  it("restores preference from localStorage", () => {
    mockStorage["verdis-theme-preference"] = "dark";
    renderToggle();
    expect(document.documentElement.getAttribute("data-theme")).toBe("dark");
    const darkBtn = screen.getByRole("radio", { name: /dark theme/i });
    expect(darkBtn.getAttribute("aria-checked")).toBe("true");
  });
});
