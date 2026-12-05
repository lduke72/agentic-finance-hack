import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { RunHistoryEntry } from "../lib/types";
import { Panel } from "./Panel";

export function DriftChart({ history }: { history: RunHistoryEntry[] }) {
  const data = history.map((entry, i) => ({
    run: i + 1,
    label: entry.label,
    corporate: entry.corporate.raw_score,
    agent: entry.agent.raw_score,
    corporateThreshold: entry.corporate.threshold,
    agentThreshold: entry.agent.threshold,
  }));

  return (
    <Panel title="Baseline drift across processed runs" className="h-full">
      <p className="text-xs text-[var(--faint)] -mt-1">
        Lower is more anomalous. Each baseline is scored independently, so a drop in one line
        without the other points at which kind of deviation this run was.
      </p>
      {data.length === 0 ? (
        <div className="text-sm text-[var(--muted)]">No runs scored yet.</div>
      ) : (
        <div className="h-[260px]">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={data} margin={{ top: 4, right: 12, bottom: 0, left: -12 }}>
              <CartesianGrid stroke="var(--border)" strokeDasharray="3 3" />
              <XAxis dataKey="run" stroke="var(--muted)" tick={{ fontSize: 11 }} />
              <YAxis stroke="var(--muted)" tick={{ fontSize: 11 }} />
              <Tooltip
                contentStyle={{ background: "var(--panel-2)", border: "1px solid var(--border)", borderRadius: 8 }}
                labelStyle={{ color: "var(--text)" }}
                formatter={(value) => Number(value).toFixed(3)}
                labelFormatter={(_, payload) => payload?.[0]?.payload?.label ?? ""}
              />
              <Legend wrapperStyle={{ fontSize: 12, color: "var(--muted)" }} />
              <Line type="monotone" dataKey="corporate" name="corporate score" stroke="#3f7c4f" dot={{ r: 3 }} strokeWidth={2} />
              <Line type="monotone" dataKey="agent" name="agent score" stroke="#b4682b" dot={{ r: 3 }} strokeWidth={2} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
    </Panel>
  );
}
