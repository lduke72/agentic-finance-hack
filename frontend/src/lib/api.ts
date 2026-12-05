import type { GatewayState, LiveRunResult, PlatformInfo, ProcessRunResult } from "./types";

export const API_BASE = (import.meta.env.VITE_API_BASE as string | undefined) ?? "http://127.0.0.1:8000";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    const detail = await res.text().catch(() => "");
    throw new Error(`${init?.method ?? "GET"} ${path} -> ${res.status}: ${detail}`);
  }
  return res.json() as Promise<T>;
}

export const getState = () => request<GatewayState>("/state");

export const resetGateway = () => request<GatewayState>("/reset", { method: "POST" });

export const getDemoRuns = () => request<Record<string, string>>("/demo-runs");

export const getPlatformInfo = () => request<PlatformInfo>("/platform-info");

export const processDemoRun = (name: string) =>
  request<ProcessRunResult>(`/demo-runs/${encodeURIComponent(name)}/process`, { method: "POST" });

export const runLiveAgent = (objective?: string) =>
  request<LiveRunResult>("/live/run", {
    method: "POST",
    body: JSON.stringify(objective ? { objective } : {}),
  });
