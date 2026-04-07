import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { updateFindingState } from "@/api/client";
import type { FindingDetail, FindingState, TriageAction } from "@/api/types";

interface Props {
  findingId: string;
  currentState: FindingState;
}

interface TriageActionDef {
  action: TriageAction;
  label: string;
  className: string;
  needsReason?: boolean;
  needsDate?: boolean;
}

const TRIAGE_ACTIONS: TriageActionDef[] = [
  {
    action: "ACKNOWLEDGED",
    label: "Acknowledge",
    className: "bg-blue-600 text-white hover:bg-blue-700",
  },
  {
    action: "DISMISSED",
    label: "Dismiss",
    className: "bg-gray-600 text-white hover:bg-gray-700",
    needsReason: true,
  },
  {
    action: "FALSE_POSITIVE",
    label: "False Positive",
    className: "bg-yellow-600 text-white hover:bg-yellow-700",
  },
  {
    action: "WONT_FIX",
    label: "Won't Fix",
    className: "bg-orange-600 text-white hover:bg-orange-700",
  },
  {
    action: "SNOOZED",
    label: "Snooze",
    className: "bg-purple-600 text-white hover:bg-purple-700",
    needsDate: true,
  },
  {
    action: "NEW",
    label: "Reopen",
    className: "bg-green-600 text-white hover:bg-green-700",
  },
];

// States that support reopening
const REOPENABLE: Set<FindingState> = new Set([
  "DISMISSED",
  "FALSE_POSITIVE",
  "WONT_FIX",
  "SNOOZED",
]);

// States that support triage (not terminal or in-progress workflow)
const TRIAGEABLE: Set<FindingState> = new Set([
  "NEW",
  "REVIEWED",
  "ACKNOWLEDGED",
]);

export function TriageActions({ findingId, currentState }: Props) {
  const queryClient = useQueryClient();
  const [reasonText, setReasonText] = useState("");
  const [showReason, setShowReason] = useState(false);
  const [showDatePicker, setShowDatePicker] = useState(false);
  const [snoozeDate, setSnoozeDate] = useState("");
  const [pendingAction, setPendingAction] = useState<TriageAction | null>(null);

  const mutation = useMutation({
    mutationFn: ({ state, reason }: { state: string; reason: string }) =>
      updateFindingState(findingId, state, reason),
    onMutate: async ({ state }) => {
      // Cancel outgoing refetches
      await queryClient.cancelQueries({ queryKey: ["finding", findingId] });
      await queryClient.cancelQueries({ queryKey: ["findings"] });

      // Snapshot previous value
      const previous = queryClient.getQueryData<FindingDetail>(["finding", findingId]);

      // Optimistically update the finding detail
      if (previous) {
        queryClient.setQueryData<FindingDetail>(["finding", findingId], {
          ...previous,
          current_state: state as FindingState,
        });
      }

      return { previous };
    },
    onError: (_err, _vars, context) => {
      // Rollback on error
      if (context?.previous) {
        queryClient.setQueryData(["finding", findingId], context.previous);
      }
    },
    onSettled: () => {
      // Refetch to ensure consistency
      queryClient.invalidateQueries({ queryKey: ["finding", findingId] });
      queryClient.invalidateQueries({ queryKey: ["findings"] });
      queryClient.invalidateQueries({ queryKey: ["findingsStats"] });
      setShowReason(false);
      setShowDatePicker(false);
      setReasonText("");
      setSnoozeDate("");
      setPendingAction(null);
    },
  });

  const handleAction = (action: TriageAction, def?: TriageActionDef) => {
    if (def?.needsDate && !showDatePicker) {
      setPendingAction(action);
      setShowDatePicker(true);
      return;
    }
    if (def?.needsReason && !showReason) {
      setPendingAction(action);
      setShowReason(true);
      return;
    }
    mutation.mutate({ state: action, reason: reasonText });
  };

  const submitWithReason = () => {
    if (pendingAction) {
      mutation.mutate({ state: pendingAction, reason: reasonText });
    }
  };

  const submitWithDate = () => {
    if (pendingAction && snoozeDate) {
      mutation.mutate({
        state: pendingAction,
        reason: `Snoozed until ${snoozeDate}`,
      });
      setShowDatePicker(false);
      setSnoozeDate("");
    }
  };

  // Filter available actions based on current state
  const available = TRIAGE_ACTIONS.filter((a) => {
    if (a.action === "NEW") return REOPENABLE.has(currentState);
    if (a.action === "SNOOZED") return TRIAGEABLE.has(currentState);
    return TRIAGEABLE.has(currentState);
  });

  if (available.length === 0) return null;

  return (
    <div className="mt-3">
      <div className="flex flex-wrap gap-2">
        {available.map((a) => (
          <button
            key={a.action}
            onClick={() => handleAction(a.action, a)}
            disabled={mutation.isPending}
            className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors disabled:opacity-50 ${a.className}`}
          >
            {mutation.isPending && pendingAction === a.action
              ? "Updating..."
              : a.label}
          </button>
        ))}
      </div>

      {/* Reason input for dismiss */}
      {showReason && (
        <div className="mt-2 flex gap-2">
          <input
            type="text"
            value={reasonText}
            onChange={(e) => setReasonText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") submitWithReason();
            }}
            placeholder="Reason (optional)..."
            className="flex-1 rounded border border-verdis-border bg-verdis-surface px-2 py-1 text-xs text-verdis-text focus:border-verdis-primary focus:outline-none dark:border-verdis-dark-border dark:bg-verdis-dark-bg dark:text-verdis-dark-text"
            autoFocus
          />
          <button
            onClick={submitWithReason}
            className="rounded bg-gray-700 px-3 py-1 text-xs text-white hover:bg-gray-800"
          >
            Confirm
          </button>
          <button
            onClick={() => {
              setShowReason(false);
              setPendingAction(null);
            }}
            className="rounded px-3 py-1 text-xs text-gray-500 hover:bg-gray-100"
          >
            Cancel
          </button>
        </div>
      )}

      {/* Snooze date picker */}
      {showDatePicker && (
        <div className="mt-2 flex gap-2">
          <input
            type="date"
            value={snoozeDate}
            onChange={(e) => setSnoozeDate(e.target.value)}
            min={new Date().toISOString().split("T")[0]}
            className="flex-1 rounded border border-verdis-border bg-verdis-surface px-2 py-1 text-xs text-verdis-text focus:border-verdis-primary focus:outline-none dark:border-verdis-dark-border dark:bg-verdis-dark-bg dark:text-verdis-dark-text"
            autoFocus
          />
          <button
            onClick={submitWithDate}
            disabled={!snoozeDate}
            className="rounded bg-purple-700 px-3 py-1 text-xs text-white hover:bg-purple-800 disabled:opacity-50"
          >
            Snooze
          </button>
          <button
            onClick={() => {
              setShowDatePicker(false);
              setPendingAction(null);
              setSnoozeDate("");
            }}
            className="rounded px-3 py-1 text-xs text-verdis-text-secondary hover:bg-verdis-hover dark:text-verdis-dark-text-secondary dark:hover:bg-verdis-dark-hover"
          >
            Cancel
          </button>
        </div>
      )}

      {mutation.isError && (
        <p className="mt-1 text-xs text-red-600 dark:text-red-400">
          {(mutation.error as Error).message}
        </p>
      )}
    </div>
  );
}
