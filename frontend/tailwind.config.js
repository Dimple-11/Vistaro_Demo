/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        orbit: "#1E3A5F",
        lens: "#EC4899",
        dream: "#8B5CF6",
        leadmaster: "#14B8A6",
        storemanager: "#F97316",
        engagement: "#0EA5E9",
        sentinel: "#1E3A5F",
      },
    },
  },
  plugins: [],
};
