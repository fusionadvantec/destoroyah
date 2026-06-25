/** @type {import('tailwindcss').Config} */
export default {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        brand: { 50: "#e6f1fb", 100: "#b5d4f4", 500: "#378add", 700: "#185fa5", 900: "#0c3d6e" },
        critical: "#e24b4a",
        high: "#ef9f27",
        medium: "#f5c842",
        low: "#639922",
      },
      fontFamily: {
        mono: ["JetBrains Mono", "Fira Code", "monospace"],
      },
    },
  },
  plugins: [],
};
