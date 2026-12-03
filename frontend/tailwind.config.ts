import type { Config } from "tailwindcss";
import { colors, fonts, radii, shadows } from "./src/styles/tokens";

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: { ...colors, transparent: "transparent", current: "currentColor" },
      fontFamily: { sans: [...fonts.sans] },
      borderRadius: radii,
      boxShadow: shadows,
    },
  },
} satisfies Config;
