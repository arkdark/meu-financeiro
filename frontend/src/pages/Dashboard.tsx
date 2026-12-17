import { useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { DndContext, PointerSensor, closestCenter, useSensor, useSensors } from '@dnd-kit/core'
import type { DragEndEvent } from '@dnd-kit/core'
import { SortableContext, verticalListSortingStrategy, useSortable, arrayMove } from '@dnd-kit/sortable'
import { CSS } from '@dnd-kit/utilities'
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, Legend } from 'recharts'
import {
  ChevronLeft,
  ChevronRight,
  Eye,
  EyeOff,
  GripVertical,
  Settings2,
  TrendingDown,
  TrendingUp,
  Wallet,
  RotateCcw,
  Inbox,
} from 'lucide-react'
import { api } from '../api/client'
import type { DashboardResponse, DashboardScope, DashboardWidget, Preferences } from '../lib/types'
import { currentMonth, formatBRL, formatMonthLabel, shiftMonth } from '../lib/format'
import PageHeader from '../components/PageHeader'
import { useTheme } from '../theme/ThemeContext'

type ChartPalette = {
  grid: string
  axis: string
  paid: string
  open: string
  paidPrev: string
  openPrev: string
  tooltipBg: string
  tooltipBorder: string
  tooltipText: string
  cursor: string
}

function paletteFor(theme: 'light' | 'dark'): ChartPalette {
  if (theme === 'dark') {
    return {
      grid: '#1c2836',
      axis: '#8d9bae',
      paid: '#3fc593',
      open: '#f0b45c',
      paidPrev: '#2c6352',
      openPrev: '#6f562e',
      tooltipBg: '#111a26',
      tooltipBorder: '#1e2b3b',
      tooltipText: '#e9eff6',
      cursor: 'rgba(255, 255, 255, 0.05)',
    }
  }
  return {
    grid: '#edf0f2',
    axis: '#64748b',
    paid: '#1f7a5c',
    open: '#e7a23c',
    paidPrev: '#9bcbb9',
    openPrev: '#f3d7a6',
    tooltipBg: '#ffffff',
    tooltipBorder: '#e4e9f0',
    tooltipText: '#0f1b2d',
    cursor: 'rgba(15, 27, 45, 0.04)',
  }
}

const WIDGET_META: Record<string, { title: string; desc: string }> = {
  cards: { title: 'Cards de resumo', desc: 'Saldo, receitas e despesas' },
  expense_bars: { title: 'Barras por conta caixa', desc: 'Pago x em aberto por conta' },
  expense_ranking: { title: 'Ranking de despesas', desc: 'Maiores contas no mês' },
}

function defaultLayout(): DashboardWidget[] {
  return [
    { id: 'cards', visible: true },
    { id: 'expense_bars', visible: true },
    { id: 'expense_ranking', visible: true },
  ]
}

function normalize(widgets: DashboardWidget[] | undefined): DashboardWidget[] {
  const base = defaultLayout()
  if (!widgets || !Array.isArray(widgets)) return base
  const seen = new Set<string>()
  const out: DashboardWidget[] = []
  for (const w of widgets) {
    if (!w || !WIDGET_META[w.id] || seen.has(w.id)) continue
    seen.add(w.id)
    out.push({ id: w.id, visible: !!w.visible })
  }
  for (const b of base) if (!seen.has(b.id)) out.push(b)
  return out
}

function EmptyHint({ icon, text }: { icon?: ReactNode; text: string }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 py-10 text-center text-sm text-[var(--muted)]">
      {icon}
      <span>{text}</span>
    </div>
  )
}

function SortableLayoutItem({ widget, onToggle }: { widget: DashboardWidget; onToggle: (id: string) => void }) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({ id: widget.id })
  const style = { transform: CSS.Transform.toString(transform), transition, opacity: isDragging ? 0.5 : 1 }
  const meta = WIDGET_META[widget.id]
  return (
    <div ref={setNodeRef} style={style} className="flex items-center gap-2.5 rounded-xl border border-[var(--line)] bg-[var(--surface)] px-3 py-2.5">
      <button className="cursor-grab touch-none text-[var(--faint)] hover:text-[var(--muted)] active:cursor-grabbing" {...attributes} {...listeners} title="Arrastar para reordenar" aria-label="Arrastar para reordenar">
        <GripVertical size={18} />
      </button>
      <div className="min-w-0 flex-1">
        <div className="text-sm font-semibold">{meta.title}</div>
        <div className="text-xs text-[var(--muted)]">{meta.desc}</div>
      </div>
      <button
        onClick={() => onToggle(widget.id)}
        className={`icon-btn ${widget.visible ? '!text-[var(--brand)]' : ''}`}
        title={widget.visible ? 'Ocultar widget' : 'Mostrar widget'}
        aria-label={widget.visible ? 'Ocultar widget' : 'Mostrar widget'}
      >
        {widget.visible ? <Eye size={18} /> : <EyeOff size={18} />}
      </button>
    </div>
  )
}

function Cards({ scope }: { scope: DashboardScope }) {
  const c = scope.cards
  const pct = c.expense_change_pct
  const pctUp = (pct ?? 0) > 0
  const expenseTotal = c.expenses_paid + c.expenses_open
  const paidRatio = expenseTotal > 0 ? Math.min(100, (c.expenses_paid / expenseTotal) * 100) : 0
  const paidPct = expenseTotal > 0 ? Math.round(paidRatio) : null
  const creditTotal = c.credit_received + c.credit_to_receive
  const receivedRatio = creditTotal > 0 ? Math.min(100, (c.credit_received / creditTotal) * 100) : 0
  const receivedPct = creditTotal > 0 ? Math.round(receivedRatio) : null

  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
      <div className="card card-pad">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="text-xs font-semibold uppercase tracking-wide text-[var(--muted)]">Saldo da carteira</div>
            <div className={`mt-2 text-2xl font-bold tracking-tight ${c.wallet_balance >= 0 ? 'text-[var(--ink)]' : 'text-[var(--danger)]'}`}>
              {formatBRL(c.wallet_balance)}
            </div>
            <div className="mt-1.5 text-xs text-[var(--muted)]">Receitas realizadas − despesas pagas</div>
          </div>
          <div className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-[var(--brand-soft)] text-[var(--brand)]">
            <Wallet size={20} />
          </div>
        </div>
      </div>

      <div className="card card-pad">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="text-xs font-semibold uppercase tracking-wide text-[var(--muted)]">Crédito recebido</div>
            <div className="mt-2 text-2xl font-bold tracking-tight text-[var(--receita)]">{formatBRL(c.credit_received)}</div>
          </div>
          <div className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-[var(--receita-soft)] text-[var(--receita)]">
            <TrendingUp size={20} />
          </div>
        </div>
        <div className="mt-3">
          <div className="mb-1.5 flex items-center justify-between text-[11px] font-medium text-[var(--muted)]">
            <span>Recebido</span>
            <span className="font-semibold text-[var(--receita)]">
              {receivedPct === null ? '—' : `${receivedPct}%`}
            </span>
          </div>
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-[var(--line-2)]">
            <div className="h-full rounded-full bg-[var(--receita)]" style={{ width: `${receivedRatio}%` }} />
          </div>
          <div className="mt-3 flex items-center justify-between rounded-xl bg-[var(--surface-2)] px-3 py-2 text-sm">
            <span className="text-[var(--muted)]">A receber</span>
            <span className="font-semibold">{formatBRL(c.credit_to_receive)}</span>
          </div>
          <div className="mt-2 flex items-center justify-between gap-2 text-xs text-[var(--muted)]">
            <span>
              Total previsto <b className="font-semibold text-[var(--ink)]">{formatBRL(creditTotal)}</b>
            </span>
          </div>
        </div>
      </div>

      <div className="card card-pad">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="text-xs font-semibold uppercase tracking-wide text-[var(--muted)]">Despesas pagas</div>
            <div className="mt-2 text-2xl font-bold tracking-tight text-[var(--despesa)]">{formatBRL(c.expenses_paid)}</div>
          </div>
          <div className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-[var(--despesa-soft)] text-[var(--despesa)]">
            <TrendingDown size={20} />
          </div>
        </div>
        <div className="mt-3">
          <div className="mb-1.5 flex items-center justify-between text-[11px] font-medium text-[var(--muted)]">
            <span>Pago</span>
            <span className="font-semibold text-[var(--despesa)]">
              {paidPct === null ? '—' : `${paidPct}%`}
            </span>
          </div>
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-[var(--line-2)]">
            <div className="h-full rounded-full bg-[var(--despesa)]" style={{ width: `${paidRatio}%` }} />
          </div>
          <div className="mt-3 flex items-center justify-between rounded-xl bg-[var(--surface-2)] px-3 py-2 text-sm">
            <span className="text-[var(--muted)]">Falta pagar</span>
            <span className="font-semibold">{formatBRL(c.expenses_open)}</span>
          </div>
          <div className="mt-2 flex items-center justify-between gap-2 text-xs text-[var(--muted)]">
            <span>
              Total previsto <b className="font-semibold text-[var(--ink)]">{formatBRL(expenseTotal)}</b>
            </span>
            <span
              className={`pill ${pct === null ? 'pill-neutral' : pctUp ? 'pill-danger' : 'pill-brand'}`}
              title="Variação do total previsto (pagas + em aberto) vs mês anterior"
            >
              {pct === null ? null : pctUp ? <TrendingUp size={12} /> : <TrendingDown size={12} />}
              {pct === null ? 'sem base' : `${pct > 0 ? '+' : ''}${pct.toFixed(1)}%`}
            </span>
          </div>
        </div>
      </div>
    </div>
  )
}

function ExpenseBars({ scope, palette }: { scope: DashboardScope; palette: ChartPalette }) {
  const [compare, setCompare] = useState(false)
  const data = scope.expense_by_account.map((a) => ({
    name: a.name.length > 14 ? a.name.slice(0, 13) + '…' : a.name,
    fullName: a.name,
    Pago: a.paid,
    'Em aberto': a.open,
    ...(compare ? { 'Pago (mês ant.)': a.prev_paid, 'Em aberto (mês ant.)': a.prev_open } : {}),
  }))

  return (
    <div className="card card-pad">
      <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h3 className="font-semibold">Despesas por conta caixa</h3>
          <p className="page-sub">Pago x em aberto no mês selecionado.</p>
        </div>
        {data.length > 0 && (
          <label className="inline-flex w-fit shrink-0 cursor-pointer select-none items-center gap-2 text-xs font-medium text-[var(--muted)]">
            <input type="checkbox" checked={compare} onChange={(e) => setCompare(e.target.checked)} />
            Comparar mês anterior
          </label>
        )}
      </div>

      {data.length === 0 ? (
        <EmptyHint icon={<Inbox size={24} />} text="Sem despesas neste mês." />
      ) : (
        <div className="h-64 sm:h-80">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data} margin={{ top: 5, right: 10, left: 0, bottom: 5 }}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke={palette.grid} />
              <XAxis dataKey="name" tick={{ fontSize: 11, fill: palette.axis }} tickLine={false} axisLine={false} interval={0} />
              <YAxis tick={{ fontSize: 11, fill: palette.axis }} tickLine={false} axisLine={false} width={64} tickFormatter={(v) => `R$${v}`} />
              <Tooltip
                cursor={{ fill: palette.cursor }}
                contentStyle={{
                  borderRadius: 12,
                  border: `1px solid ${palette.tooltipBorder}`,
                  background: palette.tooltipBg,
                  color: palette.tooltipText,
                  boxShadow: '0 8px 24px -12px rgba(0,0,0,.35)',
                  fontSize: 12,
                }}
                labelStyle={{ color: palette.axis }}
                itemStyle={{ color: palette.tooltipText }}
                formatter={(value: any, name: any) => [formatBRL(Number(value)), name]}
                labelFormatter={(_label: any, payload: any) => payload?.[0]?.payload?.fullName || ''}
              />
              <Legend
                wrapperStyle={{ fontSize: 12 }}
                formatter={(value: any) => <span style={{ color: palette.axis }}>{value}</span>}
              />
              <Bar dataKey="Pago" fill={palette.paid} radius={[6, 6, 0, 0]} maxBarSize={28} />
              <Bar dataKey="Em aberto" fill={palette.open} radius={[6, 6, 0, 0]} maxBarSize={28} />
              {compare && <Bar dataKey="Pago (mês ant.)" fill={palette.paidPrev} radius={[6, 6, 0, 0]} maxBarSize={28} />}
              {compare && <Bar dataKey="Em aberto (mês ant.)" fill={palette.openPrev} radius={[6, 6, 0, 0]} maxBarSize={28} />}
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  )
}

function RankingList({ title, items, color }: { title: string; items: { name: string; value: number }[]; color: string }) {
  const max = Math.max(1, ...items.map((i) => i.value))
  return (
    <div className="min-w-0">
      <div className="mb-3 flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-[var(--muted)]">
        <span className="h-2 w-2 rounded-full" style={{ backgroundColor: color }} /> {title}
      </div>
      {items.length === 0 ? (
        <p className="text-sm text-[var(--muted)]">Sem dados.</p>
      ) : (
        <div className="space-y-3">
          {items.map((item, idx) => (
            <div key={item.name}>
              <div className="mb-1 flex items-center gap-2 text-sm">
                <span className="w-4 shrink-0 text-[11px] font-semibold text-[var(--faint)]">{idx + 1}</span>
                <span className="min-w-0 flex-1 truncate">{item.name}</span>
                <span className="shrink-0 font-semibold tabular-nums">{formatBRL(item.value)}</span>
              </div>
              <div className="ml-6 h-1.5 overflow-hidden rounded-full bg-[var(--line-2)]">
                <div className="h-full rounded-full" style={{ width: `${(item.value / max) * 100}%`, backgroundColor: color }} />
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

function ExpenseRanking({ scope, palette }: { scope: DashboardScope; palette: ChartPalette }) {
  const paid = scope.expense_by_account
    .map((a) => ({ name: a.name, value: a.paid }))
    .filter((a) => a.value > 0)
    .sort((a, b) => b.value - a.value)
  const open = scope.expense_by_account
    .map((a) => ({ name: a.name, value: a.open }))
    .filter((a) => a.value > 0)
    .sort((a, b) => b.value - a.value)

  return (
    <div className="card card-pad">
      <div className="mb-4">
        <h3 className="font-semibold">Ranking de contas de despesa</h3>
        <p className="page-sub">Do maior valor ao menor no mês.</p>
      </div>
      {paid.length === 0 && open.length === 0 ? (
        <EmptyHint icon={<Inbox size={24} />} text="Sem despesas neste mês." />
      ) : (
        <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
          <RankingList title="Pago" items={paid} color={palette.paid} />
          <RankingList title="Em aberto" items={open} color={palette.open} />
        </div>
      )}
    </div>
  )
}

function SectionBlock({
  title,
  subtitle,
  badge,
  scope,
  layout,
  palette,
  onLayoutChange,
  onReset,
}: {
  title: string
  subtitle: string
  badge: string
  scope: DashboardScope
  layout: DashboardWidget[]
  palette: ChartPalette
  onLayoutChange: (next: DashboardWidget[]) => void
  onReset: () => void
}) {
  const [editing, setEditing] = useState(false)
  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 6 } }))

  function onDragEnd(event: DragEndEvent) {
    const { active, over } = event
    if (!over || active.id === over.id) return
    const oldIndex = layout.findIndex((w) => w.id === active.id)
    const newIndex = layout.findIndex((w) => w.id === over.id)
    if (oldIndex < 0 || newIndex < 0) return
    onLayoutChange(arrayMove(layout, oldIndex, newIndex))
  }

  function toggle(id: string) {
    onLayoutChange(layout.map((w) => (w.id === id ? { ...w, visible: !w.visible } : w)))
  }

  const visible = layout.filter((w) => w.visible)

  return (
    <section className="space-y-4">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-lg font-semibold">{title}</h2>
            <span className="pill pill-brand">{badge}</span>
          </div>
          <p className="page-sub">{subtitle}</p>
        </div>
        <button
          onClick={() => setEditing((v) => !v)}
          className={`btn btn-sm shrink-0 ${editing ? 'btn-primary' : 'btn-secondary'}`}
        >
          <Settings2 size={15} /> {editing ? 'Concluir' : 'Personalizar'}
        </button>
      </div>

      {editing && (
        <div className="card card-pad space-y-3 bg-[var(--surface-2)]">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-xs text-[var(--muted)]">Arraste para reordenar e use o olho para mostrar/ocultar.</p>
            <button className="btn btn-ghost btn-sm" onClick={onReset}>
              <RotateCcw size={14} /> Restaurar padrão
            </button>
          </div>
          <DndContext sensors={sensors} collisionDetection={closestCenter} onDragEnd={onDragEnd}>
            <SortableContext items={layout.map((w) => w.id)} strategy={verticalListSortingStrategy}>
              <div className="space-y-2">
                {layout.map((w) => (
                  <SortableLayoutItem key={w.id} widget={w} onToggle={toggle} />
                ))}
              </div>
            </SortableContext>
          </DndContext>
        </div>
      )}

      <div className="space-y-4">
        {visible.map((w) => {
          if (w.id === 'cards') return <Cards key={w.id} scope={scope} />
          if (w.id === 'expense_bars') return <ExpenseBars key={w.id} scope={scope} palette={palette} />
          if (w.id === 'expense_ranking') return <ExpenseRanking key={w.id} scope={scope} palette={palette} />
          return null
        })}
        {visible.length === 0 && (
          <div className="card card-pad">
            <EmptyHint icon={<Inbox size={24} />} text='Todos os widgets estão ocultos. Use "Personalizar" para exibir.' />
          </div>
        )}
      </div>
    </section>
  )
}

export default function DashboardPage() {
  const qc = useQueryClient()
  const { theme } = useTheme()
  const palette = useMemo(() => paletteFor(theme), [theme])
  const [month, setMonth] = useState(currentMonth())
  const { data, isLoading, error } = useQuery({
    queryKey: ['dashboard', month],
    queryFn: () => api.get<DashboardResponse>(`/api/dashboard?month=${encodeURIComponent(month)}`),
  })

  const { data: prefData } = useQuery({
    queryKey: ['preferences'],
    queryFn: () => api.get<{ preferences: Preferences }>('/api/me/preferences'),
  })

  const [individualLayout, setIndividualLayout] = useState<DashboardWidget[]>(defaultLayout())
  const [generalLayout, setGeneralLayout] = useState<DashboardWidget[]>(defaultLayout())

  useEffect(() => {
    if (prefData?.preferences?.dashboard) {
      setIndividualLayout(normalize(prefData.preferences.dashboard.individual))
      setGeneralLayout(normalize(prefData.preferences.dashboard.general))
    }
  }, [prefData])

  const savePrefs = useMutation({
    mutationFn: (prefs: Preferences) => api.put('/api/me/preferences', { preferences: prefs }),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ['preferences'] })
    },
  })

  function persist(nextIndividual: DashboardWidget[], nextGeneral: DashboardWidget[]) {
    setIndividualLayout(nextIndividual)
    setGeneralLayout(nextGeneral)
    savePrefs.mutate({ dashboard: { individual: nextIndividual, general: nextGeneral } })
  }

  const monthLabel = useMemo(() => formatMonthLabel(month), [month])
  const isCurrentMonth = month === currentMonth()

  return (
    <div className="space-y-6 sm:space-y-8">
      <PageHeader
        title="Dashboard"
        subtitle="Visão do mês por data de vencimento."
        actions={
          <div className="flex items-center gap-2">
            <div className="flex items-center rounded-2xl border border-[var(--line)] bg-[var(--surface)] shadow-xs">
              <button
                onClick={() => setMonth((m) => shiftMonth(m, -1))}
                className="icon-btn"
                aria-label="Mês anterior"
                title="Mês anterior"
              >
                <ChevronLeft size={18} />
              </button>
              <div className="relative px-1 text-center">
                <div className="whitespace-nowrap text-sm font-semibold capitalize leading-tight">{monthLabel}</div>
                <div className="text-[11px] text-[var(--muted)]">alterar mês</div>
                <input
                  type="month"
                  value={month}
                  onChange={(e) => e.target.value && setMonth(e.target.value)}
                  aria-label="Selecionar mês"
                  className="absolute inset-0 h-full w-full cursor-pointer opacity-0"
                />
              </div>
              <button
                onClick={() => setMonth((m) => shiftMonth(m, 1))}
                className="icon-btn"
                aria-label="Próximo mês"
                title="Próximo mês"
              >
                <ChevronRight size={18} />
              </button>
            </div>
            {!isCurrentMonth && (
              <button onClick={() => setMonth(currentMonth())} className="btn btn-secondary btn-sm" title="Voltar ao mês atual">
                <RotateCcw size={14} /> Hoje
              </button>
            )}
          </div>
        }
      />

      {isLoading && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            {[0, 1, 2].map((i) => (
              <div key={i} className="card card-pad">
                <div className="skeleton mb-3 h-3 w-24" />
                <div className="skeleton mb-2 h-7 w-36" />
                <div className="skeleton h-3 w-28" />
              </div>
            ))}
          </div>
          <div className="card card-pad">
            <div className="skeleton h-64 w-full sm:h-80" />
          </div>
        </div>
      )}

      {error && (
        <div className="card card-pad text-sm text-[var(--danger)]">
          Não foi possível carregar o dashboard. Tente novamente em instantes.
        </div>
      )}

      {data && (
        <>
          <SectionBlock
            title="Individual"
            badge="Você"
            subtitle="Seus lançamentos no mês selecionado."
            scope={data.individual}
            layout={individualLayout}
            palette={palette}
            onLayoutChange={(next) => persist(next, generalLayout)}
            onReset={() => persist(defaultLayout(), generalLayout)}
          />

          <SectionBlock
            title="Geral"
            badge="Todos"
            subtitle="Todos os moradores da casa juntos."
            scope={data.general}
            layout={generalLayout}
            palette={palette}
            onLayoutChange={(next) => persist(individualLayout, next)}
            onReset={() => persist(individualLayout, defaultLayout())}
          />
        </>
      )}
    </div>
  )
}
