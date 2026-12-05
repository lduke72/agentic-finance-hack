import type { RunHistoryEntry } from "../lib/types";
import { Panel } from "./Panel";

export function ScenarioContext({ entry }: { entry: RunHistoryEntry | null }) {
  if (!entry) {
    return (
      <Panel title="What's happening">
        <p className="text-sm text-[var(--muted)]">
          Pick a scenario on the left, or run the live agent, to see what it's trying to do and
          why the governor reacted the way it did.
        </p>
      </Panel>
    );
  }

  return (
    <Panel title="What's happening">
      <div className="flex flex-col gap-2.5 text-sm">
        <div>
          <div className="text-xs text-[var(--muted)] uppercase tracking-wider">
            {entry.source === "live" ? "Agent's objective" : "Replayed objective"}
          </div>
          <div className="mt-0.5">{entry.objective ?? "—"}</div>
        </div>
        {entry.scenarioDescription && (
          <div>
            <div className="text-xs text-[var(--muted)] uppercase tracking-wider">Scenario</div>
            <div className="mt-0.5 text-[var(--text)]">{entry.scenarioDescription}</div>
          </div>
        )}
        {entry.expectedAction && (
          <div className="text-xs text-[var(--faint)]">
            Labeled expectation: {entry.expectedAction} ({entry.expectedBaseline} baseline)
          </div>
        )}
      </div>
    </Panel>
  );
}
