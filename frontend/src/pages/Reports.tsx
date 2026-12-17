import { useState } from 'react'
import { FileText, Download } from 'lucide-react'
import PageHeader from '../components/PageHeader'
import Modal from '../components/Modal'

type Basis = 'movement_date' | 'payment_date' | 'due_date'
type Status = 'all' | 'pending' | 'settled'
type Scope = 'individual' | 'general'

const BASIS_OPTIONS: { value: Basis; label: string }[] = [
  { value: 'movement_date', label: 'Lançamento' },
  { value: 'payment_date', label: 'Pagamento' },
  { value: 'due_date', label: 'Vencimento' },
]

const STATUS_OPTIONS: { value: Status; label: string }[] = [
  { value: 'all', label: 'Geral' },
  { value: 'pending', label: 'Pendente' },
  { value: 'settled', label: 'Consolidado' },
]

const SCOPE_OPTIONS: { value: Scope; label: string }[] = [
  { value: 'individual', label: 'Unitário' },
  { value: 'general', label: 'Geral' },
]

function toIso(d: Date): string {
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}

function monthRange(offset: number): { start: string; end: string } {
  const now = new Date()
  const start = new Date(now.getFullYear(), now.getMonth() + offset, 1)
  const end = new Date(now.getFullYear(), now.getMonth() + offset + 1, 0)
  return { start: toIso(start), end: toIso(end) }
}

export default function ReportsPage() {
  const now = new Date()
  const currentRange = monthRange(0)
  const [start, setStart] = useState(currentRange.start)
  const [end, setEnd] = useState(toIso(now))
  const [basis, setBasis] = useState<Basis>('due_date')
  const [status, setStatus] = useState<Status>('all')
  const [scope, setScope] = useState<Scope>('individual')
  const [open, setOpen] = useState(false)
  const [generating, setGenerating] = useState(false)
  const [error, setError] = useState<string | null>(null)

  function openModal() {
    setError(null)
    setOpen(true)
  }

  function applyPreset(kind: 'month' | 'lastMonth' | 'year') {
    if (kind === 'month') {
      setStart(monthRange(0).start)
      setEnd(toIso(new Date()))
    } else if (kind === 'lastMonth') {
      const range = monthRange(-1)
      setStart(range.start)
      setEnd(range.end)
    } else {
      setStart(`${now.getFullYear()}-01-01`)
      setEnd(toIso(new Date()))
    }
  }

  async function generate() {
    if (!start || !end) {
      setError('Informe a data inicial e a data final.')
      return
    }
    if (start > end) {
      setError('A data inicial deve ser anterior ou igual à data final.')
      return
    }

    setGenerating(true)
    setError(null)
    try {
      const params = new URLSearchParams({ start, end, basis, status, scope })
      const res = await fetch(`/api/reports/statement.pdf?${params.toString()}`, { credentials: 'include' })
      if (!res.ok) {
        let message = 'Não foi possível gerar o relatório.'
        try {
          const data = await res.json()
          if (data && data.error) message = data.error
        } catch {
          // resposta não-JSON
        }
        throw new Error(message)
      }

      const blob = await res.blob()
      const disposition = res.headers.get('Content-Disposition') || ''
      const match = /filename\*?=(?:UTF-8''|")?([^";]+)/i.exec(disposition)
      const filename = match ? decodeURIComponent(match[1].replace(/"/g, '')) : `extrato-${start}-${end}.pdf`

      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = filename
      document.body.appendChild(link)
      link.click()
      link.remove()
      setTimeout(() => URL.revokeObjectURL(url), 1000)
      setOpen(false)
    } catch (e: any) {
      setError(e?.message || 'Erro ao gerar o relatório.')
    } finally {
      setGenerating(false)
    }
  }

  return (
    <div className="space-y-4">
      <PageHeader title="Relatórios" subtitle="Exporte seus dados em PDF." />

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <button
          type="button"
          onClick={openModal}
          className="card card-pad group w-full text-left transition-all hover:-translate-y-0.5 hover:shadow-[var(--shadow-sm)]"
        >
          <div className="flex items-start gap-4">
            <div className="grid h-12 w-12 shrink-0 place-items-center rounded-2xl bg-[var(--brand-soft)] text-[var(--brand)]">
              <FileText size={22} />
            </div>
            <div className="min-w-0 flex-1">
              <div className="flex items-center justify-between gap-2">
                <h3 className="font-semibold">Extrato</h3>
                <span className="pill pill-brand">PDF</span>
              </div>
              <p className="page-sub">Receitas e despesas do período, com filtros de data e situação.</p>
              <div className="mt-3 inline-flex items-center gap-1.5 text-xs font-semibold text-[var(--brand)]">
                Gerar relatório <span aria-hidden="true">→</span>
              </div>
            </div>
          </div>
        </button>
      </div>

      <Modal title="Extrato em PDF" open={open} onClose={() => setOpen(false)} wide>
        <div className="space-y-5">
          <div>
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <span className="label !mb-0">Período</span>
              <div className="flex flex-wrap gap-1.5">
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => applyPreset('month')}>
                  Este mês
                </button>
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => applyPreset('lastMonth')}>
                  Mês anterior
                </button>
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => applyPreset('year')}>
                  Este ano
                </button>
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="label" htmlFor="report-start">De</label>
                <input
                  id="report-start"
                  type="date"
                  className="input"
                  value={start}
                  onChange={(e) => setStart(e.target.value)}
                />
              </div>
              <div>
                <label className="label" htmlFor="report-end">Até</label>
                <input
                  id="report-end"
                  type="date"
                  className="input"
                  value={end}
                  onChange={(e) => setEnd(e.target.value)}
                />
              </div>
            </div>
          </div>

          <div>
            <span className="label">Data considerada</span>
            <div className="seg w-full">
              {BASIS_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  className="seg-item flex-1 justify-center px-1.5 text-[11px] sm:text-[0.8rem]"
                  data-active={basis === opt.value ? 'true' : 'false'}
                  onClick={() => setBasis(opt.value)}
                >
                  {opt.label}
                </button>
              ))}
            </div>
            <p className="mt-1.5 text-[11px] text-[var(--muted)]">
              {basis === 'movement_date' && 'Usa a data do registro da movimentação.'}
              {basis === 'payment_date' && 'Usa a data em que a movimentação foi marcada como realizada (pagamento).'}
              {basis === 'due_date' && 'Usa a data de vencimento da movimentação.'}
            </p>
          </div>

          <div>
            <span className="label">Situação</span>
            <div className="seg w-full">
              {STATUS_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  className="seg-item flex-1 justify-center px-1.5 text-[11px] sm:text-[0.8rem]"
                  data-active={status === opt.value ? 'true' : 'false'}
                  onClick={() => setStatus(opt.value)}
                >
                  {opt.label}
                </button>
              ))}
            </div>
            <p className="mt-1.5 text-[11px] text-[var(--muted)]">
              {status === 'all' && 'Inclui movimentações realizadas e em aberto.'}
              {status === 'pending' && 'Somente movimentações em aberto (ainda não realizadas).'}
              {status === 'settled' && 'Somente movimentações realizadas/pagas.'}
            </p>
          </div>

          <div>
            <span className="label">Usuários (escopo)</span>
            <div className="seg w-full">
              {SCOPE_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  className="seg-item flex-1 justify-center px-1.5 text-[11px] sm:text-[0.8rem]"
                  data-active={scope === opt.value ? 'true' : 'false'}
                  onClick={() => setScope(opt.value)}
                >
                  {opt.label}
                </button>
              ))}
            </div>
            <p className="mt-1.5 text-[11px] text-[var(--muted)]">
              {scope === 'individual'
                ? 'Unitário: somente as movimentações do seu usuário.'
                : 'Geral: movimentações de todos os usuários juntas no mesmo relatório.'}
            </p>
          </div>

          {error && <div className="alert-error">{error}</div>}

          <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
            <button type="button" onClick={() => setOpen(false)} className="btn btn-secondary">
              Cancelar
            </button>
            <button type="button" onClick={() => void generate()} disabled={generating} className="btn btn-primary">
              <Download size={16} />
              {generating ? 'Gerando PDF...' : 'Gerar PDF'}
            </button>
          </div>
        </div>
      </Modal>
    </div>
  )
}
