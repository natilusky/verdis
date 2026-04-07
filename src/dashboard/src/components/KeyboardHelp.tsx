import { useEffect, useState } from "react";
import { useHotkeys } from "react-hotkeys-hook";

const SHORTCUTS = [
  { group: "Navigation", items: [
    { keys: "j / k", description: "Move down / up in findings list" },
    { keys: "Enter", description: "Open selected finding" },
    { keys: "Esc", description: "Deselect finding / close dialog" },
    { keys: "g → f", description: "Go to findings list" },
    { keys: "g → d", description: "Go to dashboard" },
    { keys: "/", description: "Focus search field" },
    { keys: "b", description: "Toggle sidebar" },
  ]},
  { group: "Quick Triage", items: [
    { keys: "a", description: "Acknowledge selected finding" },
    { keys: "d", description: "Dismiss selected finding" },
    { keys: "f", description: "Mark as false positive" },
  ]},
  { group: "Global", items: [
    { keys: "⌘K", description: "Open command palette" },
    { keys: "?", description: "Show this help" },
  ]},
];

export function KeyboardHelp() {
  const [open, setOpen] = useState(false);

  useHotkeys("shift+slash", () => setOpen(true), { preventDefault: true });

  // Close on Escape via document listener (backdrop div isn't focusable)
  useEffect(() => {
    if (!open) return;
    const handler = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("keydown", handler);
    return () => document.removeEventListener("keydown", handler);
  }, [open]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center">
      {/* Backdrop */}
      <div
        className="absolute inset-0 bg-black/50"
        onClick={() => setOpen(false)}
      />
      {/* Dialog */}
      <div
        className="relative z-10 w-full max-w-md rounded-xl border border-verdis-border bg-verdis-surface p-6 shadow-2xl dark:border-verdis-dark-border dark:bg-verdis-dark-surface"
        role="dialog"
        aria-label="Keyboard shortcuts"
      >
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-lg font-semibold text-verdis-text dark:text-verdis-dark-text">
            Keyboard Shortcuts
          </h2>
          <button
            onClick={() => setOpen(false)}
            className="rounded p-1 text-verdis-text-muted hover:text-verdis-text dark:text-verdis-dark-text-muted dark:hover:text-verdis-dark-text"
            aria-label="Close"
          >
            ✕
          </button>
        </div>

        {SHORTCUTS.map((group) => (
          <div key={group.group} className="mb-4 last:mb-0">
            <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-verdis-text-muted dark:text-verdis-dark-text-muted">
              {group.group}
            </h3>
            <div className="space-y-1">
              {group.items.map((item) => (
                <div
                  key={item.keys}
                  className="flex items-center justify-between py-0.5"
                >
                  <span className="text-sm text-verdis-text-secondary dark:text-verdis-dark-text-secondary">
                    {item.description}
                  </span>
                  <kbd className="rounded border border-verdis-border bg-gray-50 px-2 py-0.5 text-xs font-mono text-verdis-text-secondary dark:border-verdis-dark-border dark:bg-gray-800 dark:text-verdis-dark-text-secondary">
                    {item.keys}
                  </kbd>
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
