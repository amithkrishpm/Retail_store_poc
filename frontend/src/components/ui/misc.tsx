import * as A from "@radix-ui/react-accordion";
import * as P from "@radix-ui/react-popover";
import * as RG from "@radix-ui/react-radio-group";
import * as T from "@radix-ui/react-tabs";
import * as TT from "@radix-ui/react-tooltip";
import { ChevronDown } from "lucide-react";
import { forwardRef } from "react";
import { cn } from "@/lib/utils";

// ------------------------------------------------------------------ Tooltip
export const TooltipProvider = TT.Provider;

export function Tooltip({ content, children, side = "top" }: { content: React.ReactNode; children: React.ReactNode; side?: TT.TooltipContentProps["side"] }) {
  if (!content) return <>{children}</>;
  return (
    <TT.Root delayDuration={200}>
      <TT.Trigger asChild>{children}</TT.Trigger>
      <TT.Portal>
        <TT.Content side={side} sideOffset={6} className="z-[60] max-w-[280px] rounded-[10px] bg-ink px-3 py-2 text-[13px] font-medium leading-5 text-white shadow-raised">
          {content}
          <TT.Arrow className="fill-ink" />
        </TT.Content>
      </TT.Portal>
    </TT.Root>
  );
}

// ------------------------------------------------------------------ Popover
export const Popover = P.Root;
export const PopoverTrigger = P.Trigger;
export function PopoverContent({ className, ...props }: P.PopoverContentProps) {
  return (
    <P.Portal>
      <P.Content
        sideOffset={8}
        align="end"
        className={cn("z-50 w-80 rounded-card border border-stone bg-white p-4 shadow-raised focus:outline-none", className)}
        {...props}
      />
    </P.Portal>
  );
}

// ------------------------------------------------------------------ Tabs
export const Tabs = T.Root;
export function TabsList({ className, ...props }: T.TabsListProps) {
  return <T.List className={cn("flex gap-1 border-b border-stone", className)} {...props} />;
}
export function TabsTrigger({ className, ...props }: T.TabsTriggerProps) {
  return (
    <T.Trigger
      className={cn(
        "relative -mb-px h-11 px-4 text-[15px] font-semibold text-ink-muted transition-colors hover:text-ink",
        "data-[state=active]:text-maroon data-[state=active]:after:absolute data-[state=active]:after:inset-x-3 data-[state=active]:after:bottom-0 data-[state=active]:after:h-[3px] data-[state=active]:after:rounded-chip data-[state=active]:after:bg-red",
        className,
      )}
      {...props}
    />
  );
}
export const TabsContent = T.Content;

// ------------------------------------------------------------------ Accordion
export const Accordion = A.Root;
export function AccordionItem({ className, ...props }: A.AccordionItemProps) {
  return <A.Item className={cn("border-b border-stone/70 last:border-b-0", className)} {...props} />;
}
export function AccordionTrigger({ className, children, ...props }: A.AccordionTriggerProps) {
  return (
    <A.Header>
      <A.Trigger
        className={cn("group flex min-h-12 w-full items-center gap-3 py-2 text-left text-[15px] font-semibold text-ink", className)}
        {...props}
      >
        {children}
        <ChevronDown className="ml-auto size-4 shrink-0 text-ink-muted transition-transform duration-200 group-data-[state=open]:rotate-180" aria-hidden />
      </A.Trigger>
    </A.Header>
  );
}
export function AccordionContent({ className, ...props }: A.AccordionContentProps) {
  return <A.Content className={cn("pb-3 text-sm text-ink-muted", className)} {...props} />;
}

// ------------------------------------------------------------------ Skeleton
export function Skeleton({ className }: { className?: string }) {
  return <div className={cn("animate-pulse rounded-[10px] bg-sand-deep", className)} aria-hidden />;
}

// ------------------------------------------------------------------ Inputs
export const Input = forwardRef<HTMLInputElement, React.InputHTMLAttributes<HTMLInputElement> & { invalid?: boolean }>(
  ({ className, invalid, ...props }, ref) => (
    <input
      ref={ref}
      aria-invalid={invalid || undefined}
      className={cn(
        "h-12 w-full rounded-input border bg-white px-3.5 text-base text-ink placeholder:text-ink-muted/70 transition-colors",
        invalid ? "border-red" : "border-stone hover:border-stone-deep focus:border-info",
        className,
      )}
      {...props}
    />
  ),
);
Input.displayName = "Input";

export const Textarea = forwardRef<HTMLTextAreaElement, React.TextareaHTMLAttributes<HTMLTextAreaElement> & { invalid?: boolean }>(
  ({ className, invalid, ...props }, ref) => (
    <textarea
      ref={ref}
      aria-invalid={invalid || undefined}
      className={cn(
        "min-h-24 w-full rounded-input border bg-white px-3.5 py-3 text-base text-ink placeholder:text-ink-muted/70",
        invalid ? "border-red" : "border-stone hover:border-stone-deep focus:border-info",
        className,
      )}
      {...props}
    />
  ),
);
Textarea.displayName = "Textarea";

export function Label({ className, ...props }: React.LabelHTMLAttributes<HTMLLabelElement>) {
  return <label className={cn("mb-1.5 block text-sm font-semibold text-ink", className)} {...props} />;
}

export function Select({ className, ...props }: React.SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select
      className={cn("h-11 w-full rounded-input border border-stone bg-white px-3 text-[15px] text-ink hover:border-stone-deep focus:border-info", className)}
      {...props}
    />
  );
}

// ------------------------------------------------------------------ Radio cards
export function RadioCards({
  value,
  onValueChange,
  options,
  name,
  large,
}: {
  value: string;
  onValueChange: (v: string) => void;
  options: { value: string; label: string; hint?: string }[];
  name: string;
  large?: boolean;
}) {
  return (
    <RG.Root value={value} onValueChange={onValueChange} aria-label={name} className="grid gap-2">
      {options.map((o) => (
        <RG.Item
          key={o.value}
          value={o.value}
          className={cn(
            "flex w-full items-center gap-3 rounded-button border bg-white px-4 text-left transition-colors",
            large ? "min-h-14 text-[17px]" : "min-h-12 text-[15px]",
            "border-stone hover:border-stone-deep data-[state=checked]:border-red data-[state=checked]:bg-red-tint",
          )}
        >
          <span className="grid size-5 shrink-0 place-items-center rounded-full border-2 border-stone-deep data-[state=checked]:border-red" aria-hidden>
            <RG.Indicator className="size-2.5 rounded-full bg-red" />
          </span>
          <span className="flex-1">
            <span className="block font-semibold text-ink">{o.label}</span>
            {o.hint && <span className="block text-sm text-ink-muted">{o.hint}</span>}
          </span>
        </RG.Item>
      ))}
    </RG.Root>
  );
}
