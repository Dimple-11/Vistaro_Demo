import { Link } from "react-router-dom";
import { Layout } from "../../components/Layout";
import { getProduct, ProductConfig } from "../../config/products";
import { useAuth } from "../../lib/auth";

export function ProductOverviewPage({ productKey }: { productKey: ProductConfig["key"] }) {
  const product = getProduct(productKey);
  const { currentWorkspace } = useAuth();

  return (
    <Layout title={product.name} motive={product.motive} accentColor={product.accentColor}>
      <div className="max-w-3xl rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 shadow-sm space-y-4">
        <div className="flex items-center gap-2">
          <span
            className="h-3.5 w-3.5 rounded-full"
            style={{ backgroundColor: product.accentColor }}
            aria-hidden="true"
          />
          <h2 className="text-lg font-bold">{product.name} Workspace Module</h2>
        </div>
        <p className="text-sm text-slate-600 dark:text-slate-400">
          Workspace <strong>{currentWorkspace?.name}</strong> is active with role{" "}
          <strong className="capitalize">{currentWorkspace?.role}</strong>.
        </p>
        <div>
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500 mb-2">
            Agents in {product.name}
          </h3>
          <div className="flex flex-wrap gap-2">
            {product.agents.map((agent) => (
              <span
                key={agent}
                className="rounded-lg border border-slate-200 dark:border-slate-700 px-3 py-1 text-xs font-medium"
              >
                {agent}
              </span>
            ))}
          </div>
        </div>
        <div className="pt-2 flex flex-wrap gap-3">
          <Link
            to="/app/orbit"
            className="rounded-lg bg-[#1E3A5F] hover:bg-[#162d4a] text-white px-4 py-2 text-sm font-medium"
          >
            Back to Orbit
          </Link>
          <Link
            to="/app/settings"
            className="rounded-lg border border-slate-300 dark:border-slate-700 px-4 py-2 text-sm font-medium hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            Workspace Settings
          </Link>
        </div>
      </div>
    </Layout>
  );
}
