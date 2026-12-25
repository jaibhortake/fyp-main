import axios from 'axios'

const api = axios.create({
  baseURL: '/api',
  timeout: 30_000,
})

// Attach JWT token on every request
api.interceptors.request.use((config) => {
  const token = localStorage.getItem('token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

// Redirect to login on 401
api.interceptors.response.use(
  (res) => res,
  (err) => {
    // A failed login attempt is a normal 401 – let the login form show the error.
    const isLoginCall = (err.config?.url || '').includes('/auth/token')
    if (err.response?.status === 401 && !isLoginCall) {
      localStorage.removeItem('token')
      if (window.location.pathname !== '/login') window.location.href = '/login'
    }
    return Promise.reject(err)
  },
)

export default api
