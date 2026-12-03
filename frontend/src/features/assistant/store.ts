import { useEffect } from "react";
import { create } from "zustand";

export interface AssistantAnchor {
  kind: "proposal" | "task" | "situation";
  id: string;
  title: string;
}

interface AssistantState {
  open: boolean;
  anchor: AssistantAnchor | null;
  pageAnchor: AssistantAnchor | null;
  autoRun: boolean;
  openWith: (anchor: AssistantAnchor, autoRun?: boolean) => void;
  openForPage: () => void;
  close: () => void;
  setPageAnchor: (a: AssistantAnchor | null) => void;
}

export const useAssistant = create<AssistantState>((set, get) => ({
  open: false,
  anchor: null,
  pageAnchor: null,
  autoRun: false,
  openWith: (anchor, autoRun = false) => set({ open: true, anchor, autoRun }),
  openForPage: () => {
    const a = get().pageAnchor;
    if (a) set({ open: true, anchor: a, autoRun: a.kind !== "task" });
  },
  close: () => set({ open: false }),
  setPageAnchor: (pageAnchor) => set({ pageAnchor }),
}));

/** Pages declare what LumiX is anchored to; without an anchor "Ask LumiX" is disabled. */
export function usePageAnchor(anchor: AssistantAnchor | null) {
  const set = useAssistant((s) => s.setPageAnchor);
  const key = anchor ? `${anchor.kind}:${anchor.id}:${anchor.title}` : "";
  useEffect(() => {
    set(anchor);
    return () => set(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, set]);
}
