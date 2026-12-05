import type { GatewayState } from "../lib/types";
import { Panel } from "./Panel";

export function GatewayStatePanel({
  state,
  onReset,
  resetting,
}: {
  state: GatewayState | null;
  onReset: () => void;
  resetting: boolean;
}) {
  return (
    <Panel
      title="Gateway state"
      action={
        <button
          onClick={onReset}
          disabled={resetting}
          className="text-xs font-medium rounded-full bg-[var(--panel-2)] px-3 py-1.5 text-[var(--muted)] hover:bg-[var(--border)] hover:text-[var(--text)] disabled:opacity-50 transition-colors"
        >
          {resetting ? "Resetting…" : "Reset"}
        </button>
      }
    >
      <p className="text-xs text-[var(--faint)] -mt-1">
        The agent's current, enforced permissions -- the only thing a decision ever changes.
      </p>
      {!state ? (
        <div className="text-sm text-[var(--muted)]">Loading…</div>
      ) : (
        <dl className="text-sm grid grid-cols-[auto_1fr] gap-x-3 gap-y-1.5">
          <dt className="text-[var(--muted)]">Config version</dt>
          <dd className="text-right font-mono tabular-nums">v{state.configuration_version}</dd>

          <dt className="text-[var(--muted)]">Transaction limit</dt>
          <dd className="text-right font-mono tabular-nums">${Number(state.transaction_limit).toLocaleString()}</dd>

          <dt className="text-[var(--muted)]">Cumulative limit</dt>
          <dd className="text-right font-mono tabular-nums">${Number(state.cumulative_limit).toLocaleString()}</dd>

          <dt className="text-[var(--muted)]">Retry budget</dt>
          <dd className="text-right font-mono tabular-nums">{state.retry_budget}</dd>

          <dt className="text-[var(--muted)]">Permitted tools</dt>
          <dd className="text-right font-mono tabular-nums">{state.permitted_tools.length}</dd>

          <dt className="text-[var(--muted)]">History length</dt>
          <dd className="text-right font-mono tabular-nums">{state.history_length}</dd>

          <dt className="text-[var(--muted)]">Investigator</dt>
          <dd className="text-right font-mono">{state.using_llm_investigation ? "LLM debate" : "rule-based"}</dd>
        </dl>
      )}
    </Panel>
  );
}
