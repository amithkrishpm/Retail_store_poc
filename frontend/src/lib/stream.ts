import { useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { create } from "zustand";
import { API_BASE, USE_MOCK_API } from "./api/client";
import type { StreamEvent, StreamEventKind } from "./api/types";

export const MOCK_STREAM_CHANNEL = "g10x-mock-stream";

type ConnectionStatus = "connecting" | "live" | "reconnecting";

interface ConnectionState {
  status: ConnectionStatus;
  lastEvent: StreamEvent | null;
  set: (s: Partial<Pick<ConnectionState, "status" | "lastEvent">>) => void;
}

export const useConnection = create<ConnectionState>((set) => ({
  status: "connecting",
  lastEvent: null,
  set: (s) => set(s),
}));

type Listener = (e: StreamEvent) => void;
const listeners = new Set<Listener>();

/** Subscribe to stream events in components (toasts, highlights). */
export function onStreamEvent(fn: Listener): () => void {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

const INVALIDATIONS: Record<StreamEventKind, string[]> = {
  situation_updated: ["situations", "dashboard", "feed", "proposals", "timeline", "assistant", "tasks", "blockers", "notifications"],
  proposal_ready: ["situations", "dashboard", "feed", "proposals", "timeline", "notifications", "assistant"],
  plan_published: ["situations", "dashboard", "feed", "proposals", "timeline", "tasks", "plan-banner", "notifications", "executed", "audit", "rule-executions", "blockers", "assistant"],
  info_requested: ["situations", "dashboard", "notifications"],
  blocker_raised: ["blockers", "situations", "dashboard", "feed", "tasks", "notifications", "assistant"],
  clock: ["clock", "freshness", "dashboard"],
  freshness: ["freshness", "dashboard", "proposals"],
  reset: [],
};

/** One stream per app: SSE from the backend, or the mock's BroadcastChannel in mock mode. */
export function useEventStream(enabled: boolean) {
  const qc = useQueryClient();
  const setConn = useConnection((s) => s.set);

  useEffect(() => {
    if (!enabled) return;
    const handle = (e: StreamEvent) => {
      setConn({ lastEvent: e });
      const keys = INVALIDATIONS[e.kind];
      if (e.kind === "reset") void qc.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "auth-config" });
      else void qc.invalidateQueries({ predicate: (q) => keys.includes(String(q.queryKey[0])) });
      listeners.forEach((l) => l(e));
    };

    if (USE_MOCK_API) {
      const ch = new BroadcastChannel(MOCK_STREAM_CHANNEL);
      ch.onmessage = (m: MessageEvent<StreamEvent>) => handle(m.data);
      setConn({ status: "live" });
      return () => ch.close();
    }

    let es: EventSource | null = null;
    let retry: ReturnType<typeof setTimeout> | undefined;
    const connect = () => {
      es = new EventSource(`${API_BASE}/stream`, { withCredentials: true });
      es.onopen = () => setConn({ status: "live" });
      es.onerror = () => {
        setConn({ status: "reconnecting" });
        es?.close();
        retry = setTimeout(connect, 5000);
      };
      (Object.keys(INVALIDATIONS) as StreamEventKind[]).forEach((kind) =>
        es?.addEventListener(kind, (m) => handle({ kind, at: new Date().toISOString(), payload: JSON.parse((m as MessageEvent).data || "{}") })),
      );
    };
    connect();
    return () => {
      clearTimeout(retry);
      es?.close();
    };
  }, [enabled, qc, setConn]);
}
