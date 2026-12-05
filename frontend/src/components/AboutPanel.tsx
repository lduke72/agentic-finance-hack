import { useState } from "react";
import type { PlatformInfo } from "../lib/types";

const STORAGE_KEY = "agentdrift-about-open";

function readStoredOpen(): boolean {
  try {
    const stored = localStorage.getItem(STORAGE_KEY);
    return stored === null ? true : stored === "true";
  } catch {
    return true; // localStorage unavailable -- default open is fine
  }
}

export function AboutPanel({ info }: { info: PlatformInfo | null }) {
  const [open, setOpen] = useState(readStoredOpen);

  const toggle = () => {
    setOpen((prev) => {
      const next = !prev;
      try {
        localStorage.setItem(STORAGE_KEY, String(next));
      } catch {
        // ignore
      }
      return next;
    });
  };

  return (
    <div className="rounded-xl border border-[var(--border)] bg-[var(--panel)] overflow-hidden">
      <button
        onClick={toggle}
        className="w-full flex items-center justify-between px-4 py-3 text-left hover:bg-[var(--panel-2)] transition-colors"
      >
        <span className="text-sm font-medium">What is AgentDrift?</span>
        <span className="text-[var(--faint)] text-xs">{open ? "Hide" : "Show"}</span>
      </button>
      {open && (
        <div className="px-4 pb-4 flex flex-col gap-3 text-sm">
          <p className="text-[var(--muted)] leading-relaxed">
            {info?.description ?? (
              <>
                AgentDrift is a governance layer for autonomous finance agents. A fictional
                payments agent pays supplier invoices on a simulated corporate bank; every run is
                scored against two behavioral baselines, investigated, and governed by a
                permission gateway that can narrow the agent's authority in real time. No real
                money or accounts are involved.
              </>
            )}
          </p>
          {info && (
            <div className="flex flex-wrap gap-5 text-xs pt-1 border-t border-[var(--border)]">
              <InfoItem label="Simulated corporation" value={info.corporation.name} />
              <InfoItem label="Industry" value={info.corporation.industry} />
              <InfoItem
                label="Investigator running now"
                value={info.using_llm_investigation ? "LLM debate (real API calls)" : "Free rule-based (default)"}
              />
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function InfoItem({ label, value }: { label: string; value?: string }) {
  if (!value) return null;
  return (
    <div>
      <div className="text-[var(--faint)] uppercase tracking-wider text-[10px]">{label}</div>
      <div className="text-[var(--text)] mt-0.5">{value}</div>
    </div>
  );
}
