import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative, sep } from "node:path";

export const SRC = join(__dirname, "..");

/** UI source files: everything under src/ except mock API data, tests and the token file. */
export function uiSourceFiles(exts = [".ts", ".tsx", ".css"]): { path: string; text: string }[] {
  const out: { path: string; text: string }[] = [];
  const walk = (dir: string) => {
    for (const name of readdirSync(dir)) {
      const full = join(dir, name);
      const rel = relative(SRC, full).split(sep).join("/");
      if (statSync(full).isDirectory()) {
        if (rel === "mocks" || rel === "test") continue;
        walk(full);
      } else if (exts.some((e) => name.endsWith(e)) && !name.endsWith(".test.ts") && !name.endsWith(".test.tsx") && rel !== "styles/tokens.ts") {
        out.push({ path: rel, text: readFileSync(full, "utf8") });
      }
    }
  };
  walk(SRC);
  return out;
}
