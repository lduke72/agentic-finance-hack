import { useCallback, useEffect, useState } from "react";
import { getDemoRuns, getPlatformInfo, getState, processDemoRun, resetGateway, runLiveAgent } from "./lib/api";
import type { GatewayState, PlatformInfo, RunHistoryEntry } from "./lib/types";
import { useEventStream } from "./hooks/useEventStream";
import { KpiRow } from "./components/KpiRow";
import { AgentJourney } from "./components/AgentJourney";
import { DriftChart } from "./components/DriftChart";
import { ScenarioPanel } from "./components/ScenarioPanel";
import { ScenarioContext } from "./components/ScenarioContext";
import { GatewayStatePanel } from "./components/GatewayStatePanel";
import { EventFeed } from "./components/EventFeed";
import { AboutPanel } from "./components/AboutPanel";
import { DebateTranscript } from "./components/DebateTranscript";

function App() {
  const [state, setState] = useState<GatewayState | null>(null);
  const [platformInfo, setPlatformInfo] = useState<PlatformInfo | null>(null);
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
    getPlatformInfo().then(setPlatformInfo).catch(() => {
      // non-critical: the UI falls back to generic copy when this fails
    });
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
            objective: report.objective,
            scenarioDescription: report.scenario_description,
            expectedBaseline: report.expected_baseline,
            expectedAction: report.expected_action,
            debate: report.debate,
            gatewayExplanation: report.gateway_explanation,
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
            objective: report.objective ?? objective,
            debate: report.debate,
            gatewayExplanation: report.gateway_explanation,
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

  const latestEntry = history.length > 0 ? history[history.length - 1] : null;
  const lastDecision = latestEntry ? latestEntry.decision : null;

  return (
    <div className="min-h-screen">
      <header className="border-b border-[var(--border)] bg-[var(--panel)]">
        <div className="max-w-[1400px] mx-auto px-6 py-4 flex items-center justify-between">
          <span className="text-lg font-bold tracking-tight">AgentDrift</span>
          <div className="flex items-center gap-3">
            {error && <div className="text-xs text-[var(--danger)] max-w-sm text-right">{error}</div>}
            <span className="hidden sm:flex items-center gap-1.5 text-xs font-medium rounded-full bg-[var(--panel-2)] px-3 py-1.5 text-[var(--muted)]">
              <span
                className="h-1.5 w-1.5 rounded-full"
                style={{ background: platformInfo?.using_llm_investigation ? "var(--ok)" : "var(--faint)" }}
              />
              {platformInfo?.using_llm_investigation ? "LLM debate" : "Rule-based"}
            </span>
          </div>
        </div>
      </header>

      <div className="max-w-[1400px] mx-auto px-6 py-6 flex flex-col gap-5">
        <div>
          <h1 className="text-[28px] font-semibold tracking-tight">Dashboard</h1>
          <p className="text-sm text-[var(--muted)] mt-0.5">
            Adaptive governance for autonomous financial agents — a sandbox, not a real bank.
          </p>
        </div>

        <AboutPanel info={platformInfo} />

        <KpiRow state={state} history={history} />

        <div className="grid grid-cols-1 lg:grid-cols-[280px_1fr_320px] gap-5">
          <div className="flex flex-col gap-5">
            <GatewayStatePanel state={state} onReset={handleReset} resetting={resetting} />
            <ScenarioPanel
              demoRuns={demoRuns}
              scenarioDescriptions={platformInfo?.scenario_descriptions ?? {}}
              defaultObjective={platformInfo?.default_objective ?? ""}
              onRunDemo={handleRunDemo}
              onRunLive={handleRunLive}
              busyLabel={busyLabel}
            />
          </div>

          <div className="flex flex-col gap-5">
            <ScenarioContext entry={latestEntry} />
            <AgentJourney latestEvent={latest} lastDecision={lastDecision} />
            <DriftChart history={history} />
          </div>

          <EventFeed events={events} connected={connected} />
        </div>

        <DebateTranscript debate={latestEntry?.debate ?? null} runLabel={latestEntry?.label ?? null} />
      </div>
    </div>
  );
}

export default App;
