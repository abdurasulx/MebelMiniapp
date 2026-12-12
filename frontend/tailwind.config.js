/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        ink: { 950: '#0b0d10', 900: '#111418', 850: '#161a1f', 800: '#1c2127', 700: '#262c34', 600: '#343b45', 500: '#4a525e', 400: '#6b7480', 300: '#9aa3ae', 200: '#c7cdd4', 100: '#e6e9ec' },
        accent: { 500: '#e0a458', 400: '#ebb877', 600: '#c98b3f' },
      },
      fontFamily: { sans: ['Inter', 'system-ui', 'sans-serif'] },
    },
  },
  plugins: [],
}
