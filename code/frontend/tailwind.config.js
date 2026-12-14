/** @type {import('tailwindcss').Config} */
import animate from 'tailwindcss-animate'

export default {
  content: ['./index.html', './mobile.html', './src/**/*.{vue,js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        // 05 §2.1：深绿毡面 + 米白牌面 + 金色描边
        felt: {
          950: '#071A12',
          900: '#0A2419',
          800: '#0F3D2E',
          700: '#123A2B',
          600: '#1A5C46',
          500: '#227357'
        },
        gold: {
          50: '#FBF6EA',
          100: '#F0E4C8',
          300: '#DCC08A',
          400: '#C9A063',
          500: '#B8873F',
          600: '#96682C'
        },
        cream: {
          50: '#FFFDF7',
          100: '#F7F3E8',
          200: '#EFE7D3',
          300: '#E0D4B8'
        },
        ink: {
          900: '#141C18',
          800: '#1F2A24',
          600: '#3C4A42',
          400: '#6B7A72',
          300: '#A8BFB4'
        },
        vermilion: {
          500: '#C0392B',
          400: '#D9534F'
        },
        jade: {
          500: '#2E7D5B',
          400: '#3B9E72'
        },
        amber: {
          400: '#E8A33D'
        },
        // 本族专用：好友群徽标 / 客队观战徽标
        group: '#6C8EBF',
        guest: '#9B7EBD'
      },
      fontFamily: {
        sans: ['"Noto Sans SC"', '"PingFang SC"', '"Microsoft YaHei"', 'system-ui', 'sans-serif'],
        num: ['"Noto Serif SC"', 'Georgia', 'serif']
      },
      fontSize: {
        '5xl': ['48px', '1.1']
      },
      borderRadius: {
        table: '28px'
      },
      boxShadow: {
        table: '0 40px 90px -30px rgba(0, 0, 0, 0.75)',
        card: '0 2px 0 rgba(0,0,0,0.18), 0 6px 12px -6px rgba(0,0,0,0.45)',
        gold: '0 0 0 1px rgba(201,160,99,0.45), 0 12px 30px -12px rgba(201,160,99,0.35)'
      },
      keyframes: {
        breathe: {
          '0%, 100%': { boxShadow: '0 0 0 0 rgba(201,160,99,0.55)' },
          '50%': { boxShadow: '0 0 0 8px rgba(201,160,99,0)' }
        },
        riseIn: {
          from: { opacity: '0', transform: 'translateY(14px) scale(0.97)' },
          to: { opacity: '1', transform: 'translateY(0) scale(1)' }
        },
        slideUp: {
          from: { opacity: '0', transform: 'translateY(24px)' },
          to: { opacity: '1', transform: 'translateY(0)' }
        },
        shake: {
          '0%, 100%': { transform: 'translateX(0)' },
          '25%': { transform: 'translateX(-6px)' },
          '75%': { transform: 'translateX(6px)' }
        },
        deal: {
          from: { opacity: '0', transform: 'translateY(-10px) scale(0.94)' },
          to: { opacity: '1', transform: 'translateY(0) scale(1)' }
        }
      },
      animation: {
        breathe: 'breathe 2.4s ease-in-out infinite',
        riseIn: 'riseIn 0.28s ease-out both',
        slideUp: 'slideUp 0.24s ease-out both',
        shake: 'shake 0.3s ease-in-out',
        deal: 'deal 0.18s ease-out both'
      }
    }
  },
  plugins: [animate]
}
