import * as D from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import { cn } from "@/lib/utils";

export const Dialog = D.Root;
export const DialogTrigger = D.Trigger;
export const DialogClose = D.Close;

export function DialogContent({
  className,
  children,
  size = "md",
  hideClose,
  ...props
}: D.DialogContentProps & { size?: "sm" | "md" | "lg"; hideClose?: boolean }) {
  return (
    <D.Portal>
      <D.Overlay className="fixed inset-0 z-50 bg-overlay backdrop-blur-[2px]" />
      <D.Content
        className={cn(
          "fixed left-1/2 top-1/2 z-50 w-[calc(100vw-32px)] -translate-x-1/2 -translate-y-1/2 rounded-card border border-stone bg-white shadow-raised focus:outline-none",
          { sm: "max-w-[420px]", md: "max-w-[560px]", lg: "max-w-[760px]" }[size],
          className,
        )}
        {...props}
      >
        {children}
        {!hideClose && (
          <D.Close className="absolute right-3 top-3 grid size-10 place-items-center rounded-button text-ink-muted hover:bg-sand" aria-label="Close">
            <X className="size-5" />
          </D.Close>
        )}
      </D.Content>
    </D.Portal>
  );
}

export function DialogHeader({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("px-6 pt-6 pr-14", className)} {...props} />;
}
export function DialogTitle({ className, ...props }: D.DialogTitleProps) {
  return <D.Title className={cn("text-[22px] leading-7 font-semibold text-maroon", className)} {...props} />;
}
export function DialogDescription({ className, ...props }: D.DialogDescriptionProps) {
  return <D.Description className={cn("mt-1.5 text-[15px] text-ink-muted", className)} {...props} />;
}
export function DialogBody({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("px-6 py-4", className)} {...props} />;
}
export function DialogFooter({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("flex flex-wrap items-center justify-end gap-2 border-t border-stone/60 px-6 py-4", className)} {...props} />;
}
