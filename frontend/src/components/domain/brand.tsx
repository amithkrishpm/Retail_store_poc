import { cn } from "@/lib/utils";

/** G10X logo from the deck's slide master (public/brand). */
export function Logo({ variant = "full", className }: { variant?: "full" | "white" | "mark"; className?: string }) {
  const src = { full: "/brand/g10x-logo.svg", white: "/brand/g10x-logo-white.svg", mark: "/brand/g10x-mark.svg" }[variant];
  return <img src={src} alt="G10X" className={cn("select-none", className)} draggable={false} />;
}

export function ConfidentialFooter({ demo, className }: { demo?: boolean; className?: string }) {
  return (
    <footer className={cn("px-6 pb-4 pt-6", className)}>
      <div className="divider-dotted" aria-hidden />
      <div className="relative mt-3 flex items-center justify-center text-[13px] font-semibold uppercase tracking-[0.08em] text-ink-muted">
        Confidential
        {demo && (
          <span className="absolute right-0 rounded-chip border border-stone bg-white px-2.5 py-0.5 text-[12px] font-semibold normal-case tracking-normal text-maroon">
            Synthetic demo
          </span>
        )}
      </div>
    </footer>
  );
}

export function DemoBar() {
  return (
    <div className="flex h-6 items-center justify-center bg-maroon text-[12px] font-semibold tracking-[0.04em] text-white" role="note">
      Demo mode · Synthetic data
    </div>
  );
}
