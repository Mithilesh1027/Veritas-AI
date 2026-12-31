/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        serif: ['"Newsreader"', "Georgia", "serif"],
        sans: ['"IBM Plex Sans"', "system-ui", "sans-serif"],
      },
      colors: {
        paper: "rgb(var(--paper) / <alpha-value>)",
        panel: "rgb(var(--panel) / <alpha-value>)",
        ink: "rgb(var(--ink) / <alpha-value>)",
        muted: "rgb(var(--muted) / <alpha-value>)",
        rule: "rgb(var(--rule) / <alpha-value>)",
        signal: "rgb(var(--signal) / <alpha-value>)",
        verdict: {
          supported: "rgb(var(--v-supported) / <alpha-value>)",
          refuted: "rgb(var(--v-refuted) / <alpha-value>)",
          insufficient: "rgb(var(--v-insufficient) / <alpha-value>)",
          conflicting: "rgb(var(--v-conflicting) / <alpha-value>)",
        },
      },
    },
  },
  plugins: [],
};
