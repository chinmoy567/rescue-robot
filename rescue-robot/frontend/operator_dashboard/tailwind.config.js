/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        // Situation-room palette. Not your usual SaaS slate.
        ink:       "#0B0D10",      // deepest background
        panel:     "#14181D",      // card background
        panelHi:   "#1B2026",      // hover / raised
        rule:      "#22282F",      // hairline dividers
        bone:      "#E8E2D3",      // primary text (warm white)
        dust:      "#A89F8C",      // secondary text
        mute:      "#6B6558",      // tertiary
        ember:     "#FF6B35",      // danger accent
        amber:     "#F4A523",      // warning accent
        jade:      "#7DB86F",      // healthy accent
        ice:       "#6EA8C8",      // info accent
      },
      fontFamily: {
        display: ['"Fraunces"', "Georgia", "serif"],
        sans:    ['"IBM Plex Sans"', "-apple-system", "system-ui", "sans-serif"],
        mono:    ['"IBM Plex Mono"', "Menlo", "ui-monospace", "monospace"],
      },
      boxShadow: {
        panel: "0 1px 0 0 rgba(232, 226, 211, 0.04) inset, 0 12px 40px -12px rgba(0,0,0,0.7)",
      },
      animation: {
        "pulse-soft": "pulse 2.4s cubic-bezier(0.4,0,0.6,1) infinite",
      },
    },
  },
  plugins: [],
};
