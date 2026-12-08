import { useEffect } from "react";
import { create } from "zustand";

export interface AssistantAnchor {
  kind: "proposal" | "task" | "situation";
  id: string;
  title: string;
  /** "blocker" when the plan answers an associate's blocker, so LumiX suggests fitting questions. */
  scope?: "blocker";
}

export type PendingTurn =
  | { mode: "explain"; question: string }
  | { mode: "chat"; question: string };

interface AssistantState {
  dockOpen: boolean;
  anchor: AssistantAnchor | null;
  pageAnchor: AssistantAnchor | null;
  pendingTurn: PendingTurn | null;
  openWith: (anchor: AssistantAnchor, autoRun?: boolean) => void;
  openDock: (opts?: { question?: string }) => void;
  closeDock: () => void;
  consumePendingTurn: () => PendingTurn | null;
  setPageAnchor: (a: AssistantAnchor | null) => void;
}

export const useAssistant = create<AssistantState>((set, get) => ({
  dockOpen: false,
  anchor: null,
  pageAnchor: null,
  pendingTurn: null,
  openWith: (anchor, autoRun = false) => {
    const question =
      anchor.kind === "proposal"
        ? "Why this plan?"
        : anchor.kind === "situation"
          ? "Explain this situation"
          : "";
    set({
      dockOpen: true,
      anchor,
      pageAnchor: anchor,
      pendingTurn: autoRun && question ? { mode: "explain", question } : null,
    });
  },
  openDock: (opts) =>
    set({
      dockOpen: true,
      pendingTurn: opts?.question ? { mode: "chat", question: opts.question } : null,
    }),
  closeDock: () => set({ dockOpen: false, pendingTurn: null }),
  consumePendingTurn: () => {
    const p = get().pendingTurn;
    if (p) set({ pendingTurn: null });
    return p;
  },
  setPageAnchor: (pageAnchor) => set({ pageAnchor }),
}));

/** Pages declare what LumiX is anchored to for the context chip in the dock. */
export function usePageAnchor(anchor: AssistantAnchor | null) {
  const set = useAssistant((s) => s.setPageAnchor);
  const key = anchor ? `${anchor.kind}:${anchor.id}:${anchor.title}` : "";
  useEffect(() => {
    set(anchor);
    return () => set(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, set]);
}