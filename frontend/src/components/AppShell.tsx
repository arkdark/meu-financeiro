import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { LayoutDashboard, ArrowLeftRight, WalletCards, Users, LogOut, Plus, FileText, MessageSquare } from 'lucide-react'
import { useAuth } from '../auth/AuthContext'
import { initials } from '../lib/name'
import ThemeToggle from './ThemeToggle'
import InstallButton from '../pwa/InstallButton'

type Tab = {
  to: string
  end?: boolean
  label: string
  short: string
  icon: typeof LayoutDashboard
}

export default function AppShell() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()

  const tabs: Tab[] = [
    { to: '/', end: true, label: 'Dashboard', short: 'Início', icon: LayoutDashboard },
    { to: '/movimentacoes', label: 'Movimentações', short: 'Lançar', icon: ArrowLeftRight },
    { to: '/contas', label: 'Contas caixa', short: 'Contas', icon: WalletCards },
    { to: '/relatorios', label: 'Relatórios', short: 'Relat.', icon: FileText },
    { to: '/chat', label: 'Chat IA', short: 'Chat', icon: MessageSquare },
    ...(user?.is_admin ? [{ to: '/usuarios', label: 'Usuários', short: 'Usuários', icon: Users }] : []),
  ]

  function renderMobileTab(t: Tab) {
    const Icon = t.icon
    return (
      <NavLink
        key={t.to}
        to={t.to}
        end={t.end}
        className={({ isActive }) =>
          `flex min-w-0 flex-col items-center gap-0.5 px-1 py-1 text-[10px] font-medium transition-colors ${
            isActive ? 'text-[var(--brand)]' : 'text-[var(--muted)] hover:text-[var(--ink)]'
          }`
        }
      >
        <Icon size={20} />
        <span className="max-w-full truncate">{t.short}</span>
      </NavLink>
    )
  }

  const mobileSplit = Math.ceil(tabs.length / 2)
  const isChat = location.pathname.startsWith('/chat')

  return (
    <div
      className={
        isChat
          ? 'h-[100dvh] overflow-hidden bg-[var(--bg)]'
          : 'min-h-screen bg-[var(--bg)] pb-24 md:pb-0'
      }
    >
      <header className="glass sticky top-0 z-20 border-b border-[var(--line)]">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-3 px-4">
          <NavLink to="/" className="flex min-w-0 items-center gap-3">
            <img src="/logo.png" alt="Meu Financeiro" className="h-9 w-9 shrink-0 object-contain drop-shadow-sm" />
            <div className="min-w-0">
              <div className="truncate font-semibold leading-tight">Meu Financeiro</div>
              <div className="hidden text-[11px] text-[var(--muted)] sm:block">Controle da casa</div>
            </div>
          </NavLink>

          <nav className="hidden items-center gap-1 md:flex">
            {tabs.map((t) => {
              const Icon = t.icon
              return (
                <NavLink
                  key={t.to}
                  to={t.to}
                  end={t.end}
                  className={({ isActive }) =>
                    `inline-flex items-center gap-2 rounded-xl px-3 py-2 text-sm font-medium transition-colors ${
                      isActive
                        ? 'bg-[var(--brand-soft)] text-[var(--brand)]'
                        : 'text-[var(--muted)] hover:bg-[var(--surface-2)] hover:text-[var(--ink)]'
                    }`
                  }
                >
                  <Icon size={16} /> {t.label}
                </NavLink>
              )
            })}
          </nav>

          <div className="flex items-center gap-2">
            <div className="flex items-center gap-2.5">
              <div className="grid h-9 w-9 place-items-center rounded-full bg-[var(--brand-soft)] text-xs font-bold text-[var(--brand)]">
                {initials(user?.name || '')}
              </div>
              <div className="hidden text-left leading-tight sm:block">
                <div className="text-sm font-semibold">{user?.name}</div>
                <div className="text-[11px] text-[var(--muted)]">{user?.is_admin ? 'Administrador' : 'Usuário'}</div>
              </div>
            </div>
            <InstallButton />
            <ThemeToggle />
            <button onClick={() => void logout()} className="icon-btn" title="Sair" aria-label="Sair">
              <LogOut size={18} />
            </button>
          </div>
        </div>
      </header>

      <main className={isChat ? 'chat-main w-full overflow-hidden' : 'mx-auto max-w-6xl px-4 py-5 sm:py-6'}>
        <Outlet />
      </main>

      <nav className="glass fixed inset-x-0 bottom-0 z-30 border-t border-[var(--line)] pb-[env(safe-area-inset-bottom)] md:hidden">
        <div className="mx-auto flex h-[4.25rem] max-w-xl items-center px-1">
          <div className="flex flex-1 items-center justify-around gap-0.5">
            {tabs.slice(0, mobileSplit).map(renderMobileTab)}
          </div>

          <div className="flex w-16 shrink-0 items-center justify-center">
            <button
              onClick={() => navigate('/movimentacoes?novo=1')}
              className="fab"
              aria-label="Nova movimentação"
              title="Nova movimentação"
            >
              <Plus size={24} />
            </button>
          </div>

          <div className="flex flex-1 items-center justify-around gap-0.5">
            {tabs.slice(mobileSplit).map(renderMobileTab)}
          </div>
        </div>
      </nav>
    </div>
  )
}
