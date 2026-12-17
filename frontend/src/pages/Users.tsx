import { useState } from 'react'
import type { FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Plus, Pencil, Trash2, Inbox } from 'lucide-react'
import { api } from '../api/client'
import type { User } from '../lib/types'
import { initials } from '../lib/name'
import Modal from '../components/Modal'
import PageHeader from '../components/PageHeader'
import { useAuth } from '../auth/AuthContext'

type FormState = { name: string; username: string; password: string; is_admin: boolean; active: boolean }
const empty: FormState = { name: '', username: '', password: '', is_admin: false, active: true }

export default function UsersPage() {
  const qc = useQueryClient()
  const { user: me } = useAuth()
  const { data, isLoading } = useQuery({
    queryKey: ['users'],
    queryFn: () => api.get<{ items: User[] }>('/api/users'),
  })

  const [open, setOpen] = useState(false)
  const [editing, setEditing] = useState<User | null>(null)
  const [form, setForm] = useState<FormState>(empty)
  const [error, setError] = useState<string | null>(null)

  function openNew() {
    setEditing(null)
    setForm(empty)
    setError(null)
    setOpen(true)
  }

  function openEdit(u: User) {
    setEditing(u)
    setForm({ name: u.name, username: u.username, password: '', is_admin: u.is_admin, active: u.active })
    setError(null)
    setOpen(true)
  }

  const save = useMutation({
    mutationFn: async () => {
      if (editing) {
        const payload: Record<string, unknown> = {
          name: form.name,
          username: form.username,
          is_admin: form.is_admin,
          active: form.active,
        }
        if (form.password) payload.password = form.password
        return api.put(`/api/users/${editing.id}`, payload)
      }
      return api.post('/api/users', form)
    },
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ['users'] })
      setOpen(false)
    },
    onError: (e: any) => setError(e.message || 'Erro ao salvar.'),
  })

  const remove = useMutation({
    mutationFn: async (id: number) => api.del(`/api/users/${id}`),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ['users'] })
    },
    onError: (e: any) => alert(e.message || 'Erro ao excluir.'),
  })

  const items = data?.items ?? []

  return (
    <div className="space-y-4">
      <PageHeader
        title="Usuários"
        subtitle="Quem pode acessar o Meu Financeiro."
        actions={
          <button onClick={openNew} className="btn btn-primary">
            <Plus size={16} /> Novo usuário
          </button>
        }
      />

      <div className="card overflow-hidden">
        {isLoading ? (
          <div className="divide-y divide-[var(--line)]">
            {[0, 1, 2].map((i) => (
              <div key={i} className="flex items-center gap-3 p-4">
                <div className="skeleton h-10 w-10 rounded-full" />
                <div className="flex-1 space-y-2">
                  <div className="skeleton h-3.5 w-32" />
                  <div className="skeleton h-3 w-24" />
                </div>
              </div>
            ))}
          </div>
        ) : items.length === 0 ? (
          <div className="flex flex-col items-center gap-3 px-4 py-12 text-center">
            <div className="grid h-12 w-12 place-items-center rounded-2xl bg-[var(--surface-2)] text-[var(--faint)]">
              <Inbox size={24} />
            </div>
            <p className="text-sm font-medium">Nenhum usuário encontrado.</p>
          </div>
        ) : (
          <div className="divide-y divide-[var(--line)]">
            {items.map((u) => (
              <div key={u.id} className="flex items-center gap-3 p-4 transition-colors hover:bg-[var(--surface-2)]/70">
                <div className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-[var(--brand-soft)] text-xs font-bold text-[var(--brand)]">
                  {initials(u.name)}
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="truncate text-sm font-semibold">{u.name}</span>
                    <span className="text-xs text-[var(--muted)]">@{u.username}</span>
                    {u.id === me?.id && <span className="pill pill-info">Você</span>}
                    {u.is_admin && <span className="pill pill-brand">Admin</span>}
                    {!u.active && <span className="pill pill-neutral">Inativo</span>}
                  </div>
                </div>
                <div className="flex shrink-0 items-center">
                  <button onClick={() => openEdit(u)} className="icon-btn" title="Editar" aria-label="Editar">
                    <Pencil size={16} />
                  </button>
                  <button
                    onClick={() => {
                      if (confirm(`Excluir "${u.name}"?`)) remove.mutate(u.id)
                    }}
                    className="icon-btn icon-btn-danger disabled:opacity-40"
                    title="Excluir"
                    aria-label="Excluir"
                    disabled={u.id === me?.id}
                  >
                    <Trash2 size={16} />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      <Modal title={editing ? 'Editar usuário' : 'Novo usuário'} open={open} onClose={() => setOpen(false)}>
        <form className="space-y-4" onSubmit={(e: FormEvent) => { e.preventDefault(); save.mutate() }}>
          <div>
            <label className="label" htmlFor="user-name">Nome</label>
            <input
              id="user-name"
              className="input"
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              placeholder="Nome completo"
              required
            />
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="label" htmlFor="user-username">Usuário (login)</label>
              <input
                id="user-username"
                className="input"
                value={form.username}
                onChange={(e) => setForm({ ...form, username: e.target.value })}
                autoCapitalize="none"
                placeholder="ex.: maria"
                required
              />
            </div>
            <div>
              <label className="label" htmlFor="user-password">
                {editing ? 'Nova senha (opcional)' : 'Senha'}
              </label>
              <input
                id="user-password"
                type="password"
                className="input"
                value={form.password}
                onChange={(e) => setForm({ ...form, password: e.target.value })}
                autoComplete="new-password"
                placeholder={editing ? 'Deixe em branco para manter' : 'Mínimo 6 caracteres'}
                required={!editing}
                minLength={6}
              />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <label className="flex cursor-pointer items-start gap-2.5 rounded-xl border border-[var(--line)] bg-[var(--surface-2)] px-3 py-2.5">
              <input
                type="checkbox"
                className="mt-0.5"
                checked={form.is_admin}
                onChange={(e) => setForm({ ...form, is_admin: e.target.checked })}
              />
              <span>
                <span className="block text-sm font-medium">Administrador</span>
                <span className="block text-[11px] text-[var(--muted)]">Pode gerenciar usuários.</span>
              </span>
            </label>
            <label className="flex cursor-pointer items-start gap-2.5 rounded-xl border border-[var(--line)] bg-[var(--surface-2)] px-3 py-2.5">
              <input
                type="checkbox"
                className="mt-0.5"
                checked={form.active}
                onChange={(e) => setForm({ ...form, active: e.target.checked })}
              />
              <span>
                <span className="block text-sm font-medium">Ativo</span>
                <span className="block text-[11px] text-[var(--muted)]">Pode entrar no sistema.</span>
              </span>
            </label>
          </div>

          {error && <div className="alert-error">{error}</div>}

          <div className="flex justify-end gap-3 pt-2">
            <button type="button" onClick={() => setOpen(false)} className="btn btn-secondary">Cancelar</button>
            <button type="submit" disabled={save.isPending} className="btn btn-primary">
              {save.isPending ? 'Salvando...' : 'Salvar'}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  )
}
