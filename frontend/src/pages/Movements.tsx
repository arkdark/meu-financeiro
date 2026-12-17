import { useEffect, useMemo, useState } from 'react'
import type { FormEvent } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Plus, Pencil, Trash2, Check, Search, Inbox } from 'lucide-react'
import { api } from '../api/client'
import type { CaixaAccount, Movement, User } from '../lib/types'
import { formatBRL, formatDateBR, currentMonth, toISODateInput } from '../lib/format'
import Modal from '../components/Modal'
import PageHeader from '../components/PageHeader'
import { useAuth } from '../auth/AuthContext'

type StatusFilter = 'todos' | 'realizada' | 'aberta'
type KindFilter = 'todos' | 'despesa' | 'receita'

const STATUS_OPTIONS: { value: StatusFilter; label: string }[] = [
  { value: 'todos', label: 'Todos' },
  { value: 'aberta', label: 'Em aberto' },
  { value: 'realizada', label: 'Realizadas' },
]

const KIND_OPTIONS: { value: KindFilter; label: string }[] = [
  { value: 'todos', label: 'Tudo' },
  { value: 'despesa', label: 'Despesas' },
  { value: 'receita', label: 'Receitas' },
]

type FormState = {
  caixa_account_id: string
  user_id: string
  description: string
  amount: string
  movement_date: string
  due_date: string
  is_realized: boolean
}

function emptyForm(userId?: number): FormState {
  const today = toISODateInput()
  return {
    caixa_account_id: '',
    user_id: userId ? String(userId) : '',
    description: '',
    amount: '',
    movement_date: today,
    due_date: today,
    is_realized: false,
  }
}

export default function MovementsPage() {
  const qc = useQueryClient()
  const { user: me } = useAuth()
  const [searchParams, setSearchParams] = useSearchParams()

  const [month, setMonth] = useState(currentMonth())
  const [status, setStatus] = useState<StatusFilter>('todos')
  const [kind, setKind] = useState<KindFilter>('todos')
  const [q, setQ] = useState('')
  const [open, setOpen] = useState(false)
  const [editing, setEditing] = useState<Movement | null>(null)
  const [form, setForm] = useState<FormState>(emptyForm(me?.id))
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (searchParams.get('novo') === '1') {
      setEditing(null)
      setForm(emptyForm(me?.id))
      setError(null)
      setOpen(true)
      const next = new URLSearchParams(searchParams)
      next.delete('novo')
      setSearchParams(next, { replace: true })
    }
  }, [searchParams, setSearchParams, me?.id])

  const { data: accountsData } = useQuery({
    queryKey: ['caixa-accounts'],
    queryFn: () => api.get<{ items: CaixaAccount[] }>('/api/caixa-accounts'),
  })
  const { data: usersData } = useQuery({
    queryKey: ['users'],
    queryFn: () => api.get<{ items: User[] }>('/api/users'),
    enabled: !!me?.is_admin,
  })

  const queryKey = ['movements', { month, status, kind, q }]
  const { data, isLoading } = useQuery({
    queryKey,
    queryFn: () => {
      const params = new URLSearchParams({ month })
      if (status !== 'todos') params.set('status', status)
      if (kind !== 'todos') params.set('kind', kind)
      if (q.trim()) params.set('q', q.trim())
      return api.get<{ items: Movement[] }>(`/api/movements?${params.toString()}`)
    },
  })

  const accounts = accountsData?.items ?? []
  const users = usersData?.items ?? (me ? [me] : [])

  const accountOptions = useMemo(() => {
    const list = accounts.filter((a) => a.active || String(a.id) === form.caixa_account_id)
    return {
      despesa: list.filter((a) => a.kind === 'despesa'),
      receita: list.filter((a) => a.kind === 'receita'),
    }
  }, [accounts, form.caixa_account_id])

  function openNew() {
    setEditing(null)
    setForm(emptyForm(me?.id))
    setError(null)
    setOpen(true)
  }

  function openEdit(m: Movement) {
    setEditing(m)
    setForm({
      caixa_account_id: String(m.caixa_account_id),
      user_id: String(m.user_id),
      description: m.description,
      amount: String(m.amount),
      movement_date: m.movement_date,
      due_date: m.due_date,
      is_realized: m.is_realized,
    })
    setError(null)
    setOpen(true)
  }

  const save = useMutation({
    mutationFn: async () => {
      const payload = {
        ...form,
        caixa_account_id: Number(form.caixa_account_id),
        user_id: Number(form.user_id || me?.id),
        amount: Number(form.amount.replace(',', '.')),
      }
      if (editing) return api.put(`/api/movements/${editing.id}`, payload)
      return api.post('/api/movements', payload)
    },
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ['movements'] })
      await qc.invalidateQueries({ queryKey: ['dashboard'] })
      setOpen(false)
    },
    onError: (e: any) => setError(e.message || 'Erro ao salvar.'),
  })

  const remove = useMutation({
    mutationFn: async (id: number) => api.del(`/api/movements/${id}`),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ['movements'] })
      await qc.invalidateQueries({ queryKey: ['dashboard'] })
    },
    onError: (e: any) => alert(e.message || 'Erro ao excluir.'),
  })

  const toggle = useMutation({
    mutationFn: async (m: Movement) => api.patch(`/api/movements/${m.id}/realized`, { is_realized: !m.is_realized }),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ['movements'] })
      await qc.invalidateQueries({ queryKey: ['dashboard'] })
    },
  })

  const items = data?.items ?? []

  const totals = useMemo(() => {
    return {
      receita: items.filter((m) => m.kind === 'receita').reduce((s, m) => s + m.amount, 0),
      despesa: items.filter((m) => m.kind === 'despesa').reduce((s, m) => s + m.amount, 0),
    }
  }, [items])

  const hasFilters = status !== 'todos' || kind !== 'todos' || q.trim() !== '' || month !== currentMonth()

  function clearFilters() {
    setMonth(currentMonth())
    setStatus('todos')
    setKind('todos')
    setQ('')
  }

  return (
    <div className="space-y-4">
      <PageHeader
        title="Movimentações"
        subtitle="Receitas e despesas organizadas por vencimento."
        actions={
          <button onClick={openNew} className="btn btn-primary hidden sm:inline-flex">
            <Plus size={16} /> Nova movimentação
          </button>
        }
      />

      <div className="card card-pad space-y-3">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-[170px_1fr]">
          <div>
            <label className="label" htmlFor="mov-month">Mês</label>
            <input id="mov-month" type="month" value={month} onChange={(e) => setMonth(e.target.value)} className="input" />
          </div>
          <div>
            <label className="label" htmlFor="mov-search">Buscar</label>
            <div className="relative">
              <Search size={16} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[var(--faint)]" />
              <input
                id="mov-search"
                value={q}
                onChange={(e) => setQ(e.target.value)}
                placeholder="Buscar por descrição..."
                className="input pl-9"
              />
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="seg" role="group" aria-label="Status">
            {STATUS_OPTIONS.map((opt) => (
              <button
                key={opt.value}
                type="button"
                className="seg-item"
                data-active={status === opt.value ? 'true' : 'false'}
                onClick={() => setStatus(opt.value)}
              >
                {opt.label}
              </button>
            ))}
          </div>
          <div className="seg" role="group" aria-label="Tipo">
            {KIND_OPTIONS.map((opt) => (
              <button
                key={opt.value}
                type="button"
                className="seg-item"
                data-active={kind === opt.value ? 'true' : 'false'}
                onClick={() => setKind(opt.value)}
              >
                {opt.label}
              </button>
            ))}
          </div>
          {hasFilters && (
            <button type="button" onClick={clearFilters} className="btn btn-ghost btn-sm">
              Limpar filtros
            </button>
          )}
        </div>

        <div className="grid grid-cols-3 gap-2">
          <div className="rounded-xl bg-[var(--receita-soft)] px-3 py-2">
            <div className="text-[11px] font-medium text-[var(--receita)]">Receitas</div>
            <div className="text-sm font-semibold tabular-nums text-[var(--receita)]">{formatBRL(totals.receita)}</div>
          </div>
          <div className="rounded-xl bg-[var(--despesa-soft)] px-3 py-2">
            <div className="text-[11px] font-medium text-[var(--despesa)]">Despesas</div>
            <div className="text-sm font-semibold tabular-nums text-[var(--despesa)]">{formatBRL(totals.despesa)}</div>
          </div>
          <div className="rounded-xl bg-[var(--surface-2)] px-3 py-2">
            <div className="text-[11px] font-medium text-[var(--muted)]">Saldo</div>
            <div className="text-sm font-semibold tabular-nums">{formatBRL(totals.receita - totals.despesa)}</div>
          </div>
        </div>
      </div>

      <div className="card overflow-hidden">
        {isLoading ? (
          <div className="divide-y divide-[var(--line)]">
            {[0, 1, 2, 3].map((i) => (
              <div key={i} className="flex items-center gap-3 p-4">
                <div className="skeleton h-6 w-6 rounded-full" />
                <div className="flex-1 space-y-2">
                  <div className="skeleton h-3.5 w-40" />
                  <div className="skeleton h-3 w-56 max-w-full" />
                </div>
                <div className="skeleton h-4 w-20" />
              </div>
            ))}
          </div>
        ) : items.length === 0 ? (
          <div className="flex flex-col items-center gap-3 px-4 py-12 text-center">
            <div className="grid h-12 w-12 place-items-center rounded-2xl bg-[var(--surface-2)] text-[var(--faint)]">
              <Inbox size={24} />
            </div>
            <div>
              <p className="text-sm font-medium">
                {hasFilters ? 'Nada encontrado com esses filtros.' : 'Nenhuma movimentação neste mês.'}
              </p>
              <p className="mt-1 text-xs text-[var(--muted)]">
                {hasFilters ? 'Ajuste ou limpe os filtros para ver mais.' : 'Lance a primeira receita ou despesa do mês.'}
              </p>
            </div>
            {hasFilters ? (
              <button className="btn btn-secondary btn-sm" onClick={clearFilters}>Limpar filtros</button>
            ) : (
              <button className="btn btn-primary btn-sm" onClick={openNew}><Plus size={15} /> Nova movimentação</button>
            )}
          </div>
        ) : (
          <div className="divide-y divide-[var(--line)]">
            {items.map((m) => (
              <div key={m.id} className="flex items-start gap-3 p-4 transition-colors hover:bg-[var(--surface-2)]/70">
                <button
                  onClick={() => toggle.mutate(m)}
                  className={`mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-full border-2 transition-colors ${
                    m.is_realized
                      ? 'border-[var(--brand-solid)] bg-[var(--brand-solid)] text-white'
                      : 'border-[var(--line)] bg-[var(--surface)] text-transparent hover:border-[var(--brand)]'
                  }`}
                  title={m.is_realized ? 'Marcar como em aberto' : 'Marcar como realizada'}
                  aria-label={m.is_realized ? 'Marcar como em aberto' : 'Marcar como realizada'}
                >
                  <Check size={14} />
                </button>

                <div className="min-w-0 flex-1">
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <div className="truncate text-sm font-semibold">{m.description}</div>
                      <div className="mt-1 flex flex-wrap items-center gap-x-2.5 gap-y-1 text-xs text-[var(--muted)]">
                        <span className="font-medium text-[var(--ink-2)]">{m.caixa_account_name}</span>
                        <span>Venc. {formatDateBR(m.due_date)}</span>
                        <span>{m.user_name}</span>
                        <span className={`pill ${m.is_realized ? 'pill-brand' : 'pill-neutral'}`}>
                          {m.is_realized ? 'Realizada' : 'Em aberto'}
                        </span>
                      </div>
                    </div>
                    <div
                      className={`shrink-0 text-right text-sm font-bold tabular-nums ${
                        m.kind === 'receita' ? 'text-[var(--receita)]' : 'text-[var(--despesa)]'
                      }`}
                    >
                      {m.kind === 'despesa' ? '− ' : '+ '}
                      {formatBRL(m.amount)}
                    </div>
                  </div>
                </div>

                <div className="flex shrink-0 items-center">
                  <button onClick={() => openEdit(m)} className="icon-btn" title="Editar" aria-label="Editar">
                    <Pencil size={16} />
                  </button>
                  <button
                    onClick={() => {
                      if (confirm('Excluir esta movimentação?')) remove.mutate(m.id)
                    }}
                    className="icon-btn icon-btn-danger"
                    title="Excluir"
                    aria-label="Excluir"
                  >
                    <Trash2 size={16} />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      <Modal title={editing ? 'Editar movimentação' : 'Nova movimentação'} open={open} onClose={() => setOpen(false)} wide>
        <form className="space-y-4" onSubmit={(e: FormEvent) => { e.preventDefault(); save.mutate() }}>
          <div>
            <label className="label" htmlFor="mov-desc">Descrição</label>
            <input
              id="mov-desc"
              className="input"
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
              placeholder="Ex.: Conta de luz"
              required
            />
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="label" htmlFor="mov-account">Conta caixa</label>
              <select
                id="mov-account"
                className="select"
                value={form.caixa_account_id}
                onChange={(e) => setForm({ ...form, caixa_account_id: e.target.value })}
                required
              >
                <option value="">Selecione...</option>
                {accountOptions.despesa.length > 0 && (
                  <optgroup label="Despesas">
                    {accountOptions.despesa.map((a) => (
                      <option key={a.id} value={a.id}>
                        {a.name} {a.expense_type ? `(${a.expense_type === 'fixa' ? 'fixa' : 'variável'})` : ''}
                      </option>
                    ))}
                  </optgroup>
                )}
                {accountOptions.receita.length > 0 && (
                  <optgroup label="Receitas">
                    {accountOptions.receita.map((a) => (
                      <option key={a.id} value={a.id}>{a.name}</option>
                    ))}
                  </optgroup>
                )}
              </select>
            </div>
            <div>
              <label className="label" htmlFor="mov-amount">Valor</label>
              <div className="relative">
                <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-sm text-[var(--muted)]">R$</span>
                <input
                  id="mov-amount"
                  inputMode="decimal"
                  className="input pl-9"
                  placeholder="0,00"
                  value={form.amount}
                  onChange={(e) => setForm({ ...form, amount: e.target.value })}
                  required
                />
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="label" htmlFor="mov-date">Data do registro</label>
              <input
                id="mov-date"
                type="date"
                className="input"
                value={form.movement_date}
                onChange={(e) => setForm({ ...form, movement_date: e.target.value })}
                required
              />
            </div>
            <div>
              <label className="label" htmlFor="mov-due">Vencimento (mês de referência)</label>
              <input
                id="mov-due"
                type="date"
                className="input"
                value={form.due_date}
                onChange={(e) => setForm({ ...form, due_date: e.target.value })}
                required
              />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 sm:items-end">
            <div>
              <label className="label" htmlFor="mov-user">Responsável</label>
              {me?.is_admin ? (
                <select
                  id="mov-user"
                  className="select"
                  value={form.user_id}
                  onChange={(e) => setForm({ ...form, user_id: e.target.value })}
                >
                  {users.filter((u) => u.active || String(u.id) === form.user_id).map((u) => (
                    <option key={u.id} value={u.id}>{u.name}</option>
                  ))}
                </select>
              ) : (
                <input className="input" value={me?.name || ''} disabled />
              )}
            </div>

            <label className="flex cursor-pointer items-start gap-2.5 rounded-xl border border-[var(--line)] bg-[var(--surface-2)] px-3 py-2.5">
              <input
                type="checkbox"
                className="mt-0.5"
                checked={form.is_realized}
                onChange={(e) => setForm({ ...form, is_realized: e.target.checked })}
              />
              <span>
                <span className="block text-sm font-medium">Já realizada / paga</span>
                <span className="block text-[11px] text-[var(--muted)]">Marque se o dinheiro já entrou ou saiu.</span>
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
