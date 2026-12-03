import { describe, expect, it } from "vitest";
import { colors, contrastPairsAA } from "@/styles/tokens";
import { uiSourceFiles } from "./source-files";

function luminance(hex: string) {
  const v = hex.replace("#", "");
  const [r, g, b] = [0, 2, 4].map((i) => parseInt(v.slice(i, i + 2), 16) / 255).map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)) as [number, number, number];
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a: string, b: string) {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x) as [number, number];
  return (hi + 0.05) / (lo + 0.05);
}

describe("design tokens", () => {
  it.each(contrastPairsAA)("%s on %s meets WCAG AA (4.5:1)", (fg, bg) => {
    expect(contrast(colors[fg], colors[bg])).toBeGreaterThanOrEqual(4.5);
  });

  it("orange is never used as a text colour (icons only)", () => {
    const textEl = /<(p|span|h\d|label|a|li|td|th|strong|em|dd|dt)\b[^>]*className="[^"]*\btext-orange\b(?!-)/;
    expect(uiSourceFiles([".tsx"]).filter((f) => textEl.test(f.text)).map((f) => f.path)).toEqual([]);
  });

  it("no raw colour values outside tokens.ts", () => {
    const raw = /#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(/;
    const offenders = uiSourceFiles()
      .filter((f) => f.path !== "styles/tokens.ts")
      .flatMap((f) =>
        f.text
          .split("\n")
          .map((line, i) => ({ line, i }))
          .filter(({ line }) => raw.test(line) && !line.trim().startsWith("//") && !line.trim().startsWith("*"))
          .map(({ i }) => `${f.path}:${i + 1}`),
      );
    expect(offenders).toEqual([]);
  });
});
