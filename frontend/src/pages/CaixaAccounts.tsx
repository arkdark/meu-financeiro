import { useMemo, useState } from 'react'
import type { FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Plus, Pencil, Trash2, Inbox } from 'lucide-react'
import { api } from '../api/client'
import type { CaixaAccount } from '../lib/types'
import Modal from '../components/Modal'
import PageHeader from '../components/PageHeader'

type FormState = {
  name: string
  kind: 'despesa' | 'receita'
  expense_type: 'fixa' | 'variavel' | ''
  color: string
  active: boolean
}

const PRESET_COLORS = ['#1f7a5c', '#0ea5e9', '#8b5cf6', '#e7a23c', '#ef4444', '#ec4899', '#14b8a6', '#64748b']

const empty: FormState = {
  name: '',
  kind: 'despesa',
  expense_type: 'variavel',
  color: '#1f7a5c',
  active: true,
}

export default function CaixaAccountsPage() {
  const qc = useQueryClient()
  const { data, isLoading } = useQuery({
    queryKey: ['caixa-accounts'],
    queryFn: () => api.get<{ items: CaixaAccount[] }>('/api/caixa-accounts'),
  })

  const [filter, setFilter] = useState<'todos' | 'despesa' | 'receita'>('todos')
  const [open, setOpen] = useState(false)
  const [editing, setEditing] = useState<CaixaAccount | null>(null)
  const [form, setForm] = useState<FormState>(empty)
  const [error, setError] = useState<string | null>(null)

  const all = data?.items ?? []
  const counts = useMemo(
    () => ({
      todos: all.length,
      despesa: all.filter((i) => i.kind === 'despesa').length,
      receita: all.filter((i) => i.kind === 'receita').length,
    }),
    [all],
  )
  const items = useMemo(() => (filter === 'todos' ? all : all.filter((i) => i.kind === filter)), [all, filter])

  function openNew() {
    setEditing(null)
    setForm(empty)
    setError(null)
    setOpen(true)
  }

  function openEdit(a: CaixaAccount) {
    setEditing(a)
    setForm({
      name: a.name,
      kind: a.kind,
      expense_type: a.expense_type ?? 'variavel',
      color: a.color || '#1f7a5c',
      active: a.active,
    })
    setError(null)
    setOpen(true)
  }

  const save = useMutation({
    mutationFn: async () => {
      const payload = { ...form, expense_type: form.kind === 'despesa' ? form.expense_type : null }
      if (editing) return api.put(`/api/caixa-accounts/${editing.id}`, payload)
      return api.post('/api/caixa-accounts', payload)
    },
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ['caixa-accounts'] })
      await qc.invalidateQueries({ queryKey: ['dashboard'] })
      setOpen(false)
    },
    onError: (e: any) => setError(e.message || 'Erro ao salvar.'),
  })

  const remove = useMutation({
    mutationFn: async (id: number) => api.del(`/api/caixa-accounts/${id}`),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ['caixa-accounts'] })
      await qc.invalidateQueries({ queryKey: ['dashboard'] })
    },
    onError: (e: any) => alert(e.message || 'Erro ao excluir.'),
  })

  const filterOptions: { value: typeof filter; label: string }[] = [
    { value: 'todos', label: `Todas ${counts.todos}` },
    { value: 'despesa', label: `Despesas ${counts.despesa}` },
    { value: 'receita', label: `Receitas ${counts.receita}` },
  ]

  return (
    <div className="space-y-4">
      <PageHeader
        title="Contas caixa"
        subtitle="Categorias onde cada receita ou despesa entra."
        actions={
          <button onClick={openNew} className="btn btn-primary">
            <Plus size={16} /> Nova conta
          </button>
        }
      />

      <div className="seg" role="group" aria-label="Filtrar contas">
        {filterOptions.map((opt) => (
          <button
            key={opt.value}
            type="button"
            className="seg-item"
            data-active={filter === opt.value ? 'true' : 'false'}
            onClick={() => setFilter(opt.value)}
          >
            {opt.label}
          </button>
        ))}
      </div>

      <div className="card overflow-hidden">
        {isLoading ? (
          <div className="divide-y divide-[var(--line)]">
            {[0, 1, 2].map((i) => (
              <div key={i} className="flex items-center gap-3 p-4">
                <div className="skeleton h-10 w-10 rounded-xl" />
                <div className="flex-1 space-y-2">
                  <div className="skeleton h-3.5 w-32" />
                  <div className="skeleton h-3 w-20" />
                </div>
              </div>
            ))}
          </div>
        ) : items.length === 0 ? (
          <div className="flex flex-col items-center gap-3 px-4 py-12 text-center">
            <div className="grid h-12 w-12 place-items-center rounded-2xl bg-[var(--surface-2)] text-[var(--faint)]">
              <Inbox size={24} />
            </div>
            <div>
              <p className="text-sm font-medium">Nenhuma conta caixa cadastrada.</p>
              <p className="mt-1 text-xs text-[var(--muted)]">Crie categorias como Moradia, Mercado ou Salário.</p>
            </div>
            <button className="btn btn-primary btn-sm" onClick={openNew}>
              <Plus size={15} /> Nova conta
            </button>
          </div>
        ) : (
          <div className="divide-y divide-[var(--line)]">
            {items.map((a) => {
              const color = a.color || '#94a3b8'
              return (
                <div key={a.id} className="flex items-center gap-3 p-4 transition-colors hover:bg-[var(--surface-2)]/70">
                  <div className="grid h-10 w-10 shrink-0 place-items-center rounded-xl" style={{ backgroundColor: `${color}1a` }}>
                    <span className="h-3 w-3 rounded-full" style={{ backgroundColor: color }} />
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="truncate text-sm font-semibold">{a.name}</span>
                      <span className={`pill ${a.kind === 'receita' ? 'pill-receita' : 'pill-despesa'}`}>
                        {a.kind === 'receita' ? 'Receita' : `Despesa ${a.expense_type === 'fixa' ? 'fixa' : 'variável'}`}
                      </span>
                      {!a.active && <span className="pill pill-neutral">Inativa</span>}
                    </div>
                  </div>
                  <div className="flex shrink-0 items-center">
                    <button onClick={() => openEdit(a)} className="icon-btn" title="Editar" aria-label="Editar">
                      <Pencil size={16} />
                    </button>
                    <button
                      onClick={() => {
                        if (confirm(`Excluir "${a.name}"?`)) remove.mutate(a.id)
                      }}
                      className="icon-btn icon-btn-danger"
                      title="Excluir"
                      aria-label="Excluir"
                    >
                      <Trash2 size={16} />
                    </button>
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </div>

      <Modal title={editing ? 'Editar conta caixa' : 'Nova conta caixa'} open={open} onClose={() => setOpen(false)}>
        <form className="space-y-4" onSubmit={(e: FormEvent) => { e.preventDefault(); save.mutate() }}>
          <div>
            <label className="label" htmlFor="acc-name">Nome</label>
            <input
              id="acc-name"
              className="input"
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              placeholder="Ex.: Moradia"
              required
            />
          </div>

          <div className={`grid grid-cols-1 gap-3 ${form.kind === 'despesa' ? 'sm:grid-cols-2' : ''}`}>
            <div>
              <span className="label">Tipo</span>
              <div className="seg w-full">
                <button
                  type="button"
                  className="seg-item flex-1"
                  data-active={form.kind === 'despesa' ? 'true' : 'false'}
                  onClick={() => setForm({ ...form, kind: 'despesa', expense_type: form.expense_type || 'variavel' })}
                >
                  Despesa
                </button>
                <button
                  type="button"
                  className="seg-item flex-1"
                  data-active={form.kind === 'receita' ? 'true' : 'false'}
                  onClick={() => setForm({ ...form, kind: 'receita' })}
                >
                  Receita
                </button>
              </div>
            </div>

            {form.kind === 'despesa' && (
              <div>
                <span className="label">Classificação</span>
                <div className="seg w-full">
                  <button
                    type="button"
                    className="seg-item flex-1"
                    data-active={form.expense_type === 'fixa' ? 'true' : 'false'}
                    onClick={() => setForm({ ...form, expense_type: 'fixa' })}
                  >
                    Fixa
                  </button>
                  <button
                    type="button"
                    className="seg-item flex-1"
                    data-active={form.expense_type === 'variavel' ? 'true' : 'false'}
                    onClick={() => setForm({ ...form, expense_type: 'variavel' })}
                  >
                    Variável
                  </button>
                </div>
              </div>
            )}
          </div>

          <div>
            <span className="label">Cor nos gráficos</span>
            <div className="flex flex-wrap items-center gap-2">
              {PRESET_COLORS.map((c) => {
                const selected = form.color.toLowerCase() === c
                return (
                  <button
                    key={c}
                    type="button"
                    onClick={() => setForm({ ...form, color: c })}
                    className={`h-8 w-8 rounded-full border-2 transition-transform ${
                      selected ? 'scale-110 border-[var(--ink)]' : 'border-transparent hover:scale-105'
                    }`}
                    style={{ backgroundColor: c }}
                    aria-label={`Selecionar cor ${c}`}
                    title={c}
                  />
                )
              })}
              <label
                className="relative grid h-8 w-8 cursor-pointer place-items-center overflow-hidden rounded-full border border-dashed border-[var(--line)] text-[var(--muted)]"
                title="Cor personalizada"
              >
                <span className="pointer-events-none text-sm font-bold leading-none">+</span>
                <input
                  type="color"
                  value={form.color}
                  onChange={(e) => setForm({ ...form, color: e.target.value })}
                  className="absolute inset-0 h-full w-full cursor-pointer opacity-0"
                  aria-label="Cor personalizada"
                />
              </label>
            </div>
          </div>

          <label className="flex cursor-pointer items-start gap-2.5 rounded-xl border border-[var(--line)] bg-[var(--surface-2)] px-3 py-2.5">
            <input
              type="checkbox"
              className="mt-0.5"
              checked={form.active}
              onChange={(e) => setForm({ ...form, active: e.target.checked })}
            />
            <span>
              <span className="block text-sm font-medium">Conta ativa</span>
              <span className="block text-[11px] text-[var(--muted)]">Contas inativas não aparecem na hora de lançar.</span>
            </span>
          </label>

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
