import { useCallback, useEffect, useState } from "react";
import { getDemoRuns, getState, processDemoRun, resetGateway, runLiveAgent } from "./lib/api";
import type { GatewayState, RunHistoryEntry } from "./lib/types";
import { useEventStream } from "./hooks/useEventStream";
import { KpiRow } from "./components/KpiRow";
import { AgentJourney } from "./components/AgentJourney";
import { DriftChart } from "./components/DriftChart";
import { ScenarioPanel } from "./components/ScenarioPanel";
import { GatewayStatePanel } from "./components/GatewayStatePanel";
import { EventFeed } from "./components/EventFeed";

function App() {
  const [state, setState] = useState<GatewayState | null>(null);
  const [demoRuns, setDemoRuns] = useState<Record<string, string>>({});
  const [history, setHistory] = useState<RunHistoryEntry[]>([]);
  const [busyLabel, setBusyLabel] = useState<string | null>(null);
  const [resetting, setResetting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const { events, latest, connected } = useEventStream();

  const refreshState = useCallback(() => {
    getState().then(setState).catch((e) => setError(String(e)));
  }, []);

  useEffect(() => {
    refreshState();
    getDemoRuns().then(setDemoRuns).catch((e) => setError(String(e)));
  }, [refreshState]);

  const handleRunDemo = useCallback(
    async (name: string) => {
      setError(null);
      setBusyLabel(name);
      try {
        const report = await processDemoRun(name);
        setHistory((prev) => [
          ...prev,
          {
            id: report.run_id,
            label: report.scenario ?? name,
            source: "demo",
            corporate: report.corporate,
            agent: report.agent,
            decision: report.decision,
            configuration_version: report.configuration_version,
          },
        ]);
        refreshState();
      } catch (e) {
        setError(String(e));
      } finally {
        setBusyLabel(null);
      }
    },
    [refreshState],
  );

  const handleRunLive = useCallback(
    async (objective?: string) => {
      setError(null);
      setBusyLabel("__live__");
      try {
        const report = await runLiveAgent(objective);
        setHistory((prev) => [
          ...prev,
          {
            id: String(prev.length + 1),
            label: "live agent run",
            source: "live",
            corporate: report.corporate,
            agent: report.agent,
            decision: report.decision,
            configuration_version: report.configuration_version,
          },
        ]);
        refreshState();
      } catch (e) {
        setError(String(e));
      } finally {
        setBusyLabel(null);
      }
    },
    [refreshState],
  );

  const handleReset = useCallback(async () => {
    setResetting(true);
    try {
      const next = await resetGateway();
      setState(next);
      setHistory([]);
    } catch (e) {
      setError(String(e));
    } finally {
      setResetting(false);
    }
  }, []);

  const lastDecision = history.length > 0 ? history[history.length - 1].decision : null;

  return (
    <div className="min-h-screen px-6 py-6 flex flex-col gap-5 max-w-[1400px] mx-auto">
      <header className="flex items-baseline justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">
            Agent<span className="text-[#2dd4bf]">Drift</span>
          </h1>
          <p className="text-sm text-[#7f93b3]">Adaptive governance for autonomous financial agents</p>
        </div>
        {error && (
          <div className="text-xs text-[#ef5b5b] max-w-md text-right">{error}</div>
        )}
      </header>

      <KpiRow state={state} history={history} />

      <div className="grid grid-cols-1 lg:grid-cols-[280px_1fr_320px] gap-5">
        <div className="flex flex-col gap-5">
          <GatewayStatePanel state={state} onReset={handleReset} resetting={resetting} />
          <ScenarioPanel demoRuns={demoRuns} onRunDemo={handleRunDemo} onRunLive={handleRunLive} busyLabel={busyLabel} />
        </div>

        <div className="flex flex-col gap-5">
          <AgentJourney latestEvent={latest} lastDecision={lastDecision} />
          <DriftChart history={history} />
        </div>

        <EventFeed events={events} connected={connected} />
      </div>
    </div>
  );
}

export default App;
