/**
 * G10X design tokens: the only file allowed to contain raw colour values (test: tokens.test.ts).
 * Brand values come from the G10X deck theme. Orange is never used for small text.
 */
export const colors = {
  red: "#D3072A",
  orange: "#F0500A",
  maroon: "#5A0A03",
  "maroon-deep": "#470000",
  ink: "#202020",
  "ink-muted": "#5C5650",
  canvas: "#F5F3F1",
  sand: "#F2EFE9",
  "sand-deep": "#E9E3D9",
  stone: "#CFC5B7",
  "stone-deep": "#A99D8C",
  white: "#FFFFFF",
  success: "#1E9E5A",
  /** AA-safe text variant of success (success itself is 3.4:1 on white). */
  "success-ink": "#14733F",
  info: "#2F6DB5",
  /** Medium severity / needs information / at risk; AA on sand and white. */
  amber: "#8A5300",
  "red-tint": "#FBE7EA",
  "orange-tint": "#FDEDE4",
  "amber-tint": "#FAF0DC",
  "success-tint": "#E2F3E9",
  "info-tint": "#E6EEF8",
  /** Light accents for small text and icons on the maroon hero (AA on maroon-deep). */
  "success-soft": "#9BE6B8",
  "amber-soft": "#FFD18A",
  "orange-soft": "#FFB27A",
  overlay: "rgba(32, 32, 32, 0.45)",
} as const;

export type ColorToken = keyof typeof colors;

export const gradients = {
  /** Stage headers and banners, from the deck. */
  "orange-red": `linear-gradient(100deg, ${colors.orange} 0%, ${colors.red} 100%)`,
  "red-maroon": `linear-gradient(100deg, ${colors.red} 0%, ${colors.maroon} 100%)`,
  "maroon-deep": `linear-gradient(100deg, ${colors.maroon} 0%, ${colors["maroon-deep"]} 100%)`,
  brand: `linear-gradient(135deg, ${colors.orange} 0%, ${colors.red} 45%, ${colors["maroon-deep"]} 100%)`,
} as const;

export const radii = { card: "16px", button: "12px", input: "10px", chip: "9999px" } as const;

export const shadows = {
  card: "0 1px 2px rgba(32, 32, 32, 0.06)",
  raised: "0 8px 24px rgba(71, 0, 0, 0.10), 0 1px 2px rgba(32, 32, 32, 0.06)",
  drawer: "-16px 0 48px rgba(32, 32, 32, 0.18)",
} as const;

export const fonts = {
  sans: ["Manrope Variable", "Manrope", "Segoe UI", "system-ui", "sans-serif"],
} as const;

export const motion = { fast: "150ms", base: "200ms", ease: "cubic-bezier(0.2, 0, 0, 1)" } as const;

/** Pairs that must meet WCAG AA (4.5:1) for body text; checked by tokens.test.ts. */
export const contrastPairsAA: Array<[ColorToken, ColorToken]> = [
  ["ink", "canvas"],
  ["ink", "sand"],
  ["ink", "white"],
  ["ink-muted", "white"],
  ["ink-muted", "sand"],
  ["maroon", "sand"],
  ["maroon", "white"],
  ["red", "white"],
  ["white", "red"],
  ["white", "maroon"],
  ["info", "white"],
  ["amber", "white"],
  ["amber", "sand"],
  ["amber", "amber-tint"],
  ["success-ink", "white"],
  ["success-ink", "success-tint"],
  ["red", "red-tint"],
  ["info", "info-tint"],
];
