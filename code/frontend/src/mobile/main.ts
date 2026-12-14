import { createApp } from 'vue'
import { createPinia } from 'pinia'

import MobileApp from './App.vue'
import router from './router'
import { bindAudioGestures } from '../audio/audioManager'
import { initSoundPrefs } from '../audio/soundPrefs'
import { installViewportHeight } from './composables/useViewportHeight'
// 主题（色板、按钮、毡面面板）与桌面共用一份；mobile.css 只做移动端增量覆盖（05 §4.9）
import '../styles/main.css'
import './styles/mobile.css'

// 视口高度锁定：必须在 mount 之前写入 --app-vh，首帧就按稳定高度排版
installViewportHeight()
// 音效：先读 localStorage（首屏即时生效），登录后由服务端偏好覆盖（08 §5）
initSoundPrefs()
// 首次用户手势解锁 AudioContext，未解锁前不播放、不打断
bindAudioGestures()

createApp(MobileApp).use(createPinia()).use(router).mount('#app')
