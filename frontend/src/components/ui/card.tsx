import { forwardRef } from "react";
import { cn } from "@/lib/utils";

export const Card = forwardRef<HTMLDivElement, React.HTMLAttributes<HTMLDivElement> & { tone?: "sand" | "white" }>(
  ({ className, tone = "sand", ...props }, ref) => (
    <div
      ref={ref}
      className={cn(
        "rounded-card border border-stone shadow-card",
        tone === "sand" ? "bg-sand" : "bg-white",
        className,
      )}
      {...props}
    />
  ),
);
Card.displayName = "Card";

export function CardHeader({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("flex items-start justify-between gap-3 px-5 pt-5", className)} {...props} />;
}

export function CardTitle({ className, ...props }: React.HTMLAttributes<HTMLHeadingElement>) {
  return <h3 className={cn("text-[18px] leading-[26px] font-semibold text-maroon", className)} {...props} />;
}

export function CardDescription({ className, ...props }: React.HTMLAttributes<HTMLParagraphElement>) {
  return <p className={cn("text-sm text-ink-muted", className)} {...props} />;
}

export function CardBody({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("px-5 py-4", className)} {...props} />;
}

export function CardFooter({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("flex items-center justify-end gap-2 px-5 pb-5", className)} {...props} />;
}

/** Deck-style stage header: gradient band with white SemiBold text (>= 20px). */
export function StageHeader({
  gradient = "red-maroon",
  className,
  ...props
}: React.HTMLAttributes<HTMLDivElement> & { gradient?: "orange-red" | "red-maroon" | "maroon-deep" }) {
  const g = { "orange-red": "bg-gradient-orange-red", "red-maroon": "bg-gradient-red-maroon", "maroon-deep": "bg-gradient-maroon-deep" }[gradient];
  return <div className={cn(g, "rounded-t-card px-5 py-3 text-[20px] font-semibold text-white", className)} {...props} />;
}
