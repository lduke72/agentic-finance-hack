import { useEffect, useRef, useState } from "react";
import { API_BASE } from "../lib/api";
import type { LiveEvent } from "../lib/types";

const MAX_EVENTS = 300;

export function useEventStream() {
  const [events, setEvents] = useState<LiveEvent[]>([]);
  const [connected, setConnected] = useState(false);
  const sourceRef = useRef<EventSource | null>(null);

  useEffect(() => {
    const source = new EventSource(`${API_BASE}/events/stream`);
    sourceRef.current = source;

    source.onopen = () => setConnected(true);
    source.onerror = () => setConnected(false);
    source.onmessage = (msg) => {
      try {
        const event = JSON.parse(msg.data) as LiveEvent;
        setEvents((prev) => {
          const next = [...prev, event];
          return next.length > MAX_EVENTS ? next.slice(next.length - MAX_EVENTS) : next;
        });
      } catch {
        // ignore malformed frames (e.g. the retry preamble)
      }
    };

    return () => {
      source.close();
      sourceRef.current = null;
    };
  }, []);

  const latest = events.length > 0 ? events[events.length - 1] : null;
  return { events, latest, connected };
}
