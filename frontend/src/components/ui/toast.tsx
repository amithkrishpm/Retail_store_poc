import * as T from "@radix-ui/react-toast";
import { CheckCircle2, Info, TriangleAlert, X } from "lucide-react";
import { create } from "zustand";
import { cn } from "@/lib/utils";

type ToastTone = "success" | "info" | "warn";
interface ToastItem {
  id: number;
  title: string;
  body?: string;
  tone: ToastTone;
}

const useToasts = create<{ items: ToastItem[]; push: (t: Omit<ToastItem, "id">) => void; remove: (id: number) => void }>((set) => ({
  items: [],
  push: (t) => set((s) => ({ items: [...s.items, { ...t, id: Date.now() + Math.random() }] })),
  remove: (id) => set((s) => ({ items: s.items.filter((i) => i.id !== id) })),
}));

export const toast = (t: Omit<ToastItem, "id">) => useToasts.getState().push(t);

const ICON = { success: CheckCircle2, info: Info, warn: TriangleAlert };
const TONE = { success: "text-success", info: "text-info", warn: "text-amber" };

export function Toaster() {
  const { items, remove } = useToasts();
  return (
    <T.Provider swipeDirection="right" duration={5000}>
      {items.map((t) => {
        const Icon = ICON[t.tone];
        return (
          <T.Root
            key={t.id}
            onOpenChange={(o) => !o && remove(t.id)}
            className="flex w-[360px] max-w-[calc(100vw-32px)] items-start gap-3 rounded-card border border-stone bg-white p-4 shadow-raised"
          >
            <Icon className={cn("mt-0.5 size-5 shrink-0", TONE[t.tone])} aria-hidden />
            <div className="min-w-0 flex-1">
              <T.Title className="text-[15px] font-semibold text-ink">{t.title}</T.Title>
              {t.body && <T.Description className="mt-0.5 text-sm text-ink-muted">{t.body}</T.Description>}
            </div>
            <T.Close className="grid size-8 place-items-center rounded-button text-ink-muted hover:bg-sand" aria-label="Dismiss">
              <X className="size-4" />
            </T.Close>
          </T.Root>
        );
      })}
      <T.Viewport className="fixed bottom-4 right-4 z-[70] flex flex-col gap-2 outline-none" />
    </T.Provider>
  );
}
