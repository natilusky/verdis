import { useMutation, useQueryClient } from "@tanstack/react-query";
import { bulkTriage } from "@/api/client";
import { useUI } from "@/contexts/UIContext";

const BULK_ACTIONS = [
  { state: "ACKNOWLEDGED", label: "Acknowledge", className: "bg-blue-600 hover:bg-blue-700" },
  { state: "DISMISSED", label: "Dismiss", className: "bg-gray-600 hover:bg-gray-700" },
  { state: "FALSE_POSITIVE", label: "False Positive", className: "bg-yellow-600 hover:bg-yellow-700" },
  { state: "WONT_FIX", label: "Won't Fix", className: "bg-orange-600 hover:bg-orange-700" },
] as const;

export function BulkTriageBar() {
  const { selectedFindingIds, clearSelection } = useUI();
  const queryClient = useQueryClient();

  const mutation = useMutation({
    mutationFn: ({ state }: { state: string }) =>
      bulkTriage(Array.from(selectedFindingIds), state),
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ["findings"] });
      queryClient.invalidateQueries({ queryKey: ["findingsStats"] });
      clearSelection();
    },
  });

  if (selectedFindingIds.size === 0) return null;

  return (
    <div className="flex items-center gap-2 border-b border-verdis-border bg-blue-50 px-3 py-2 dark:border-verdis-dark-border dark:bg-blue-950/30">
      <span className="text-xs font-medium text-verdis-text dark:text-verdis-dark-text">
        {selectedFindingIds.size} selected
      </span>
      {BULK_ACTIONS.map((a) => (
        <button
          key={a.state}
          onClick={() => mutation.mutate({ state: a.state })}
          disabled={mutation.isPending}
          className={`rounded px-2 py-1 text-xs font-medium text-white transition-colors disabled:opacity-50 ${a.className}`}
        >
          {a.label}
        </button>
      ))}
      <button
        onClick={clearSelection}
        className="ml-auto rounded px-2 py-1 text-xs text-verdis-text-secondary hover:bg-verdis-hover dark:text-verdis-dark-text-secondary dark:hover:bg-verdis-dark-hover"
      >
        Clear
      </button>
      {mutation.isError && (
        <span className="text-xs text-red-600 dark:text-red-400">
          {(mutation.error as Error).message}
        </span>
      )}
    </div>
  );
}
