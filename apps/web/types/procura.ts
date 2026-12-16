export interface OverviewMetrics {
  total_procurement_spend: string;
  total_budget_allocated: string;
  budget_committed: string;
  budget_utilisation_pct: number;
  outstanding_purchase_orders: number;
  pending_procurement_requests: number;
  outstanding_invoices: number;
  payments_awaiting_approval: number;
  payments_processing: number;
  settled_payments: number;
  active_agents: number;
  open_exceptions: number;
  flagged_suppliers: number;
  pending_approvals: number;
}

export interface Requisition {
  id: string;
  reference: string;
  department_id: string;
  title: string;
  description: string;
  category_name: string;
  quantity: number;
  estimated_amount: string;
  currency: string;
  status: string;
  needed_by_date: string;
  created_at: string;
}

export interface Supplier {
  id: string;
  supplier_code: string;
  legal_name: string;
  tax_pin: string | null;
  country_code: string;
  categories: string[];
  kyb_status: string;
  sanctions_status: string;
  risk_tier: string;
  beneficiaries: {
    id: string;
    rail_type: string;
    account_label: string;
    account_hash: string;
    currency: string;
    verification_status: string;
  }[];
}

export interface PurchaseOrder {
  id: string;
  po_number: string;
  requisition_id: string;
  supplier_id: string;
  quantity: number;
  unit_price: string;
  total_amount: string;
  currency: string;
  payment_terms_days: number;
  status: string;
  issued_at: string;
}

export interface Invoice {
  id: string;
  invoice_number: string;
  supplier_id: string;
  purchase_order_id: string | null;
  total_amount: string;
  currency: string;
  extraction_provider: string;
  three_way_match_status: string;
  status: string;
  match_details: {
    received_qty?: number;
    po_qty?: number;
    discrepancies?: string[];
  };
  created_at: string;
}

export interface Transaction {
  id: string;
  transaction_reference: string;
  invoice_id: string;
  supplier_id: string;
  agent_id: string;
  mandate_id: string;
  mandate_version: number;
  amount: string;
  currency: string;
  rail_type: string;
  state: string;
  provider_reference: string | null;
  failure_reason: string | null;
  created_at: string;
}

export interface AgentRecord {
  id: string;
  agent_code: string;
  name: string;
  classification: string;
  autonomy_level: string;
  status: string;
  attestation_hash: string;
  capabilities: string[];
}

export interface MandateRecord {
  id: string;
  mandate_reference: string;
  version: number;
  agent_id: string;
  permitted_categories: string[];
  permitted_currencies: string[];
  permitted_rails: string[];
  permitted_countries: string[];
  valid_from: string;
  valid_until: string;
  status: string;
  revocation_reason: string | null;
  limits: {
    currency: string;
    max_per_transaction: string;
    daily_limit: string;
    monthly_limit: string;
    aggregate_exposure_limit: string;
    step_up_threshold: string;
    max_tx_per_day: number;
  } | null;
}

export interface AuditEventRecord {
  id: string;
  seq_number: number;
  actor_type: string;
  actor_id: string;
  event_type: string;
  resource_type: string;
  resource_id: string;
  transaction_reference: string | null;
  payload: Record<string, unknown>;
  event_hash: string;
  created_at: string;
}
