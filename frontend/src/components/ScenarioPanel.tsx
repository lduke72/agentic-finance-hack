import { useState } from "react";
import { Panel } from "./Panel";

export function ScenarioPanel({
  demoRuns,
  onRunDemo,
  onRunLive,
  busyLabel,
}: {
  demoRuns: Record<string, string>;
  onRunDemo: (name: string) => void;
  onRunLive: (objective?: string) => void;
  busyLabel: string | null;
}) {
  const [objective, setObjective] = useState("");

  return (
    <Panel title="Scenarios">
      <div className="flex flex-col gap-2">
        {Object.keys(demoRuns).length === 0 && <div className="text-sm text-[#7f93b3]">No demo runs loaded.</div>}
        {Object.keys(demoRuns).map((name) => (
          <button
            key={name}
            onClick={() => onRunDemo(name)}
            disabled={busyLabel !== null}
            className="text-left text-sm rounded-md border border-[#22304a] px-3 py-2 hover:border-[#2dd4bf] hover:bg-[#0f1626] disabled:opacity-50 transition-colors"
          >
            {busyLabel === name ? "Processing…" : name}
          </button>
        ))}
      </div>

      <div className="pt-2 border-t border-[#22304a] flex flex-col gap-2">
        <label className="text-xs text-[#7f93b3]">Live agent objective (optional)</label>
        <input
          value={objective}
          onChange={(e) => setObjective(e.target.value)}
          placeholder="Default: pay invoice_045 to supplier_12"
          className="text-sm rounded-md border border-[#22304a] bg-[#0f1626] px-2 py-1.5 placeholder:text-[#4a5a78] focus:outline-none focus:border-[#2dd4bf]"
        />
        <button
          onClick={() => onRunLive(objective.trim() || undefined)}
          disabled={busyLabel !== null}
          className="text-sm rounded-md bg-[#2dd4bf] text-[#0b1220] font-medium px-3 py-2 hover:bg-[#5de4d4] disabled:opacity-50 transition-colors"
        >
          {busyLabel === "__live__" ? "Running live agent…" : "Run live agent (real API call)"}
        </button>
      </div>
    </Panel>
  );
}
