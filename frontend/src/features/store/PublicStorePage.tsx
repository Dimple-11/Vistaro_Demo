import { FormEvent, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ShoppingBag } from "lucide-react";
import { apiFetch } from "../../lib/api";

interface PublicProduct {
  id: string;
  name: string;
  category: string;
  price_inr: number;
  stock_qty: number;
  description: string;
}

interface PublicStore {
  name: string;
  slug: string;
  products: PublicProduct[];
}

export function PublicStorePage() {
  const { workspaceSlug } = useParams<{ workspaceSlug: string }>();
  const [store, setStore] = useState<PublicStore | null>(null);
  const [selectedProductId, setSelectedProductId] = useState("");
  const [quantity, setQuantity] = useState("1");
  const [buyerName, setBuyerName] = useState("");
  const [buyerEmail, setBuyerEmail] = useState("");
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [confirmation, setConfirmation] = useState("");

  useEffect(() => {
    if (!workspaceSlug) return;
    let active = true;
    apiFetch<PublicStore>(`/api/store/public/${encodeURIComponent(workspaceSlug)}`)
      .then((data) => {
        if (active) {
          setStore(data);
          setSelectedProductId(data.products.find((product) => product.stock_qty > 0)?.id || "");
        }
      })
      .catch((err: unknown) => {
        if (active) setError(err instanceof Error ? err.message : "Could not load this store");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [workspaceSlug]);

  const selectedProduct = store?.products.find((product) => product.id === selectedProductId);

  const placeOrder = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const currentStore = store;
    if (!workspaceSlug || !selectedProduct || !currentStore) return;
    setError("");
    setConfirmation("");
    setSubmitting(true);
    try {
      const result = await apiFetch<{ order_number: string; message: string; remaining_stock: number }>(
        `/api/store/public/${encodeURIComponent(workspaceSlug)}/orders`,
        {
          method: "POST",
          body: JSON.stringify({
            product_id: selectedProduct.id,
            quantity: Number(quantity),
            buyer_name: buyerName,
            buyer_email: buyerEmail,
          }),
        }
      );
      setConfirmation(`${result.message} Order reference: ${result.order_number}.`);
      setBuyerName("");
      setBuyerEmail("");
      const orderedProductId = selectedProduct.id;
      const nextProducts = currentStore.products.map((product) =>
        product.id === orderedProductId ? { ...product, stock_qty: result.remaining_stock } : product
      );
      setStore({ ...currentStore, products: nextProducts });
      if (result.remaining_stock === 0) {
        setSelectedProductId(nextProducts.find((product) => product.stock_qty > 0)?.id || "");
        setQuantity("1");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not place demo order");
    } finally {
      setSubmitting(false);
    }
  };

  if (loading) {
    return <main className="min-h-screen grid place-items-center text-slate-500">Loading store...</main>;
  }

  if (!store) {
    return (
      <main className="min-h-screen grid place-items-center bg-slate-50 px-4 text-slate-800">
        <section className="max-w-md rounded-2xl border border-slate-200 bg-white p-8 text-center shadow-sm">
          <h1 className="text-xl font-bold">This store is unavailable</h1>
          <p className="mt-2 text-sm text-slate-600">{error || "The store may be unpublished or the link may be incorrect."}</p>
          <Link to="/" className="mt-5 inline-block text-sm font-semibold text-sky-700 underline">Go to Vistaro</Link>
        </section>
      </main>
    );
  }

  return (
    <main className="min-h-screen bg-slate-50 text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl items-center gap-3 px-5 py-5">
          <div className="grid h-11 w-11 place-items-center rounded-xl bg-[#1E3A5F] text-white">
            <ShoppingBag className="h-5 w-5" />
          </div>
          <div>
            <p className="text-xs font-semibold uppercase tracking-widest text-slate-500">Online store</p>
            <h1 className="text-xl font-bold">{store.name}</h1>
          </div>
        </div>
      </header>

      <div className="mx-auto grid max-w-6xl gap-8 px-5 py-8 lg:grid-cols-[1fr_360px]">
        <section>
          <div className="mb-5">
            <h2 className="text-2xl font-bold">Browse the catalogue</h2>
            <p className="mt-1 text-sm text-slate-600">Choose a product or course to place a demo order.</p>
          </div>
          {store.products.length === 0 ? (
            <div className="rounded-2xl border border-slate-200 bg-white p-6 text-sm text-slate-600">No products are available right now.</div>
          ) : (
            <div className="grid gap-4 sm:grid-cols-2">
              {store.products.map((product) => (
                <article key={product.id} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                  <p className="text-xs font-semibold uppercase tracking-wide text-orange-700">{product.category}</p>
                  <h3 className="mt-2 text-lg font-bold">{product.name}</h3>
                  {product.description && <p className="mt-2 text-sm text-slate-600">{product.description}</p>}
                  <div className="mt-5 flex items-end justify-between gap-3">
                    <div>
                      <p className="text-xl font-bold">₹{product.price_inr.toLocaleString("en-IN")}</p>
                      <p className="text-xs text-slate-500">{product.stock_qty > 0 ? `${product.stock_qty} available` : "Sold out"}</p>
                    </div>
                    <button
                      type="button"
                      disabled={product.stock_qty === 0}
                      onClick={() => {
                        setSelectedProductId(product.id);
                        setQuantity("1");
                      }}
                      className="rounded-lg bg-[#1E3A5F] px-3 py-2 text-sm font-semibold text-white hover:bg-[#162d4a] disabled:cursor-not-allowed disabled:opacity-40"
                    >
                      Select
                    </button>
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>

        <aside className="h-fit rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-lg font-bold">Place a demo order</h2>
          <p className="mt-1 text-xs text-slate-600">No payment is collected. This demo records the order and reserves the selected stock.</p>
          {error && <div role="alert" className="mt-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</div>}
          {confirmation && <div role="status" className="mt-4 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800">{confirmation}</div>}
          <form onSubmit={placeOrder} className="mt-4 space-y-3">
            <label className="block text-sm font-medium">
              Product
              <select
                required
                value={selectedProductId}
                onChange={(event) => setSelectedProductId(event.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2"
              >
                {store.products.filter((product) => product.stock_qty > 0).map((product) => (
                  <option key={product.id} value={product.id}>{product.name} — ₹{product.price_inr}</option>
                ))}
              </select>
            </label>
            {selectedProduct && (
              <p className="text-xs text-slate-500">Total: ₹{(selectedProduct.price_inr * Number(quantity || 0)).toLocaleString("en-IN")}</p>
            )}
            <label className="block text-sm font-medium">
              Quantity
              <input
                type="number"
                min="1"
                max={selectedProduct?.stock_qty || 1}
                required
                value={quantity}
                onChange={(event) => setQuantity(event.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2"
              />
            </label>
            <label className="block text-sm font-medium">
              Your name
              <input required minLength={2} maxLength={255} value={buyerName} onChange={(event) => setBuyerName(event.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2" />
            </label>
            <label className="block text-sm font-medium">
              Email
              <input type="email" required value={buyerEmail} onChange={(event) => setBuyerEmail(event.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2" />
            </label>
            <button type="submit" disabled={submitting || !selectedProduct} className="w-full rounded-lg bg-orange-500 px-4 py-2.5 text-sm font-bold text-white hover:bg-orange-600 disabled:cursor-not-allowed disabled:opacity-50">
              {submitting ? "Recording order..." : "Place demo order"}
            </button>
          </form>
        </aside>
      </div>
      <footer className="border-t border-slate-200 py-5 text-center text-xs text-slate-500">
        Demo storefront powered by Vistaro. No real payment processing.
      </footer>
    </main>
  );
}
