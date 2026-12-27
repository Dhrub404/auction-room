/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        arena: {
          950: "#070B14",
          900: "#0D1322",
          800: "#151E32",
          700: "#1E2A45",
        },
        gold: {
          400: "#FBBF24",
          500: "#F59E0B",
        },
      },
    },
  },
  plugins: [],
};
