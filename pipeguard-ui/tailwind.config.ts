import type { Config } from 'tailwindcss';

export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  darkMode: 'class',
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', 'Geist', '-apple-system', 'BlinkMacSystemFont', 'sans-serif'],
        mono: ['JetBrains Mono', 'Fira Code', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
      colors: {
        canvas: '#0A0A0B',
        surface: '#111113',
        elevated: '#17171A',
        code: '#0D0D0F',
        line: {
          subtle: '#1F1F23',
          default: '#2C2C32',
          focus: '#4A4A54',
        },
        ink: {
          primary: '#EDEDEF',
          secondary: '#9B9BA3',
          muted: '#63636B',
        },
        signal: {
          positive: '#10B981',
          positiveInk: '#34D399',
          attention: '#E5A00D',
          attentionInk: '#F5B841',
          danger: '#E5484D',
          dangerInk: '#FF6369',
        },
      },
    },
  },
  plugins: [],
} satisfies Config;
