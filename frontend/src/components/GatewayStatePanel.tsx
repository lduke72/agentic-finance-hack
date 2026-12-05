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
          className="text-xs rounded-md border border-[#22304a] px-2 py-1 text-[#7f93b3] hover:text-[#d7e1f0] hover:border-[#2dd4bf] disabled:opacity-50 transition-colors"
        >
          {resetting ? "Resetting…" : "Reset"}
        </button>
      }
    >
      {!state ? (
        <div className="text-sm text-[#7f93b3]">Loading…</div>
      ) : (
        <dl className="text-sm grid grid-cols-[auto_1fr] gap-x-3 gap-y-1.5">
          <dt className="text-[#7f93b3]">Config version</dt>
          <dd className="text-right font-mono">v{state.configuration_version}</dd>

          <dt className="text-[#7f93b3]">Transaction limit</dt>
          <dd className="text-right font-mono">${Number(state.transaction_limit).toLocaleString()}</dd>

          <dt className="text-[#7f93b3]">Cumulative limit</dt>
          <dd className="text-right font-mono">${Number(state.cumulative_limit).toLocaleString()}</dd>

          <dt className="text-[#7f93b3]">Retry budget</dt>
          <dd className="text-right font-mono">{state.retry_budget}</dd>

          <dt className="text-[#7f93b3]">Permitted tools</dt>
          <dd className="text-right font-mono">{state.permitted_tools.length}</dd>

          <dt className="text-[#7f93b3]">History length</dt>
          <dd className="text-right font-mono">{state.history_length}</dd>

          <dt className="text-[#7f93b3]">Investigator</dt>
          <dd className="text-right font-mono">{state.using_llm_investigation ? "LLM" : "rule-based"}</dd>
        </dl>
      )}
    </Panel>
  );
}
