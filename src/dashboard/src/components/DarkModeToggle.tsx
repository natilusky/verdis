import { useTheme, type ThemePreference } from "@/contexts/ThemeContext";

const OPTIONS: Array<{ value: ThemePreference; label: string; icon: string }> = [
  { value: "system", label: "System", icon: "◐" },
  { value: "light", label: "Light", icon: "☀" },
  { value: "dark", label: "Dark", icon: "☾" },
];

export function DarkModeToggle() {
  const { preference, setPreference } = useTheme();

  return (
    <div
      className="inline-flex rounded-lg border border-verdis-border bg-verdis-surface p-0.5 dark:border-verdis-dark-border dark:bg-verdis-dark-surface"
      role="radiogroup"
      aria-label="Theme preference"
    >
      {OPTIONS.map((opt) => (
        <button
          key={opt.value}
          role="radio"
          aria-checked={preference === opt.value}
          aria-label={`${opt.label} theme`}
          onClick={() => setPreference(opt.value)}
          className={`rounded-md px-2 py-1 text-xs font-medium transition-colors ${
            preference === opt.value
              ? "bg-verdis-primary text-white"
              : "text-verdis-text-secondary hover:text-verdis-text dark:text-verdis-dark-text-secondary dark:hover:text-verdis-dark-text"
          }`}
        >
          <span aria-hidden="true" className="mr-1">
            {opt.icon}
          </span>
          {opt.label}
        </button>
      ))}
    </div>
  );
}
