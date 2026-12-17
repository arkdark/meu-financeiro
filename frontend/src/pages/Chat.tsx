import { useEffect, useMemo, useRef, useState } from 'react'
import type { FormEvent, KeyboardEvent } from 'react'
import { NavLink } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import remarkBreaks from 'remark-breaks'
import {
  MessageSquare,
  Send,
  Plus,
  Settings2,
  Trash2,
  Menu,
  X,
  LayoutDashboard,
} from 'lucide-react'
import { api } from '../api/client'
import Modal from '../components/Modal'
import ThemeToggle from '../components/ThemeToggle'

type ProviderOption = { id: string; name: string; base_url: string; models: string[] }
type ModelOption = { id: string; name: string }
type PersonalityOption = { id: string; name: string; description: string }
type AiOptions = { providers: ProviderOption[]; personalities: PersonalityOption[] }

type AiSettings = {
  provider: string
  model: string
  personality: string
  has_nvidia_key: boolean
  has_openrouter_key: boolean
  can_edit: boolean
}

type ConversationSummary = {
  id: number
  title: string
  created_at?: string | null
  updated_at?: string | null
  message_count: number
  preview: string
}

type ChatMessage = {
  id: number
  role: 'user' | 'assistant'
  content: string
  model?: string | null
  created_at?: string | null
}

type AiAction = {
  id: number
  conversation_id?: number
  message_id?: number | null
  tool_name: string
  arguments?: Record<string, unknown>
  summary: string
  status: 'pending' | 'approved' | 'rejected' | 'failed'
  result?: { message?: string; [key: string]: unknown } | null
  error?: string | null
  created_at?: string | null
  resolved_at?: string | null
}

type ConversationDetail = ConversationSummary & { messages: ChatMessage[]; actions?: AiAction[] }

function ActionCard({
  action,
  busy,
  onResolve,
}: {
  action: AiAction
  busy: boolean
  onResolve: (id: number, decision: 'approve' | 'reject') => void
}) {
  const pending = action.status === 'pending'
  const resultMessage = action.result && typeof action.result === 'object' ? action.result.message : null
  const pillClass =
    action.status === 'approved'
      ? 'pill-receita'
      : action.status === 'failed'
        ? 'pill-danger'
        : action.status === 'rejected'
          ? 'pill-neutral'
          : 'pill-brand'
  const statusLabel =
    action.status === 'approved'
      ? 'Executada'
      : action.status === 'failed'
        ? 'Falhou'
        : action.status === 'rejected'
          ? 'Cancelada'
          : 'Ação proposta'

  return (
    <div
      className={`rounded-2xl border px-4 py-3 text-sm ${
        pending ? 'border-[var(--brand)] bg-[var(--brand-soft)]' : 'border-[var(--line)] bg-[var(--surface-2)]'
      }`}
    >
      <div className="flex flex-wrap items-center gap-2">
        <span className={`pill ${pillClass}`}>{statusLabel}</span>
        <span className="font-medium">{action.summary || action.tool_name}</span>
      </div>
      {pending && (
        <p className="mt-1.5 text-[11px] text-[var(--muted)]">
          A IA precisa da sua permissão para executar esta alteração.
        </p>
      )}
      {action.status === 'approved' && (
        <p className="mt-1.5 text-[11px] text-[var(--receita)]">
          {resultMessage || 'Ação aplicada com sucesso.'}
        </p>
      )}
      {action.status === 'rejected' && (
        <p className="mt-1.5 text-[11px] text-[var(--muted)]">Ação cancelada pelo usuário.</p>
      )}
      {action.status === 'failed' && (
        <p className="mt-1.5 text-[11px] text-[var(--danger)]">
          Falhou: {action.error || 'não foi possível executar a ação.'}
        </p>
      )}
      {pending && (
        <div className="mt-2.5 flex flex-wrap justify-end gap-2">
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            disabled={busy}
            onClick={() => onResolve(action.id, 'reject')}
          >
            Cancelar
          </button>
          <button
            type="button"
            className="btn btn-primary btn-sm"
            disabled={busy}
            onClick={() => onResolve(action.id, 'approve')}
          >
            {busy ? 'Processando...' : 'Confirmar'}
          </button>
        </div>
      )}
    </div>
  )
}

type SettingsForm = { provider: string; model: string; apiKey: string }

const SUGGESTIONS = [
  'Resumo do mês atual',
  'Quais foram minhas maiores despesas?',
  'Como posso melhorar minhas finanças?',
  'Como usar os relatórios?',
]

export default function ChatPage() {
  const qc = useQueryClient()

  const optionsQuery = useQuery({
    queryKey: ['ai-options'],
    queryFn: () => api.get<AiOptions>('/api/ai/options'),
  })
  const settingsQuery = useQuery({
    queryKey: ['ai-settings'],
    queryFn: () => api.get<{ settings: AiSettings }>('/api/ai/settings'),
  })
  const conversationsQuery = useQuery({
    queryKey: ['ai-conversations'],
    queryFn: () => api.get<{ items: ConversationSummary[] }>('/api/ai/conversations'),
  })

  const [activeId, setActiveId] = useState<number | null>(null)
  const [input, setInput] = useState('')
  const [sending, setSending] = useState(false)
  const [pendingText, setPendingText] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [settingsOpen, setSettingsOpen] = useState(false)
  const [settingsError, setSettingsError] = useState<string | null>(null)
  const [form, setForm] = useState<SettingsForm>({ provider: 'nvidia', model: '', apiKey: '' })

  const initializedRef = useRef(false)
  const bottomRef = useRef<HTMLDivElement | null>(null)
  const textareaRef = useRef<HTMLTextAreaElement | null>(null)

  const conversationQuery = useQuery({
    queryKey: ['ai-conversation', activeId],
    queryFn: () => api.get<{ conversation: ConversationDetail }>(`/api/ai/conversations/${activeId}`),
    enabled: activeId !== null,
  })

  const modelsQuery = useQuery({
    queryKey: ['ai-models', settingsQuery.data?.settings?.provider],
    queryFn: () =>
      api.get<{ provider: string; models: ModelOption[] }>(
        `/api/ai/models?provider=${encodeURIComponent(settingsQuery.data?.settings?.provider || '')}`,
      ),
    enabled: Boolean(settingsQuery.data?.settings?.provider),
    staleTime: 5 * 60 * 1000,
    retry: false,
  })

  const formModelsQuery = useQuery({
    queryKey: ['ai-models', form.provider],
    queryFn: () =>
      api.get<{ provider: string; models: ModelOption[] }>(
        `/api/ai/models?provider=${encodeURIComponent(form.provider)}`,
      ),
    enabled: settingsOpen && Boolean(form.provider),
    staleTime: 5 * 60 * 1000,
    retry: false,
  })

  const conversations = conversationsQuery.data?.items ?? []
  const settings = settingsQuery.data?.settings
  const providers = optionsQuery.data?.providers ?? []
  const actions = conversationQuery.data?.conversation.actions ?? []

  const currentProvider = useMemo(
    () => providers.find((provider) => provider.id === settings?.provider),
    [providers, settings?.provider],
  )

  const headerModels = useMemo(() => {
    if (!settings) return []
    const set = new Set<string>((modelsQuery.data?.models ?? []).map((model) => model.id))
    for (const model of currentProvider?.models ?? []) set.add(model)
    if (settings.model) set.add(settings.model)
    return Array.from(set)
  }, [currentProvider, settings, modelsQuery.data])

  useEffect(() => {
    if (initializedRef.current) return
    const items = conversationsQuery.data?.items
    if (!items) return
    initializedRef.current = true
    if (items.length > 0) setActiveId(items[0].id)
  }, [conversationsQuery.data])

  useEffect(() => {
    setError(null)
  }, [activeId])

  const messages = conversationQuery.data?.conversation.messages ?? []

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [activeId, messages.length, pendingText, sending])

  useEffect(() => {
    const el = textareaRef.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`
  }, [input])

  const deleteConversation = useMutation({
    mutationFn: (id: number) => api.del(`/api/ai/conversations/${id}`),
    onSuccess: async (_data, id) => {
      await qc.invalidateQueries({ queryKey: ['ai-conversations'] })
      if (activeId === id) setActiveId(null)
    },
    onError: (e: any) => alert(e?.message || 'Erro ao excluir conversa.'),
  })

  const updateModel = useMutation({
    mutationFn: (model: string) => api.put('/api/ai/settings', { model }),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ['ai-settings'] })
    },
    onError: (e: any) => setError(e?.message || 'Erro ao trocar o modelo.'),
  })

  const resolveAction = useMutation({
    mutationFn: ({ actionId, decision }: { actionId: number; decision: 'approve' | 'reject' }) =>
      api.post(`/api/ai/actions/${actionId}/resolve`, { decision }),
    onSuccess: async () => {
      if (activeId !== null) await qc.invalidateQueries({ queryKey: ['ai-conversation', activeId] })
      await qc.invalidateQueries({ queryKey: ['ai-conversations'] })
    },
    onError: (e: any) => setError(e?.message || 'Erro ao processar a ação.'),
  })

  const saveSettings = useMutation({
    mutationFn: async () => {
      const payload: Record<string, unknown> = {
        provider: form.provider,
        model: form.model.trim(),
      }
      if (form.apiKey.trim()) payload.api_key = form.apiKey.trim()
      return api.put('/api/ai/settings', payload)
    },
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ['ai-settings'] })
      setSettingsOpen(false)
    },
    onError: (e: any) => setSettingsError(e?.message || 'Erro ao salvar a configuração.'),
  })

  function openSettings() {
    if (!settings) return
    setForm({
      provider: settings.provider,
      model: settings.model,
      apiKey: '',
    })
    setSettingsError(null)
    setSettingsOpen(true)
  }

  function handleProviderChange(providerId: string) {
    const provider = providers.find((item) => item.id === providerId)
    setForm((prev) => ({
      ...prev,
      provider: providerId,
      model: provider?.models?.[0] ?? prev.model,
    }))
  }

  function startNewChat() {
    setActiveId(null)
    setInput('')
    setError(null)
    setSidebarOpen(false)
  }

  function handleDeleteConversation(id: number) {
    if (confirm('Excluir esta conversa?')) deleteConversation.mutate(id)
  }

  function handleResolveAction(actionId: number, decision: 'approve' | 'reject') {
    setError(null)
    resolveAction.mutate({ actionId, decision })
  }

  async function sendMessage(textOverride?: string) {
    const text = (textOverride ?? input).trim()
    if (!text || sending) return
    setSending(true)
    setError(null)
    setPendingText(text)
    let convId = activeId
    try {
      if (!convId) {
        const created = await api.post<{ conversation: ConversationDetail }>('/api/ai/conversations', {})
        convId = created.conversation.id
        setActiveId(convId)
        await qc.invalidateQueries({ queryKey: ['ai-conversations'] })
      }
      await api.post(`/api/ai/conversations/${convId}/messages`, { content: text })
      if (!textOverride) setInput('')
      await Promise.all([
        qc.invalidateQueries({ queryKey: ['ai-conversation', convId] }),
        qc.invalidateQueries({ queryKey: ['ai-conversations'] }),
      ])
    } catch (e: any) {
      setError(e?.message || 'Não foi possível enviar a mensagem.')
    } finally {
      setPendingText(null)
      setSending(false)
    }
  }

  function onInputKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      void sendMessage()
    }
  }

  const keyConfigured = settings
    ? settings.provider === 'nvidia'
      ? settings.has_nvidia_key
      : settings.has_openrouter_key
    : false

  const formKeyConfigured = settings
    ? form.provider === 'nvidia'
      ? settings.has_nvidia_key
      : settings.has_openrouter_key
    : false

  const staticModelSuggestions = providers.find((provider) => provider.id === form.provider)?.models ?? []
  const providerModels = formModelsQuery.data?.models ?? []
  const modelSuggestions = Array.from(
    new Set([...providerModels.map((model) => model.id), ...staticModelSuggestions]),
  )

  function renderSidebar() {
    return (
      <div className="flex h-full min-h-0 flex-col">
        <div className="flex items-center justify-between gap-2 px-3 py-3">
          <NavLink
            to="/"
            onClick={() => setSidebarOpen(false)}
            className="flex min-w-0 items-center gap-2.5"
          >
            <img src="/logo.svg" alt="" className="h-8 w-8 shrink-0 rounded-lg shadow-xs" />
            <div className="min-w-0">
              <div className="truncate text-sm font-semibold leading-tight">Meu Financeiro</div>
              <div className="text-[11px] text-[var(--muted)]">Chat IA</div>
            </div>
          </NavLink>
          <button
            type="button"
            onClick={() => setSidebarOpen(false)}
            className="icon-btn md:hidden"
            aria-label="Fechar menu"
          >
            <X size={18} />
          </button>
        </div>

        <div className="px-3 pb-3">
          <button type="button" onClick={startNewChat} className="btn btn-primary w-full">
            <Plus size={16} /> Novo chat
          </button>
        </div>

        <div className="min-h-0 flex-1 overflow-y-auto border-t border-[var(--line)]">
          <div className="px-4 pb-1 pt-3 text-[11px] font-semibold uppercase tracking-wide text-[var(--muted)]">
            Conversas
          </div>
          {conversations.length === 0 ? (
            <div className="px-4 py-4 text-xs text-[var(--muted)]">Nenhuma conversa ainda.</div>
          ) : (
            <div className="space-y-0.5 px-2 pb-2">
              {conversations.map((conversation) => (
                <div
                  key={conversation.id}
                  className={`group flex items-start gap-1 rounded-xl px-2 py-2 transition-colors ${
                    activeId === conversation.id ? 'bg-[var(--brand-soft)]' : 'hover:bg-[var(--surface-2)]'
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => {
                      setActiveId(conversation.id)
                      setSidebarOpen(false)
                    }}
                    className="min-w-0 flex-1 text-left"
                  >
                    <div className="truncate text-sm font-medium">{conversation.title}</div>
                    <div className="truncate text-[11px] text-[var(--muted)]">
                      {conversation.preview || `${conversation.message_count} mensagem(ns)`}
                    </div>
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDeleteConversation(conversation.id)}
                    className="icon-btn icon-btn-danger h-7 w-7 shrink-0"
                    title="Excluir conversa"
                    aria-label="Excluir conversa"
                  >
                    <Trash2 size={14} />
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="space-y-1 border-t border-[var(--line)] p-2">
          <NavLink
            to="/"
            onClick={() => setSidebarOpen(false)}
            className="flex items-center gap-2 rounded-xl px-3 py-2 text-sm text-[var(--muted)] transition-colors hover:bg-[var(--surface-2)] hover:text-[var(--ink)]"
          >
            <LayoutDashboard size={16} /> Voltar ao app
          </NavLink>
          <div className="flex items-center justify-between gap-2 px-1">
            <div className="min-w-0 px-2">
              <div className="truncate text-[11px] font-medium text-[var(--muted)]">
                {settings ? currentProvider?.name || settings.provider : 'Carregando...'}
              </div>
              <div className="truncate text-[11px] text-[var(--faint)]" title={settings?.model}>
                {settings?.model || ''}
              </div>
            </div>
            <div className="flex shrink-0 items-center gap-1">
              <ThemeToggle />
              {settings?.can_edit && (
                <button
                  type="button"
                  className="icon-btn"
                  onClick={openSettings}
                  title="Configurar chat"
                  aria-label="Configurar chat"
                >
                  <Settings2 size={18} />
                </button>
              )}
            </div>
          </div>
        </div>
      </div>
    )
  }

  return (
    <>
      <div className="flex h-full w-full overflow-hidden bg-[var(--bg)]">
        <aside className="hidden w-72 shrink-0 flex-col border-r border-[var(--line)] bg-[var(--surface)] md:flex">
          {renderSidebar()}
        </aside>

        {sidebarOpen && (
          <div className="fixed inset-0 z-50 md:hidden">
            <div
              className="absolute inset-0 bg-black/50 backdrop-blur-[2px]"
              onClick={() => setSidebarOpen(false)}
            />
            <aside className="absolute inset-y-0 left-0 w-72 max-w-[85vw] border-r border-[var(--line)] bg-[var(--surface)] shadow-2xl">
              {renderSidebar()}
            </aside>
          </div>
        )}

        <main className="flex min-w-0 flex-1 flex-col">
          <header className="glass flex h-14 shrink-0 items-center justify-between gap-2 border-b border-[var(--line)] px-2 sm:px-4">
            <div className="flex min-w-0 items-center gap-1.5">
              <button
                type="button"
                onClick={() => setSidebarOpen(true)}
                className="icon-btn md:hidden"
                aria-label="Abrir histórico e configurações"
                title="Histórico e configurações"
              >
                <Menu size={20} />
              </button>
              <div className="min-w-0">
                <div className="truncate text-sm font-semibold">
                  {activeId ? conversationQuery.data?.conversation.title || 'Conversa' : 'Novo chat'}
                </div>
                <div className="truncate text-[11px] text-[var(--muted)]">
                  {settings ? `${currentProvider?.name || settings.provider} · ${settings.model}` : 'Carregando...'}
                </div>
              </div>
            </div>

            <div className="flex shrink-0 items-center gap-1.5">
              {settings?.can_edit ? (
                <select
                  className="select w-auto max-w-[140px] py-1.5 text-[11px] sm:max-w-[220px] sm:text-xs"
                  value={settings.model}
                  onChange={(event) => updateModel.mutate(event.target.value)}
                  disabled={updateModel.isPending}
                  title="Modelo em uso (configuração global)"
                  aria-label="Modelo em uso"
                >
                  {headerModels.map((model) => (
                    <option key={model} value={model}>
                      {model}
                    </option>
                  ))}
                </select>
              ) : (
                <span
                  className="pill pill-brand max-w-[120px] truncate sm:max-w-[180px]"
                  title={`Modelo em uso: ${settings?.model || '-'}`}
                >
                  {settings?.model || '—'}
                </span>
              )}
              {settings?.can_edit && (
                <button
                  type="button"
                  onClick={openSettings}
                  className="icon-btn md:hidden"
                  title="Configurar chat"
                  aria-label="Configurar chat"
                >
                  <Settings2 size={18} />
                </button>
              )}
              <button
                type="button"
                onClick={startNewChat}
                className="icon-btn md:hidden"
                title="Novo chat"
                aria-label="Novo chat"
              >
                <Plus size={18} />
              </button>
            </div>
          </header>

          <div className="min-h-0 flex-1 overflow-y-auto">
            {activeId !== null && conversationQuery.isLoading ? (
              <div className="flex h-full items-center justify-center text-sm text-[var(--muted)]">
                Carregando conversa...
              </div>
            ) : messages.length === 0 && !pendingText && !sending ? (
              <div className="mx-auto flex min-h-full w-full max-w-3xl flex-col items-center justify-center gap-3 px-4 py-10 text-center">
                <div className="grid h-12 w-12 place-items-center rounded-2xl bg-[var(--brand-soft)] text-[var(--brand)]">
                  <MessageSquare size={24} />
                </div>
                <div>
                  <h3 className="text-lg font-semibold">Como posso ajudar?</h3>
                  <p className="page-sub">
                    Pergunte sobre suas movimentações, peça um resumo do mês ou dicas para melhorar suas finanças.
                  </p>
                </div>
                <div className="mt-1 flex flex-wrap justify-center gap-2">
                  {SUGGESTIONS.map((suggestion) => (
                    <button
                      key={suggestion}
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={() => void sendMessage(suggestion)}
                      disabled={sending}
                    >
                      {suggestion}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              <div className="mx-auto w-full max-w-3xl space-y-6 px-4 py-6 sm:px-6">
                {messages.map((message) => {
                  const messageActions = actions.filter((action) => action.message_id === message.id)
                  return (
                    <div key={message.id} className="space-y-2">
                      <div
                        className={`flex gap-3 ${message.role === 'user' ? 'justify-end' : 'justify-start'}`}
                      >
                        {message.role === 'assistant' && (
                          <img
                            src="/logo.svg"
                            alt=""
                            className="mt-0.5 h-7 w-7 shrink-0 rounded-lg shadow-xs"
                          />
                        )}
                        {message.role === 'user' ? (
                          <div className="max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-br-md bg-[var(--brand-solid)] px-4 py-2.5 text-sm text-white">
                            {message.content}
                          </div>
                        ) : (
                          <div className="chat-md min-w-0 flex-1 pt-0.5">
                            <ReactMarkdown remarkPlugins={[remarkGfm, remarkBreaks]}>
                              {message.content}
                            </ReactMarkdown>
                          </div>
                        )}
                      </div>
                      {messageActions.length > 0 && (
                        <div className="space-y-2 pl-10">
                          {messageActions.map((action) => (
                            <ActionCard
                              key={action.id}
                              action={action}
                              busy={
                                resolveAction.isPending && resolveAction.variables?.actionId === action.id
                              }
                              onResolve={handleResolveAction}
                            />
                          ))}
                        </div>
                      )}
                    </div>
                  )
                })}

                {pendingText && (
                  <div className="flex justify-end">
                    <div className="max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-br-md bg-[var(--brand-solid)] px-4 py-2.5 text-sm text-white">
                      {pendingText}
                    </div>
                  </div>
                )}

                {sending && (
                  <div className="flex items-start gap-3">
                    <img src="/logo.svg" alt="" className="mt-0.5 h-7 w-7 shrink-0 rounded-lg shadow-xs" />
                    <div className="pt-0.5 text-sm text-[var(--muted)]">
                      <span className="animate-pulse">Pensando...</span>
                    </div>
                  </div>
                )}
                <div ref={bottomRef} />
              </div>
            )}
          </div>

          <div className="shrink-0 border-t border-[var(--line)] bg-[var(--surface)]">
            <div
              className="mx-auto w-full max-w-3xl px-4 pt-3 sm:px-6"
              style={{ paddingBottom: 'max(0.75rem, env(safe-area-inset-bottom))' }}
            >
              {!keyConfigured && (
                <div className="mb-2 flex flex-wrap items-center justify-between gap-2 rounded-xl bg-[var(--despesa-soft)] px-3 py-2 text-xs text-[var(--despesa)]">
                  <span>
                    Chat sem API key configurada.{' '}
                    {settings?.can_edit ? 'Abra Configurar para adicionar.' : 'Peça ao administrador para configurar.'}
                  </span>
                  {settings?.can_edit && (
                    <button type="button" className="btn btn-secondary btn-sm" onClick={openSettings}>
                      Configurar
                    </button>
                  )}
                </div>
              )}
              {error && <div className="alert-error mb-2">{error}</div>}
              <div className="relative rounded-2xl border border-[var(--line)] bg-[var(--surface)] shadow-xs transition focus-within:border-[var(--brand)] focus-within:ring-2 focus-within:ring-[var(--brand-ring)]">
                <textarea
                  ref={textareaRef}
                  value={input}
                  onChange={(event) => setInput(event.target.value)}
                  onKeyDown={onInputKeyDown}
                  rows={1}
                  placeholder="Pergunte algo sobre suas finanças..."
                  className="block max-h-40 w-full resize-none bg-transparent px-4 py-3 pr-14 text-sm leading-relaxed outline-none"
                  style={{ minHeight: '2.75rem' }}
                  aria-label="Mensagem"
                />
                <button
                  type="button"
                  onClick={() => void sendMessage()}
                  disabled={!input.trim() || sending}
                  className="absolute bottom-2 right-2 grid h-9 w-9 place-items-center rounded-xl bg-[var(--brand-solid)] text-white transition hover:bg-[var(--brand-solid-hover)] disabled:opacity-40"
                  aria-label="Enviar mensagem"
                  title="Enviar mensagem"
                >
                  <Send size={16} />
                </button>
              </div>
              <p className="mt-1.5 text-center text-[10px] text-[var(--muted)]">
                Enter envia · Shift+Enter quebra linha · A IA consulta os dados reais do sistema.
              </p>
            </div>
          </div>
        </main>
      </div>

      <Modal title="Configuração do chat" open={settingsOpen} onClose={() => setSettingsOpen(false)} wide>
        <form
          className="space-y-4"
          onSubmit={(event: FormEvent) => {
            event.preventDefault()
            saveSettings.mutate()
          }}
        >
          <div className="rounded-xl bg-[var(--surface-2)] px-3 py-2.5 text-xs text-[var(--muted)]">
            A configuração é global e vale para todos os usuários. Somente administradores podem alterá-la.
          </div>

          <div>
            <label className="label" htmlFor="ai-provider">Provedor</label>
            <select
              id="ai-provider"
              className="select"
              value={form.provider}
              onChange={(event) => handleProviderChange(event.target.value)}
            >
              {providers.map((provider) => (
                <option key={provider.id} value={provider.id}>
                  {provider.name}
                </option>
              ))}
            </select>
            {providers.find((provider) => provider.id === form.provider) && (
              <p className="mt-1.5 text-[11px] text-[var(--muted)]">
                Endpoint: {providers.find((provider) => provider.id === form.provider)?.base_url}
              </p>
            )}
          </div>

          <div>
            <label className="label" htmlFor="ai-key">API key</label>
            <input
              id="ai-key"
              type="password"
              className="input"
              value={form.apiKey}
              onChange={(event) => setForm({ ...form, apiKey: event.target.value })}
              placeholder={formKeyConfigured ? 'API key configurada — deixe em branco para manter' : 'Informe a API key do provedor'}
              autoComplete="off"
            />
            <p className="mt-1.5 text-[11px] text-[var(--muted)]">
              {formKeyConfigured
                ? 'Já existe uma API key salva para este provedor.'
                : 'Nenhuma API key salva para este provedor.'}
            </p>
          </div>

          <div>
            <label className="label" htmlFor="ai-model">Modelo</label>
            <input
              id="ai-model"
              className="input"
              list="ai-model-list"
              value={form.model}
              onChange={(event) => setForm({ ...form, model: event.target.value })}
              placeholder="ex.: meta/llama-3.3-70b-instruct"
              required
            />
            <datalist id="ai-model-list">
              {modelSuggestions.map((model) => (
                <option key={model} value={model} />
              ))}
            </datalist>
            {formModelsQuery.isLoading && (
              <p className="mt-1.5 text-[11px] text-[var(--muted)]">Carregando modelos do provedor...</p>
            )}
            {formModelsQuery.isError && (
              <p className="mt-1.5 text-[11px] text-[var(--danger)]">
                Não foi possível carregar a lista: {(formModelsQuery.error as Error).message}. Você ainda pode digitar
                o ID do modelo.
              </p>
            )}
            {!formModelsQuery.isLoading && !formModelsQuery.isError && providerModels.length > 0 && (
              <p className="mt-1.5 text-[11px] text-[var(--muted)]">
                {providerModels.length} modelo(s) disponível(is) no provedor. Escolha na lista ou digite o ID.
              </p>
            )}
            {!formModelsQuery.isLoading && !formModelsQuery.isError && providerModels.length === 0 && (
              <p className="mt-1.5 text-[11px] text-[var(--muted)]">
                Escolha uma sugestão ou digite o ID exato do modelo no provedor.
              </p>
            )}
          </div>

          <div className="rounded-xl border border-[var(--line)] bg-[var(--surface-2)] px-3 py-2.5 text-xs text-[var(--muted)]">
            <div className="font-semibold text-[var(--ink)]">Personalidade fixa: especialista único</div>
            <p className="mt-1">
              A IA combina as três personalidades ativas — <b>lançamentos</b>, <b>consultor financeiro/analista</b> e{' '}
              <b>guia do sistema</b>. Não é necessário escolher.
            </p>
          </div>

          {settingsError && <div className="alert-error">{settingsError}</div>}

          <div className="flex justify-end gap-3 pt-2">
            <button type="button" className="btn btn-secondary" onClick={() => setSettingsOpen(false)}>
              Cancelar
            </button>
            <button type="submit" className="btn btn-primary" disabled={saveSettings.isPending || !form.model.trim()}>
              {saveSettings.isPending ? 'Salvando...' : 'Salvar'}
            </button>
          </div>
        </form>
      </Modal>
    </>
  )
}
