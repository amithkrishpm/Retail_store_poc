import * as D from "@radix-ui/react-dialog";
import { AnimatePresence, motion } from "framer-motion";
import { X } from "lucide-react";
import { cn } from "@/lib/utils";

/** Right-hand drawer (lead) or bottom sheet (associate), built on Radix Dialog. */
export function Sheet({
  open,
  onOpenChange,
  side = "right",
  title,
  description,
  children,
  className,
  headerExtra,
  modal = true,
}: {
  open: boolean;
  onOpenChange: (o: boolean) => void;
  side?: "right" | "bottom";
  title: React.ReactNode;
  description?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
  headerExtra?: React.ReactNode;
  modal?: boolean;
}) {
  const fromRight = side === "right";
  return (
    <D.Root open={open} onOpenChange={onOpenChange} modal={modal}>
      <AnimatePresence>
        {open && (
          <D.Portal forceMount>
            <D.Overlay asChild forceMount>
              <motion.div
                className="fixed inset-0 z-40 bg-overlay"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                transition={{ duration: 0.18 }}
              />
            </D.Overlay>
            <D.Content asChild forceMount>
              <motion.div
                className={cn(
                  "fixed z-50 flex flex-col bg-canvas shadow-drawer focus:outline-none",
                  fromRight ? "inset-y-0 right-0 w-full max-w-[440px] border-l border-stone" : "inset-x-0 bottom-0 max-h-[92dvh] rounded-t-[24px] border-t border-stone",
                  className,
                )}
                initial={fromRight ? { x: 48, opacity: 0 } : { y: 64, opacity: 0 }}
                animate={fromRight ? { x: 0, opacity: 1 } : { y: 0, opacity: 1 }}
                exit={fromRight ? { x: 48, opacity: 0 } : { y: 64, opacity: 0 }}
                transition={{ duration: 0.2, ease: [0.2, 0, 0, 1] }}
              >
                {!fromRight && <div className="mx-auto mt-2.5 h-1.5 w-12 rounded-chip bg-stone" aria-hidden />}
                <div className="flex items-start gap-3 border-b border-stone/70 px-5 py-4">
                  <div className="min-w-0 flex-1">
                    <D.Title className="text-[20px] font-semibold leading-7 text-maroon">{title}</D.Title>
                    {description ? (
                      <D.Description className="mt-0.5 text-sm text-ink-muted">{description}</D.Description>
                    ) : (
                      <D.Description className="sr-only">Panel</D.Description>
                    )}
                    {headerExtra}
                  </div>
                  <D.Close className="grid size-11 shrink-0 place-items-center rounded-button text-ink-muted hover:bg-sand-deep" aria-label="Close">
                    <X className="size-5" />
                  </D.Close>
                </div>
                <div className="scrollbar-thin flex-1 overflow-y-auto">{children}</div>
              </motion.div>
            </D.Content>
          </D.Portal>
        )}
      </AnimatePresence>
    </D.Root>
  );
}
