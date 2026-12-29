import { FormEvent, useState } from "react";
import { Link } from "react-router-dom";

interface LlmsResult {
  url: string;
  pages_scanned: number;
  llms_txt: string;
  llms_full_txt: string;
  cached?: boolean;
}

export function LlmsGeneratorPage() {
  const [url, setUrl] = useState("");
  const [result, setResult] = useState<LlmsResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const handleGenerate = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const resp = await fetch("/api/public/llms", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url }),
      });
      if (!resp.ok) {
        const d = await resp.json().catch(() => ({}));
        throw new Error(d.detail || `Failed (${resp.status})`);
      }
      setResult(await resp.json());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate llms.txt");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100 p-6">
      <div className="max-w-4xl mx-auto space-y-6">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold">Vistaro Muse — Free llms.txt Generator</h1>
            <p className="text-sm text-slate-500">
              No signup required. SSRF-protected, rate-limited, and cached. Generates <code>llms.txt</code> and <code>llms-full.txt</code> from any public website.
            </p>
          </div>
          <Link to="/login" className="text-xs font-medium text-[#8B5CF6] underline">Sign in to Vistaro →</Link>
        </div>

        <form onSubmit={handleGenerate} className="flex gap-2">
          <input
            required
            type="url"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            placeholder="https://yourwebsite.com"
            className="flex-1 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-sm"
          />
          <button disabled={busy} type="submit" className="rounded-lg bg-[#8B5CF6] text-white px-4 py-2 text-sm font-medium disabled:opacity-50">
            {busy ? "Generating..." : "Generate"}
          </button>
        </form>

        {error && <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-700">{error}</div>}

        {result && (
          <div className="grid gap-4 md:grid-cols-2">
            <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-2">
              <div className="flex justify-between text-xs font-semibold">
                <span>llms.txt</span>
                <span className="text-slate-400">{result.pages_scanned} page(s) {result.cached ? "· cached" : ""}</span>
              </div>
              <pre className="text-[11px] whitespace-pre-wrap bg-slate-50 dark:bg-slate-950 p-3 rounded max-h-96 overflow-auto">{result.llms_txt}</pre>
            </div>
            <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-2">
              <div className="text-xs font-semibold">llms-full.txt</div>
              <pre className="text-[11px] whitespace-pre-wrap bg-slate-50 dark:bg-slate-950 p-3 rounded max-h-96 overflow-auto">{result.llms_full_txt}</pre>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
