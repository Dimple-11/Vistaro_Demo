import React, { useEffect, useState } from "react";
import { Layout } from "../../components/Layout";
import { SimulatedBadge } from "../../components/Badge";
import { getProduct } from "../../config/products";
import { apiFetch } from "../../lib/api";
import { useAuth } from "../../lib/auth";

interface Product {
  id: string;
  name: string;
  sku: string;
  category: string;
  price_inr: number;
  stock_qty: number;
  low_stock_alert: boolean;
}

interface Order {
  id: string;
  order_number: string;
  buyer_name: string;
  buyer_email: string;
  total_inr: number;
  status: string;
  campaign_id: string | null;
  is_simulated: boolean;
}

interface Faq {
  id: string;
  question: string;
  answer: string;
}

export function StoreManagerPage() {
  const store = getProduct("store_manager");
  const { currentWorkspace } = useAuth();
  const [products, setProducts] = useState<Product[]>([]);
  const [orders, setOrders] = useState<Order[]>([]);
  const [faqs, setFaqs] = useState<Faq[]>([]);
  const [pName, setPName] = useState("");
  const [pPrice, setPPrice] = useState("2999");
  const [pStock, setPStock] = useState("20");
  const [chatQ, setChatQ] = useState("");
  const [chatEmail, setChatEmail] = useState("");
  const [chatVerified, setChatVerified] = useState(false);
  const [chatReply, setChatReply] = useState("");
  const [error, setError] = useState("");

  const canWrite = currentWorkspace?.role === "owner" || currentWorkspace?.role === "editor";

  const loadData = async () => {
    try {
      const [p, o, f] = await Promise.all([
        apiFetch<Product[]>("/api/store/products"),
        apiFetch<Order[]>("/api/store/orders"),
        apiFetch<Faq[]>("/api/store/faqs"),
      ]);
      setProducts(p);
      setOrders(o);
      setFaqs(f);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load Store Manager");
    }
  };

  useEffect(() => {
    loadData();
  }, [currentWorkspace?.id]);

  const handleAddProduct = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiFetch("/api/store/products", {
        method: "POST",
        body: JSON.stringify({
          name: pName,
          sku: `SKU-${Date.now().toString().slice(-4)}`,
          price_inr: Number(pPrice),
          stock_qty: Number(pStock),
        }),
      });
      setPName("");
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add product");
    }
  };

  const handleAskSupport = async (e: React.FormEvent) => {
    e.preventDefault();
    setChatReply("");
    try {
      const res = await apiFetch<{ answer: string; status: string }>("/api/store/support/ask", {
        method: "POST",
        body: JSON.stringify({
          question: chatQ,
          visitor_email: chatEmail || null,
          verified_email: chatVerified,
        }),
      });
      setChatReply(`${res.answer} (${res.status === "handed_off" ? "Queued in Sentinel for owner" : "Auto-answered"})`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Support chat failed");
    }
  };

  return (
    <Layout title={store.name} motive={store.motive} accentColor={store.accentColor}>
      <div className="space-y-6">
        <div className="flex items-center justify-between">
          <p className="text-xs text-slate-500">All prices in ₹. No real payment processing in prototype.</p>
          <SimulatedBadge label="Simulated" />
        </div>
        {error && <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</div>}

        {canWrite && (
          <form onSubmit={handleAddProduct} className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm grid grid-cols-1 sm:grid-cols-4 gap-3">
            <input required value={pName} onChange={(e) => setPName(e.target.value)} placeholder="Course / product name" className="sm:col-span-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <input type="number" min={0} value={pPrice} onChange={(e) => setPPrice(e.target.value)} placeholder="Price (₹)" className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <div className="flex gap-2">
              <input type="number" min={0} value={pStock} onChange={(e) => setPStock(e.target.value)} placeholder="Seats" className="w-20 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-2 py-2 text-sm" />
              <button type="submit" className="flex-1 rounded-lg bg-[#F97316] hover:bg-orange-600 text-white px-3 py-2 text-sm font-medium">Add</button>
            </div>
          </form>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm space-y-3">
            <h2 className="text-base font-bold">Catalogue &amp; Seats</h2>
            {products.length === 0 ? (
              <p className="text-sm text-slate-500">No products or courses yet.</p>
            ) : (
              products.map((p) => (
                <div key={p.id} className="rounded-xl border border-slate-200 dark:border-slate-800 p-3 flex items-center justify-between text-sm">
                  <div>
                    <div className="font-semibold">{p.name}</div>
                    <div className="text-xs text-slate-500">₹{p.price_inr} · {p.stock_qty} left</div>
                  </div>
                  {p.low_stock_alert && (
                    <span className="rounded-full bg-orange-100 text-orange-800 px-2 py-0.5 text-[11px] font-semibold">Low seats</span>
                  )}
                </div>
              ))
            )}
          </section>

          <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm space-y-3">
            <h2 className="text-base font-bold">Customer Support Agent (AI Chat)</h2>
            <p className="text-xs text-slate-500">Discloses AI identity. Verifies buyer email before showing order details. Approved FAQs: {faqs.length}.</p>
            <form onSubmit={handleAskSupport} className="space-y-2.5">
              <input required value={chatQ} onChange={(e) => setChatQ(e.target.value)} placeholder="Ask a buyer question (e.g. What is my order status?)" className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
              <div className="flex flex-wrap items-center gap-3">
                <input type="email" value={chatEmail} onChange={(e) => setChatEmail(e.target.value)} placeholder="Buyer email (optional)" className="flex-1 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-1.5 text-sm" />
                <label className="flex items-center gap-1.5 text-xs">
                  <input type="checkbox" checked={chatVerified} onChange={(e) => setChatVerified(e.target.checked)} />
                  Verified buyer
                </label>
                <button type="submit" className="rounded-lg bg-[#F97316] text-white px-4 py-1.5 text-xs font-medium">Ask AI</button>
              </div>
            </form>
            {chatReply && (
              <div className="rounded-xl bg-slate-50 dark:bg-slate-800 p-3 text-xs">{chatReply}</div>
            )}
          </section>
        </div>

        <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm space-y-3">
          <h2 className="text-base font-bold">Recent Orders</h2>
          {orders.length === 0 ? (
            <p className="text-sm text-slate-500">No orders recorded yet.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="border-b border-slate-200 dark:border-slate-800 uppercase text-slate-500">
                  <tr>
                    <th className="py-2 pr-3">Order</th>
                    <th className="py-2 pr-3">Buyer</th>
                    <th className="py-2 pr-3">Total</th>
                    <th className="py-2">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {orders.map((o) => (
                    <tr key={o.id}>
                      <td className="py-2 pr-3 font-mono">{o.order_number}</td>
                      <td className="py-2 pr-3">{o.buyer_name} ({o.buyer_email})</td>
                      <td className="py-2 pr-3">₹{o.total_inr}</td>
                      <td className="py-2 capitalize">{o.status}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>
    </Layout>
  );
}
