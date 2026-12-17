/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        // Deep clinical crimson for brand actions. With white text it keeps a
        // contrast ratio above 7:1.
        brand: {
          50: '#fdf2f4',
          100: '#fbe4e9',
          200: '#f6c9d4',
          300: '#eda1b4',
          400: '#e0708e',
          500: '#cd4767',
          600: '#b32a4c',
          700: '#941f3e',
          800: '#7a1a34',
          900: '#4c0f20',
        },
        ink: {
          400: '#94a3b8',
          500: '#64748b',
          600: '#475569',
          700: '#334155',
          800: '#1e293b',
          900: '#0f172a',
        },
        canvas: '#f6f7fb',
      },
      fontFamily: {
        sans: [
          'Inter',
          'ui-sans-serif',
          'system-ui',
          '-apple-system',
          'Segoe UI',
          'Roboto',
          'Helvetica Neue',
          'Arial',
          'sans-serif',
        ],
      },
      boxShadow: {
        card: '0 1px 2px rgba(15, 23, 42, 0.04), 0 12px 32px -20px rgba(15, 23, 42, 0.28)',
        lift: '0 2px 6px rgba(15, 23, 42, 0.06), 0 20px 48px -28px rgba(15, 23, 42, 0.4)',
      },
      maxWidth: {
        shell: '72rem',
      },
    },
  },
  plugins: [],
};
