export type User = {
  id: number;
  name: string;
  username: string;
  is_admin: boolean;
  active: boolean;
  created_at?: string | null;
  preferences?: Preferences;
};

export type DashboardWidgetId = 'cards' | 'expense_bars' | 'expense_ranking';
export type DashboardWidget = { id: DashboardWidgetId; visible: boolean };
export type DashboardLayout = { individual: DashboardWidget[]; general: DashboardWidget[] };
export type Preferences = { dashboard: DashboardLayout };

export type CaixaAccount = {
  id: number;
  name: string;
  kind: 'despesa' | 'receita';
  expense_type: 'fixa' | 'variavel' | null;
  color: string | null;
  active: boolean;
};

export type Movement = {
  id: number;
  caixa_account_id: number;
  caixa_account_name?: string | null;
  kind?: 'despesa' | 'receita' | null;
  user_id: number;
  user_name?: string | null;
  description: string;
  amount: number;
  movement_date: string;
  due_date: string;
  is_realized: boolean;
  realized_at?: string | null;
};

export type DashboardCards = {
  wallet_balance: number;
  credit_received: number;
  credit_to_receive: number;
  expenses_paid: number;
  expenses_open: number;
  expense_change_pct: number | null;
  total_previsto_atual: number;
  total_previsto_anterior: number;
};

export type ExpenseByAccount = {
  account_id: number;
  name: string;
  color: string | null;
  expense_type: 'fixa' | 'variavel' | null;
  paid: number;
  open: number;
  prev_paid: number;
  prev_open: number;
};

export type DashboardScope = { cards: DashboardCards; expense_by_account: ExpenseByAccount[] };
export type DashboardResponse = {
  month: string;
  previous_month: string;
  individual: DashboardScope;
  general: DashboardScope;
};
