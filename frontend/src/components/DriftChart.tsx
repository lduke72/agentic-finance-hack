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
      {data.length === 0 ? (
        <div className="text-sm text-[#7f93b3]">No runs scored yet.</div>
      ) : (
        <div className="h-[260px]">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={data} margin={{ top: 4, right: 12, bottom: 0, left: -12 }}>
              <CartesianGrid stroke="#22304a" strokeDasharray="3 3" />
              <XAxis dataKey="run" stroke="#7f93b3" tick={{ fontSize: 11 }} />
              <YAxis stroke="#7f93b3" tick={{ fontSize: 11 }} />
              <Tooltip
                contentStyle={{ background: "#0f1626", border: "1px solid #22304a", borderRadius: 8 }}
                labelStyle={{ color: "#d7e1f0" }}
                formatter={(value) => Number(value).toFixed(3)}
                labelFormatter={(_, payload) => payload?.[0]?.payload?.label ?? ""}
              />
              <Legend wrapperStyle={{ fontSize: 12 }} />
              <Line type="monotone" dataKey="corporate" name="corporate score" stroke="#2dd4bf" dot={{ r: 3 }} strokeWidth={2} />
              <Line type="monotone" dataKey="agent" name="agent score" stroke="#f5b142" dot={{ r: 3 }} strokeWidth={2} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
    </Panel>
  );
}
