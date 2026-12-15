/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        // docs/UX-UI-Specification.md §2 visual direction
        ink: "#111315",
        inkdeep: "#07141E",
        accent: "#33A9F4",
        accentdark: "#168DE0",
        gold: "#E7A742",
        surface: "#F6F7F8",
      },
      fontFamily: {
        sans: [
          "Inter",
          "ui-sans-system",
          "system-ui",
          "-apple-system",
          "Segoe UI",
          "Roboto",
          "sans-serif",
        ],
      },
      boxShadow: {
        card: "0 1px 2px rgba(11,31,58,0.05), 0 8px 24px -12px rgba(11,31,58,0.12)",
        lift: "0 12px 32px -12px rgba(11,31,58,0.25)",
      },
    },
  },
  plugins: [],
};
