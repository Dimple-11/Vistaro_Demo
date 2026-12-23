import React, { useEffect, useState } from "react";
import { Layout } from "../../components/Layout";
import { apiFetch } from "../../lib/api";
import { useAuth } from "../../lib/auth";

interface MemoryItem {
  id: string;
  title: string;
  category: string;
  content: string;
  source: string;
  similarity?: number | null;
  updated_at: string;
}

export function MemoryPage() {
  const { currentWorkspace } = useAuth();
  const [items, setItems] = useState<MemoryItem[]>([]);
  const [query, setQuery] = useState("");
  const [title, setTitle] = useState("");
  const [category, setCategory] = useState("brand");
  const [content, setContent] = useState("");
  const [error, setError] = useState("");

  const canWrite = currentWorkspace?.role === "owner" || currentWorkspace?.role === "editor";

  const loadMemories = async (search = "") => {
    setError("");
    try {
      const qs = search ? `?q=${encodeURIComponent(search)}` : "";
      setItems(await apiFetch<MemoryItem[]>(`/api/memory${qs}`));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load business memory");
    }
  };

  useEffect(() => {
    loadMemories();
  }, [currentWorkspace?.id]);

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      await apiFetch("/api/memory", {
        method: "POST",
        body: JSON.stringify({ title, category, content }),
      });
      setTitle("");
      setContent("");
      await loadMemories();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save memory");
    }
  };

  const handleDelete = async (id: string) => {
    try {
      await apiFetch(`/api/memory/${id}`, { method: "DELETE" });
      await loadMemories(query);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete memory");
    }
  };

  return (
    <Layout title="Business Memory" motive="Shared facts and brand knowledge every agent reads — editable anytime." accentColor="#1E3A5F">
      <div className="space-y-6 max-w-4xl">
        {error && (
          <div role="alert" className="rounded-lg border border-red-200 bg-red-50 dark:border-red-800 dark:bg-red-950/50 p-3 text-sm text-red-700 dark:text-red-300">
            {error}
          </div>
        )}

        <div className="flex gap-2">
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Semantic search memory..."
            className="flex-1 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-sm"
          />
          <button
            onClick={() => loadMemories(query)}
            className="rounded-lg bg-[#1E3A5F] text-white px-4 py-2 text-sm font-medium"
          >
            Search
          </button>
          {query && (
            <button
              onClick={() => {
                setQuery("");
                loadMemories("");
              }}
              className="rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-2 text-sm"
            >
              Clear
            </button>
          )}
        </div>

        {canWrite && (
          <form onSubmit={handleAdd} className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm space-y-3">
            <h2 className="text-base font-bold">Add memory entry</h2>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <input
                required
                minLength={2}
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Title (e.g. Refund Policy)"
                className="sm:col-span-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
              />
              <select
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
              >
                <option value="brand">Brand</option>
                <option value="offerings">Offerings</option>
                <option value="audience">Audience</option>
                <option value="faq">FAQ</option>
                <option value="general">General</option>
              </select>
            </div>
            <textarea
              required
              minLength={2}
              rows={3}
              value={content}
              onChange={(e) => setContent(e.target.value)}
              placeholder="Write facts agents should remember..."
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
            />
            <button type="submit" className="rounded-lg bg-[#1E3A5F] text-white px-4 py-2 text-sm font-medium">
              Save memory
            </button>
          </form>
        )}

        <div className="space-y-3">
          {items.length === 0 ? (
            <p className="text-sm text-slate-500">No business memory entries yet.</p>
          ) : (
            items.map((item) => (
              <div key={item.id} className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-sm flex items-start justify-between gap-4">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="font-bold text-sm">{item.title}</h3>
                    <span className="rounded-full bg-slate-100 dark:bg-slate-800 px-2 py-0.5 text-[11px] capitalize">
                      {item.category}
                    </span>
                    {typeof item.similarity === "number" && (
                      <span className="text-[11px] text-sky-600 dark:text-sky-400">
                        Match: {(item.similarity * 100).toFixed(0)}%
                      </span>
                    )}
                  </div>
                  <p className="text-sm text-slate-600 dark:text-slate-400 mt-1 whitespace-pre-wrap">{item.content}</p>
                </div>
                {canWrite && (
                  <button
                    onClick={() => handleDelete(item.id)}
                    className="text-xs text-red-600 hover:underline shrink-0"
                  >
                    Delete
                  </button>
                )}
              </div>
            ))
          )}
        </div>
      </div>
    </Layout>
  );
}
