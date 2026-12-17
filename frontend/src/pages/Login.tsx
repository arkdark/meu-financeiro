import { useState } from 'react'
import type { FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { User, Lock, Eye, EyeOff } from 'lucide-react'
import { useAuth } from '../auth/AuthContext'
import ThemeToggle from '../components/ThemeToggle'

export default function LoginPage() {
  const { login } = useAuth()
  const nav = useNavigate()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    setError(null)
    setLoading(true)
    try {
      await login(username.trim(), password)
      nav('/', { replace: true })
    } catch (err: any) {
      setError(err?.message || 'Não foi possível entrar.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="relative flex min-h-screen items-center justify-center overflow-hidden bg-[var(--bg)] px-4 py-10">
      <div className="login-glow pointer-events-none absolute -top-36 left-1/2 h-96 w-[42rem] -translate-x-1/2 rounded-full blur-3xl" />
      <div className="absolute right-4 top-4 z-10">
        <ThemeToggle />
      </div>

      <div className="relative w-full max-w-sm">
        <div className="mb-7 text-center">
          <img src="/logo.png" alt="Meu Financeiro" className="mx-auto mb-4 h-16 w-16 object-contain drop-shadow-sm" />
          <h1 className="text-2xl font-bold tracking-tight">Meu Financeiro</h1>
          <p className="mt-1.5 text-sm text-[var(--muted)]">Entre para acompanhar as finanças da casa.</p>
        </div>

        <form onSubmit={onSubmit} className="card space-y-4 p-6">
          <div>
            <label className="label" htmlFor="login-username">Usuário</label>
            <div className="relative">
              <User size={16} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[var(--faint)]" />
              <input
                id="login-username"
                className="input pl-9"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                autoComplete="username"
                autoCapitalize="none"
                placeholder="Seu usuário"
                required
              />
            </div>
          </div>

          <div>
            <label className="label" htmlFor="login-password">Senha</label>
            <div className="relative">
              <Lock size={16} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[var(--faint)]" />
              <input
                id="login-password"
                type={showPassword ? 'text' : 'password'}
                className="input pl-9 pr-11"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoComplete="current-password"
                placeholder="Sua senha"
                required
              />
              <button
                type="button"
                onClick={() => setShowPassword((v) => !v)}
                className="icon-btn absolute right-1 top-1/2 -translate-y-1/2"
                aria-label={showPassword ? 'Ocultar senha' : 'Mostrar senha'}
                title={showPassword ? 'Ocultar senha' : 'Mostrar senha'}
              >
                {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
              </button>
            </div>
          </div>

          {error && <div className="alert-error">{error}</div>}

          <button type="submit" disabled={loading} className="btn btn-primary w-full py-2.5">
            {loading ? 'Entrando...' : 'Entrar'}
          </button>
        </form>

        <p className="mt-6 text-center text-xs text-[var(--muted)]">Acesso restrito aos membros da casa.</p>
      </div>
    </div>
  )
}
