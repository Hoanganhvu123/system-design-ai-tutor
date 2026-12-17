/** @type {import('tailwindcss').Config} */
const alpha = (name) =>
  `color-mix(in srgb, var(${name}) calc(<alpha-value> * 100%), transparent)`;

export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: [
          "var(--font-sans)",
          "var(--font-hangul)",
          "PingFang SC",
          "Hiragino Sans GB",
          "Microsoft YaHei",
          "Noto Sans SC",
          "Source Han Sans SC",
          "system-ui",
          "sans-serif",
        ],
        mono: [
          "ui-monospace",
          "SFMono-Regular",
          "Menlo",
          "Monaco",
          "Consolas",
          '"Liberation Mono"',
          '"Courier New"',
          "var(--font-hangul)",
          "monospace",
        ],
        serif: [
          "var(--font-serif)",
          "var(--font-hangul)",
          "Songti SC",
          "STSong",
          "Noto Serif SC",
          "Source Han Serif SC",
          "SimSun",
          "Georgia",
          "serif",
        ],
      },
      colors: {
        border: alpha("--border"),
        input: alpha("--input"),
        ring: alpha("--ring"),
        background: alpha("--background"),
        foreground: alpha("--foreground"),
        primary: {
          DEFAULT: alpha("--primary"),
          foreground: alpha("--primary-foreground"),
        },
        secondary: {
          DEFAULT: alpha("--secondary"),
          foreground: alpha("--secondary-foreground"),
        },
        destructive: {
          DEFAULT: alpha("--destructive"),
          foreground: alpha("--destructive-foreground"),
        },
        muted: {
          DEFAULT: alpha("--muted"),
          foreground: alpha("--muted-foreground"),
        },
        accent: {
          DEFAULT: alpha("--accent"),
          foreground: alpha("--accent-foreground"),
        },
        popover: {
          DEFAULT: alpha("--popover"),
          foreground: alpha("--popover-foreground"),
        },
        card: {
          DEFAULT: alpha("--card"),
          foreground: alpha("--card-foreground"),
        },
        success: {
          DEFAULT: alpha("--success"),
          foreground: alpha("--success-foreground"),
          surface: alpha("--success-surface"),
        },
        warning: {
          DEFAULT: alpha("--warning"),
          foreground: alpha("--warning-foreground"),
          surface: alpha("--warning-surface"),
        },
        info: {
          DEFAULT: alpha("--info"),
          foreground: alpha("--info-foreground"),
          surface: alpha("--info-surface"),
        },
      },
      backgroundImage: {
        "gradient-radial": "radial-gradient(var(--tw-gradient-stops))",
        "gradient-conic":
          "conic-gradient(from 180deg at 50% 50%, var(--tw-gradient-stops))",
      },
    },
  },
  plugins: [],
};
