export interface TenantInfo {
  id: string;
  slug: string;
  name: string;
  currency_code: string;
  country_phone_code: string;
  timezone: string;
  branding: Record<string, string>;
}

export interface UserProfile {
  id: string;
  username: string;
  full_name: string;
  email: string;
  phone: string;
  role: string;
  role_label: string;
  is_active: boolean;
  is_2fa_enabled: boolean;
  section_permissions: string[];
  effective_permissions: string[];
  default_landing_route: string;
  city: string;
  sub_district: string;
  ward: string;
  last_login: string | null;
  created_at: string;
}

export interface LoginOut {
  requires_2fa: boolean;
  user: UserProfile | null;
  detail: string;
}

export interface PermissionItem {
  key: string;
  label: string;
  group: string;
}

export interface RoleOption {
  value: string;
  label: string;
  default_permissions: string[];
}

export interface PermissionCatalog {
  roles: RoleOption[];
  permissions: PermissionItem[];
}

export interface SessionItem {
  id: string;
  session_prefix: string;
  username: string;
  ip_address: string | null;
  user_agent: string;
  last_seen_at: string;
  created_at: string;
  is_current: boolean;
}

export interface AuditLogItem {
  id: string;
  actor_username: string;
  action: string;
  target_type: string;
  target_id: string;
  ip_address: string | null;
  request_id: string;
  diff: Record<string, unknown>;
  created_at: string;
}

export interface AuditLogPage {
  items: AuditLogItem[];
  next_cursor: string | null;
  total_count: number;
}

export interface FavoriteItem {
  id: string;
  route_key: string;
  label: string;
  sort_order: number;
}

export interface TwoFactorSetupOut {
  secret: string;
  provisioning_uri: string;
}

// --- Step 2: Network Core ---

export interface NetworkSummary {
  total_routers: number;
  online_routers: number;
  offline_routers: number;
  total_pools: number;
  total_bandwidth_profiles: number;
  total_pcq_pools: number;
  active_hotspot: number;
  active_pppoe: number;
  active_static: number;
}

export interface RouterItem {
  id: string;
  name: string;
  description: string;
  ip_address: string;
  api_port: number;
  rest_port: number;
  transport_mode: string;
  tunnel_type: string;
  api_username: string;
  has_api_password: boolean;
  api_password_hint: string;
  wg_public_key: string;
  wg_assigned_ip: string | null;
  ovpn_profile_name: string;
  is_enabled: boolean;
  premium_edge_enabled: boolean;
  status: string;
  routeros_version: string;
  cpu_load: number;
  memory_used_pct: number;
  uptime_str: string;
  active_hotspot_count: number;
  active_pppoe_count: number;
  active_static_count: number;
  last_seen_at: string | null;
  last_error: string;
  created_at: string;
}

export type TopologyNodeType = "isp" | "mikrotik" | "router" | "switch" | "ap" | "olt";

export interface TopologyNodeItem {
  id: string;
  parent_id: string | null;
  router_id: string | null;
  name: string;
  node_type: TopologyNodeType;
  ip_address: string;
  link_label: string;
  status: string;
  sort_order: number;
  notes: string;
  is_mikrotik_linked: boolean;
  routeros_version: string;
  cpu_load: number;
  memory_used_pct: number;
  uptime_str: string;
  active_hotspot_count: number;
  active_pppoe_count: number;
  active_static_count: number;
}

export interface UnplacedRouterItem {
  id: string;
  name: string;
  ip_address: string;
  status: string;
}

export interface TopologyTreeResponse {
  nodes: TopologyNodeItem[];
  unplaced_routers: UnplacedRouterItem[];
}

export interface OnboardingScriptOut {
  router_id: string;
  router_name: string;
  tunnel_type: string;
  wg_public_key: string;
  wg_assigned_ip: string | null;
  ovpn_profile_name: string;
  script_rsc: string;
}

export interface IpPoolItem {
  id: string;
  router_id: string;
  router_name: string;
  name: string;
  range_ip: string;
  pool_type: string;
  sync_status: string;
  last_synced_at: string | null;
  last_sync_error: string;
  created_at: string;
}

export interface BandwidthProfileItem {
  id: string;
  name: string;
  rate_download: number;
  rate_download_unit: string;
  rate_upload: number;
  rate_upload_unit: string;
  burst_enabled: boolean;
  burst_limit_down: string;
  burst_limit_up: string;
  burst_threshold_down: string;
  burst_threshold_up: string;
  burst_time: string;
  priority: number;
  created_at: string;
}

export interface PcqPoolItem {
  id: string;
  name: string;
  shared_download: number;
  shared_download_unit: string;
  shared_upload: number;
  shared_upload_unit: string;
  created_at: string;
}

export interface RouterBackupItem {
  id: string;
  router_id: string;
  router_name: string;
  filename: string;
  backup_type: string;
  size_bytes: number;
  status: string;
  error_message: string;
  content_preview: string;
  created_at: string;
}

// --- Step 3: Plans, FUP, Customers, Blocklist, Subscriptions & Live Dashboard ---

export interface PlanItem {
  id: string;
  name: string;
  service_type: string;
  plan_type: string;
  bandwidth_id: string | null;
  bandwidth_name: string;
  pcq_pool_id: string | null;
  pcq_pool_name: string;
  priority_tier: number;
  price: string;
  shared_users: number;
  time_limit_minutes: number | null;
  data_limit_mb: number | null;
  validity_value: number;
  validity_unit: string;
  router_id: string;
  router_name: string;
  active_pool_id: string | null;
  active_pool_name: string;
  expired_pool_id: string | null;
  expired_pool_name: string;
  is_enabled: boolean;
  client_can_purchase: boolean;
  is_popular: boolean;
  is_tv_phone_combo: boolean;
  is_tv_plan: boolean;
  hide_from_main_cards: boolean;
  created_at: string;
}

export interface FupItem {
  id: string;
  name: string;
  router_id: string;
  router_name: string;
  service_type: string;
  target_plan_id: string;
  target_plan_name: string;
  fallback_plan_id: string;
  fallback_plan_name: string;
  data_limit_value: number;
  data_limit_unit: string;
  limit_period: string;
  is_active: boolean;
  created_at: string;
}

export interface CustomerItem {
  id: string;
  username: string;
  full_name: string;
  phone: string;
  email: string;
  service_type: string;
  router_id: string | null;
  router_name: string;
  sms_group_name: string;
  balance: string;
  address: string;
  latitude: string | null;
  longitude: string | null;
  ip_address: string;
  mac_address: string;
  custom_attributes: Record<string, string>;
  current_plan_name: string;
  current_status: string;
  is_active: boolean;
  created_at: string;
}

export interface CustomerMapPoint {
  id: string;
  username: string;
  full_name: string;
  phone: string;
  address: string;
  latitude: number | null;
  longitude: number | null;
  service_type: string;
  router_id: string | null;
  router_name: string;
  balance: string;
  ip_address: string;
  mac_address: string;
  current_plan_name: string;
  current_status: string;
  is_online: boolean;
  expires_on: string | null;
}

export interface CustomerMapSummary {
  total: number;
  mapped: number;
  unmapped: number;
  online: number;
  active: number;
  grace: number;
  expired: number;
  customers: CustomerMapPoint[];
}

export interface BlockedEntityItem {
  id: string;
  block_type: string;
  value_normalized: string;
  display_value: string;
  name: string;
  reason: string;
  blocked_by: string;
  created_at: string;
}

export interface SubscriptionItem {
  id: string;
  invoice_no: string;
  customer_id: string;
  username: string;
  customer_name: string;
  plan_id: string;
  plan_name: string;
  router_id: string;
  router_name: string;
  service_type: string;
  status: string;
  payment_method: string;
  amount_paid: string;
  created_on: string;
  expires_on: string;
  original_due_date: string | null;
  grace_ends_on: string | null;
  is_online: boolean;
  last_seen_at: string | null;
  daily_data_bytes: number;
  is_roaming: boolean;
  fup_triggered: boolean;
  fup_source: string;
  was_connected_at_payment: boolean;
  reconnection_sms_sent: boolean;
  disconnection_reason: string;
  sync_status: string;
  last_sync_error: string;
}

export interface DashboardMetrics {
  income_today: string;
  income_month: string;
  active_subscriptions: number;
  expired_subscriptions: number;
  grace_subscriptions: number;
  total_customers: number;
  total_plans: number;
  total_routers: number;
  online_routers: number;
  hotspot_online: number;
  pppoe_online: number;
  static_online: number;
  total_online: number;
  expiring_today: Array<{
    username: string;
    plan_name: string;
    created_on: string;
    expires_on: string;
  }>;
  best_selling_plans: Array<{
    plan_name: string;
    price: string;
    sales: number;
    revenue: string;
  }>;
  recent_activations: Array<{
    username: string;
    plan_name: string;
    amount: string;
    method: string;
    created_on: string;
  }>;
  users_by_service_type: Array<{
    service_type: string;
    users: number;
    percentage: number;
  }>;
}

export interface DataUsageRow {
  customer_id: string;
  username: string;
  full_name: string;
  router_name: string;
  service_type: string;
  plan_name: string;
  upload_bytes: number;
  download_bytes: number;
  total_bytes: number;
  fup_triggered: boolean;
  status: string;
  is_online: boolean;
}

export interface DataUsageSummary {
  period: "daily" | "weekly" | "monthly";
  start_date: string;
  end_date: string;
  total_upload_bytes: number;
  total_download_bytes: number;
  total_bytes: number;
  active_users: number;
  avg_bytes_per_user: number;
  prev_total_bytes: number;
  delta_pct: number | null;
  top_users: DataUsageRow[];
  rows: DataUsageRow[];
}

// --- Step 4: Payments, STK Tracer, Invoices, Portal & Comms ---

export interface GatewayConfigItem {
  id: string;
  provider: string;
  display_name: string;
  shortcode: string;
  account_reference: string;
  is_sandbox: boolean;
  is_active: boolean;
  has_secrets: boolean;
  secret_hint: string;
  webhook_url_hint: string;
  new_webhook_token?: string | null;
}

export interface PaymentTxItem {
  id: string;
  provider: string;
  checkout_request_id: string;
  external_receipt: string;
  phone: string;
  mpesa_name: string;
  amount: string;
  customer_username: string;
  plan_name: string;
  router_name: string;
  stk_stage: string;
  result_code: string;
  result_desc: string;
  recovered_by: string;
  confirmed_at: string | null;
  created_at: string;
}

export interface InvoiceItem {
  id: string;
  invoice_no: string;
  customer_id: string;
  customer_username: string;
  customer_name: string;
  description: string;
  amount: string;
  issue_date: string;
  due_date: string;
  status: string;
  paid_at: string | null;
  payment_reference: string;
  created_at: string;
}

export interface InvoiceSummary {
  all_total: string;
  all_count: number;
  paid_total: string;
  paid_count: number;
  unpaid_total: string;
  unpaid_count: number;
  canceled_total: string;
  canceled_count: number;
  items: InvoiceItem[];
}

export interface BridgePhoneItem {
  id: string;
  phone_name: string;
  api_key_hint: string;
  is_active: boolean;
  last_seen_at: string | null;
  messages_received: number;
  payments_recovered: number;
  new_api_key?: string | null;
}

export interface CampaignItem {
  id: string;
  name: string;
  channel: string;
  audience_filter: string;
  is_dry_run: boolean;
  total_count: number;
  sent_count: number;
  failed_count: number;
  status: string;
  created_at: string;
}

export interface OutboxSummary {
  total: number;
  sent: number;
  failed: number;
  pending: number;
  items: Array<{
    id: string;
    channel: string;
    recipient: string;
    recipient_name: string;
    rendered_body: string;
    sms_segments: number;
    status: string;
    provider_ref: string;
    error_message: string;
    sent_at: string | null;
    created_at: string;
  }>;
}

export interface PortalConfigItem {
  id: string;
  router_id: string | null;
  page_title: string;
  tagline: string;
  support_phone: string;
  color_scheme: string;
  enable_free_trial: boolean;
  enable_vouchers: boolean;
  enable_tv_binding: boolean;
  enable_loyalty_panel: boolean;
  ask_mpesa_name: boolean;
  package_category_tabs: boolean;
  enable_help_note: boolean;
  help_note: string;
  enable_faq: boolean;
  faq_json: Array<{ q: string; a: string }>;
  redirect_url: string;
  instagram_url: string;
  facebook_url: string;
  tiktok_url: string;
  rendered_html_bytes: number;
}

// --- Step 5: Vouchers, Agents, Bindings, Loyalty, Diagnostics & Recycle Bin ---

export interface VoucherItem {
  id: string;
  batch_code: string;
  code: string;
  plan_name: string;
  router_name: string;
  face_value: string;
  status: string;
  used_by_username: string;
  used_on: string | null;
  generated_by: string;
  created_at: string;
}

export interface AgentWalletItem {
  user_id: string;
  username: string;
  full_name: string;
  phone: string;
  float_balance: string;
  commission_pct: string;
  total_vouchers_issued: number;
  total_vouchers_sold: number;
  total_commission_earned: string;
}

export interface IpBindingItem {
  id: string;
  router_id: string;
  router_name: string;
  customer_username: string;
  device_name: string;
  mac_address: string;
  ip_address: string;
  binding_type: string;
  limit_speed: boolean;
  download_rate: string;
  upload_rate: string;
  expires_on: string | null;
  status: string;
  comment: string;
  sync_status: string;
  created_at: string;
}

export interface DiagnosticCheckItem {
  step: string;
  passed: boolean;
  detail: string;
}

export interface DiagnosticRunOut {
  tool_key: string;
  router_name: string;
  overall_ok: boolean;
  summary: string;
  checks: DiagnosticCheckItem[];
}

export interface LoyaltyConfigItem {
  is_enabled: boolean;
  spend_per_point: string;
  auto_issue_vouchers: boolean;
  notify_on_self_redeem: boolean;
  tracking_started_at: string | null;
}

export interface LoyaltyRewardItem {
  id: string;
  router_id: string;
  router_name: string;
  plan_id: string;
  plan_name: string;
  threshold_points: number;
  is_active: boolean;
}

export interface LoyaltyReportRow {
  customer_id: string;
  username: string;
  phone: string;
  earned_points: number;
  redeemed_points: number;
  available_points: number;
  total_spent: string;
}

export interface RecycleBinItem {
  id: string;
  entity_type: string;
  entity_id: string;
  display_name: string;
  details: Record<string, unknown>;
  deleted_by: string;
  deleted_at: string;
}

// --- Step 6: Inventory, POS, Expenses, Tickets, Fiber GIS & BYOK AI ---

export interface InventoryItemRow {
  id: string;
  name: string;
  sku: string;
  category: string;
  quantity: number;
  reorder_level: number;
  is_low_stock: boolean;
  unit_cost: string;
  selling_price: string;
  location: string;
}

export interface ZReportItem {
  day: string;
  total_sales: string;
  transactions: number;
  cash_sales: string;
  mobile_sales: string;
  discounts: string;
  tax: string;
  cash_expenses: string;
  expected_drawer_cash: string;
}

export interface ExpenseRow {
  id: string;
  title: string;
  category: string;
  amount: string;
  tax: string;
  vendor: string;
  payment_method: string;
  expense_date: string;
  status: string;
}

export interface TicketRow {
  id: string;
  ticket_no: string;
  customer_username: string;
  subject: string;
  message: string;
  priority: string;
  department: string;
  status: string;
  replies: Array<{ author: string; body: string; at: string }>;
  created_at: string;
}

export interface FiberNodeRow {
  id: string;
  name: string;
  node_type: string;
  status: string;
  latitude: string;
  longitude: string;
  notes: string;
}

export interface AiConfigRow {
  provider: string;
  model_name: string;
  api_base_url: string;
  has_api_key: boolean;
  api_key_hint: string;
  is_enabled: boolean;
}
