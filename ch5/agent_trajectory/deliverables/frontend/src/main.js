import { createApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import router from './router/index.js'
import './styles/tokens.css'
import './styles/base.css'

const app = createApp(App)

app.config.errorHandler = (error) => {
  const name = error && error.name ? error.name : 'Error'
  const message = error && error.message ? error.message : String(error ?? '')
  // 仅输出错误摘要，不输出轨迹内容（见 design/05-frontend-design.md §9.1）
  console.error(`[Vue error] ${name}: ${message}`)
}

app.use(createPinia())
app.use(router)
app.mount('#app')
