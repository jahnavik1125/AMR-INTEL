import type { Config } from "tailwindcss";

export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["Inter", "system-ui", "sans-serif"],
        display: ["Space Grotesk", "Inter", "system-ui", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "monospace"],
      },
      colors: {
        canvas: "rgb(var(--bg-canvas) / <alpha-value>)",
        surface: "rgb(var(--bg-surface) / <alpha-value>)",
        elevated: "rgb(var(--bg-elevated) / <alpha-value>)",
        ink: "rgb(var(--text-primary) / <alpha-value>)",
        muted: "rgb(var(--text-muted) / <alpha-value>)",
        line: "rgb(var(--border-subtle) / <alpha-value>)",
        accent: "rgb(var(--accent-primary) / <alpha-value>)",
        bio: "rgb(var(--accent-bio) / <alpha-value>)",
        risk: {
          critical: "#f43f5e",
          high: "#f59e0b",
          elevated: "#38bdf8",
          baseline: "#10b981",
        },
      },
      boxShadow: {
        glow: "0 0 28px -6px rgb(var(--accent-primary) / 0.32)",
        card: "0 8px 30px -12px rgb(0 0 0 / 0.35)",
      },
    },
  },
  plugins: [],
} satisfies Config;
