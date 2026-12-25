import { useCallback, useEffect, useState } from "react";
import { ArrowRight, Coins, RefreshCw, ShieldCheck, Wallet } from "lucide-react";
import { Link } from "react-router-dom";
import { Layout } from "../../components/Layout";
import { ProductConfig, PRODUCTS } from "../../config/products";
import { apiFetch } from "../../lib/api";
import { useAuth } from "../../lib/auth";

interface ProductSummary {
  key: ProductConfig["key"];
  label: string;
  metric: number;
  metric_label: string;
  secondary_metric?: number;
  secondary_label?: string;
  total_value_inr?: number;
  low_stock_count?: number;
  route: string;
}

interface DashboardOverview {
  workspace_name: string;
  products: ProductSummary[];
  funnel: { leads: number; orders: number; conversion_percent: number };
}

interface DemoPackage {
  code: string;
  name: string;
  tokens: number;
  demo_price_inr: number;
  description: string;
}

interface CreditTransaction {
  id: string;
  transaction_type: string;
  token_delta: number;
  balance_after: number;
  description: string;
  created_at: string;
}

interface UsageRecord {
  id: string;
  provider: string;
  model: string;
  operation: string;
  total_tokens: number;
  is_simulated: boolean;
  created_at: string;
}

interface BillingOverview {
  plan: { code: string; name: string };
  token_balance: number;
  tokens_used_this_month: number;
  credits_added_total: number;
  credits_consumed_total: number;
  packages: DemoPackage[];
  transactions: CreditTransaction[];
  usage_records: UsageRecord[];
}

const FLOW_KEYS: ProductConfig["key"][] = [
  "orbit",
  "lens",
  "dream",
  "sentinel",
  "lead_master",
  "store_manager",
  "engagement",
];

const numberFormat = new Intl.NumberFormat("en-IN");

function formatTokens(tokens: number): string {
  return numberFormat.format(tokens);
}

function displayDate(value: string): string {
  return new Date(value).toLocaleString();
}

export function VistaroDashboardPage() {
  const { currentWorkspace } = useAuth();
  const [overview, setOverview] = useState<DashboardOverview | null>(null);
  const [billing, setBilling] = useState<BillingOverview | null>(null);
  const [busyPackage, setBusyPackage] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);
  const canManageBilling = currentWorkspace?.role === "owner";

  const loadDashboard = useCallback(async () => {
    setError("");
    const [dashboardData, billingData] = await Promise.all([
      apiFetch<DashboardOverview>("/api/dashboard/overview"),
      apiFetch<BillingOverview>("/api/billing/overview"),
    ]);
    setOverview(dashboardData);
    setBilling(billingData);
  }, []);

  useEffect(() => {
    setLoading(true);
    loadDashboard()
      .catch((err: unknown) => setError(err instanceof Error ? err.message : "Could not load Vistaro dashboard"))
      .finally(() => setLoading(false));
  }, [currentWorkspace?.id, loadDashboard]);

  const handlePackage = async (packageCode: string) => {
    setBusyPackage(packageCode);
    setError("");
    setNotice("");
    try {
      const result = await apiFetch<{ message: string }>(`/api/billing/packages/${packageCode}/purchase`, {
        method: "POST",
      });
      setNotice(result.message);
      await loadDashboard();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add demo package");
    } finally {
      setBusyPackage("");
    }
  };

  const productSummaries = new Map(overview?.products.map((product) => [product.key, product]));
  const usedPercentage = billing && billing.credits_added_total > 0
    ? Math.min(100, Math.round((billing.credits_consumed_total / billing.credits_added_total) * 100))
    : 0;

  return (
    <Layout title="Vistaro Dashboard" motive="See how your business tools work together, and keep track of AI usage." accentColor="#1E3A5F">
      <div className="space-y-7">
        {error && <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700 dark:border-red-800 dark:bg-red-950/40 dark:text-red-300">{error}</div>}
        {notice && <div role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-300">{notice}</div>}

        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Workspace overview</p>
              <h2 className="mt-1 text-xl font-bold">{overview?.workspace_name || currentWorkspace?.name || "Your workspace"}</h2>
              <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
                Product activity is linked across your workspace. Sentinel keeps approval-required actions under your control.
              </p>
            </div>
            <button type="button" onClick={() => loadDashboard().catch((err: unknown) => setError(err instanceof Error ? err.message : "Refresh failed"))} className="inline-flex items-center gap-2 rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800">
              <RefreshCw className="h-4 w-4" /> Refresh
            </button>
          </div>
          <div className="mt-5 grid gap-3 sm:grid-cols-3">
            <div className="rounded-xl bg-slate-50 p-4 dark:bg-slate-800">
              <p className="text-xs text-slate-500">Leads captured</p>
              <p className="mt-1 text-2xl font-bold">{loading ? "—" : formatTokens(overview?.funnel.leads || 0)}</p>
            </div>
            <div className="rounded-xl bg-slate-50 p-4 dark:bg-slate-800">
              <p className="text-xs text-slate-500">Recorded orders</p>
              <p className="mt-1 text-2xl font-bold">{loading ? "—" : formatTokens(overview?.funnel.orders || 0)}</p>
            </div>
            <div className="rounded-xl bg-slate-50 p-4 dark:bg-slate-800">
              <p className="text-xs text-slate-500">Leads → orders</p>
              <p className="mt-1 text-2xl font-bold">{loading ? "—" : `${overview?.funnel.conversion_percent || 0}%`}</p>
            </div>
          </div>
        </section>

        <section>
          <div className="mb-3">
            <h2 className="text-lg font-bold">One connected business workflow</h2>
            <p className="text-sm text-slate-500">Open any product for its detailed workspace.</p>
          </div>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            {FLOW_KEYS.map((key, index) => {
              const product = PRODUCTS.find((item) => item.key === key);
              const summary = productSummaries.get(key);
              if (!product || !summary) return null;
              return (
                <div key={product.key} className="relative">
                  <Link to={product.route} className="block h-full rounded-2xl border border-slate-200 bg-white p-4 shadow-sm transition hover:-translate-y-0.5 hover:shadow-md dark:border-slate-800 dark:bg-slate-900">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-bold">{summary.label}</span>
                      <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: product.accentColor }} aria-hidden="true" />
                    </div>
                    <p className="mt-3 text-2xl font-bold">{formatTokens(summary.metric)}</p>
                    <p className="text-xs text-slate-500">{summary.metric_label}</p>
                    {summary.secondary_metric !== undefined && (
                      <p className="mt-2 text-xs text-slate-600 dark:text-slate-400">
                        {formatTokens(summary.secondary_metric)} {summary.secondary_label}
                      </p>
                    )}
                    {summary.low_stock_count !== undefined && summary.low_stock_count > 0 && (
                      <p className="mt-2 text-xs font-medium text-amber-700">{summary.low_stock_count} products low on stock</p>
                    )}
                    {summary.total_value_inr !== undefined && (
                      <p className="mt-2 text-xs text-slate-500">Recorded value ₹{numberFormat.format(summary.total_value_inr)}</p>
                    )}
                    <p className="mt-3 text-xs text-slate-500">{product.motive}</p>
                  </Link>
                  {index < FLOW_KEYS.length - 1 && <ArrowRight className="absolute -right-2.5 top-1/2 z-10 hidden h-5 w-5 -translate-y-1/2 rounded-full bg-white text-slate-400 xl:block" />}
                </div>
              );
            })}
          </div>
          <div className="mt-3 flex flex-wrap items-center gap-2 rounded-xl border border-blue-200 bg-blue-50 px-4 py-3 text-sm text-blue-900 dark:border-blue-900 dark:bg-blue-950/30 dark:text-blue-200">
            <ShieldCheck className="h-4 w-4 shrink-0" />
            <span><strong>Sentinel approval gate:</strong> review and approve sensitive actions before they are executed.</span>
            <Link to="/app/sentinel" className="font-semibold underline">Review approvals</Link>
            <span className="ml-auto text-xs">{productSummaries.get("sentinel")?.metric ?? 0} pending</span>
          </div>
        </section>

        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <div className="flex items-center gap-2">
                <Wallet className="h-5 w-5 text-[#1E3A5F]" />
                <h2 className="text-lg font-bold">AI credits &amp; package</h2>
              </div>
              <p className="mt-1 text-sm text-slate-500">Token balance decreases when AI text generation or embeddings use tokens.</p>
            </div>
            <span className="rounded-full bg-amber-100 px-3 py-1 text-xs font-semibold text-amber-900 dark:bg-amber-900/40 dark:text-amber-200">
              Demo billing · no real payment
            </span>
          </div>

          <div className="mt-5 grid gap-4 lg:grid-cols-[1fr_2fr]">
            <div className="rounded-xl bg-slate-50 p-4 dark:bg-slate-800">
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Current package</p>
              <p className="mt-1 text-lg font-bold">{billing?.plan.name || "—"}</p>
              <p className="mt-4 text-xs text-slate-500">Available AI tokens</p>
              <p className="mt-1 flex items-center gap-2 text-2xl font-bold">
                <Coins className="h-5 w-5 text-orange-500" />
                {loading ? "—" : formatTokens(billing?.token_balance || 0)}
              </p>
              <div className="mt-4 h-2 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-700">
                <div className="h-full rounded-full bg-orange-500 transition-all" style={{ width: `${usedPercentage}%` }} />
              </div>
              <div className="mt-2 flex justify-between text-xs text-slate-500">
                <span>{usedPercentage}% of granted tokens used</span>
                <span>{formatTokens(billing?.tokens_used_this_month || 0)} this month</span>
              </div>
            </div>
            <div className="grid gap-3 sm:grid-cols-3">
              {billing?.packages.map((pkg) => (
                <article key={pkg.code} className="flex flex-col rounded-xl border border-slate-200 p-4 dark:border-slate-700">
                  <div className="flex-1">
                    <h3 className="font-bold">{pkg.name}</h3>
                    <p className="mt-1 text-xl font-bold">{formatTokens(pkg.tokens)} <span className="text-xs font-normal text-slate-500">tokens</span></p>
                    <p className="mt-2 min-h-10 text-xs text-slate-500">{pkg.description}</p>
                    <p className="mt-2 text-xs text-slate-500">Demo list price ₹{numberFormat.format(pkg.demo_price_inr)}</p>
                  </div>
                  <button
                    type="button"
                    disabled={!canManageBilling || !!busyPackage}
                    onClick={() => handlePackage(pkg.code)}
                    className="mt-4 rounded-lg bg-[#1E3A5F] px-3 py-2 text-sm font-semibold text-white hover:bg-[#162d4a] disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    {busyPackage === pkg.code ? "Adding..." : pkg.code === billing.plan.code ? "Add token package" : "Demo upgrade"}
                  </button>
                  {!canManageBilling && <p className="mt-2 text-center text-[11px] text-slate-500">Workspace owner only</p>}
                </article>
              ))}
            </div>
          </div>
          <p className="mt-4 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900 dark:border-amber-900 dark:bg-amber-950/30 dark:text-amber-200">
            Package prices are illustrative only. Choosing a package adds demo tokens; it does not charge money. When the balance reaches zero, new AI calls are blocked until the workspace adds a demo package.
          </p>
        </section>

        <section className="grid gap-6 lg:grid-cols-2">
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
            <h2 className="text-base font-bold">Recent token activity</h2>
            {!billing?.usage_records.length ? (
              <p className="mt-3 text-sm text-slate-500">AI usage will appear here after a model or embedding call.</p>
            ) : (
              <div className="mt-3 divide-y divide-slate-100 dark:divide-slate-800">
                {billing.usage_records.map((record) => (
                  <div key={record.id} className="flex flex-wrap justify-between gap-2 py-3 text-sm">
                    <div>
                      <p className="font-medium">{record.operation} · {record.provider}</p>
                      <p className="text-xs text-slate-500">{record.model} · {displayDate(record.created_at)}</p>
                    </div>
                    <span className="font-semibold">−{formatTokens(record.total_tokens)} tokens</span>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
            <h2 className="text-base font-bold">Credit ledger</h2>
            {!billing?.transactions.length ? (
              <p className="mt-3 text-sm text-slate-500">Package grants and token use will appear here.</p>
            ) : (
              <div className="mt-3 divide-y divide-slate-100 dark:divide-slate-800">
                {billing.transactions.map((transaction) => (
                  <div key={transaction.id} className="flex flex-wrap justify-between gap-2 py-3 text-sm">
                    <div>
                      <p className="font-medium">{transaction.description}</p>
                      <p className="text-xs text-slate-500">{displayDate(transaction.created_at)} · balance {formatTokens(transaction.balance_after)}</p>
                    </div>
                    <span className={`font-semibold ${transaction.token_delta > 0 ? "text-emerald-700" : "text-slate-700 dark:text-slate-300"}`}>
                      {transaction.token_delta > 0 ? "+" : "−"}{formatTokens(Math.abs(transaction.token_delta))}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </section>
      </div>
    </Layout>
  );
}
