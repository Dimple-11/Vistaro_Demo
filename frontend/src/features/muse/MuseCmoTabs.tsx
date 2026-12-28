import React, { useEffect, useState } from "react";
import { SimulatedBadge } from "../../components/Badge";
import { apiFetch } from "../../lib/api";
import { CmoMessage, CmoPlan, MuseTab, OnboardingRun, SubBrand } from "./types";

export function CmoPlanTab({
  canWrite,
  onNavigateTab,
}: {
  canWrite: boolean;
  onNavigateTab: (tab: MuseTab) => void;
}) {
  const [plan, setPlan] = useState<CmoPlan | null>(null);
  const [messages, setMessages] = useState<CmoMessage[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");

  const load = async () => {
    try {
      const [p, m] = await Promise.all([
        apiFetch<CmoPlan>("/api/muse/cmo/plan"),
        apiFetch<CmoMessage[]>("/api/muse/cmo/chat"),
      ]);
      setPlan(p);
      setMessages(m);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load CMO Plan");
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleChat = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!input.trim()) return;
    setSending(true);
    setError("");
    try {
      await apiFetch("/api/muse/cmo/chat", {
        method: "POST",
        body: JSON.stringify({ message: input }),
      });
      setInput("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Chat failed");
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="space-y-6">
      {error && <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</div>}
      {plan && (
        <>
          <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-3">
            {[
              ["Drafts", plan.pipeline.draft],
              ["In Review", plan.pipeline.in_review],
              ["Approved", plan.pipeline.approved],
              ["Scheduled", plan.pipeline.scheduled],
              ["Posted", plan.pipeline.published],
              ["Failed", plan.pipeline.failed],
            ].map(([label, val]) => (
              <div key={String(label)} className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3">
                <div className="text-xs text-slate-500">{label}</div>
                <div className="text-2xl font-bold mt-0.5">{val ?? 0}</div>
              </div>
            ))}
          </div>

          <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-bold">Next-Best Actions</h2>
              <span className="text-[11px] rounded-full bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 px-2.5 py-0.5">
                Rule-based recommendations
              </span>
            </div>
            <p className="text-xs text-slate-500">{plan.label}</p>
            {plan.next_best_actions.length === 0 ? (
              <p className="text-sm text-slate-500">All caught up! Your pipeline is flowing cleanly.</p>
            ) : (
              <div className="space-y-2">
                {plan.next_best_actions.map((action) => (
                  <div key={action.priority} className="flex items-center justify-between gap-3 rounded-xl border border-slate-100 dark:border-slate-800 p-3">
                    <div>
                      <div className="text-sm font-semibold">{action.title}</div>
                      <div className="text-xs text-slate-500">{action.reason}</div>
                    </div>
                    <button
                      type="button"
                      onClick={() => onNavigateTab(action.target_tab)}
                      className="shrink-0 rounded-lg border border-violet-300 text-violet-700 dark:border-violet-700 dark:text-violet-300 px-3 py-1.5 text-xs font-medium hover:bg-violet-50 dark:hover:bg-violet-950/40"
                    >
                      Open
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        </>
      )}

      <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-bold">AI CMO Chat</h2>
          <span className="text-xs text-slate-500">Strategy suggestions grounded in pipeline counts</span>
        </div>
        <div className="max-h-64 overflow-y-auto space-y-2 rounded-xl bg-slate-50 dark:bg-slate-950 p-3">
          {messages.length === 0 ? (
            <p className="text-xs text-slate-500">Ask for a 30-day content angle, hook idea, or review priority.</p>
          ) : (
            messages.map((m) => (
              <div
                key={m.id}
                className={`rounded-lg p-2.5 text-sm whitespace-pre-wrap ${
                  m.role === "user"
                    ? "bg-violet-100 dark:bg-violet-950/60 ml-8"
                    : "bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 mr-8"
                }`}
              >
                <div className="flex items-center gap-2 mb-1">
                  <span className="text-[10px] font-semibold uppercase text-slate-500">{m.role}</span>
                  {m.is_simulated && <SimulatedBadge label="Simulated" />}
                </div>
                {m.content}
              </div>
            ))
          )}
        </div>
        {canWrite && (
          <form onSubmit={handleChat} className="flex gap-2">
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask AI CMO for content strategy..."
              className="flex-1 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
            />
            <button disabled={sending} type="submit" className="rounded-lg bg-[#8B5CF6] hover:bg-violet-700 text-white px-4 py-2 text-sm font-medium disabled:opacity-60">
              {sending ? "Thinking..." : "Ask"}
            </button>
          </form>
        )}
      </div>
    </div>
  );
}

export function OnboardingTab({
  canWrite,
  onSaved,
}: {
  canWrite: boolean;
  onSaved: () => Promise<void>;
}) {
  const [url, setUrl] = useState("");
  const [maxPages, setMaxPages] = useState(1);
  const [run, setRun] = useState<OnboardingRun | null>(null);
  const [editName, setEditName] = useState("");
  const [editSummary, setEditSummary] = useState("");
  const [editTone, setEditTone] = useState("");
  const [editForbidden, setEditForbidden] = useState("");
  const [language, setLanguage] = useState("en");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    apiFetch<OnboardingRun[]>("/api/muse/onboarding/runs")
      .then((rows) => {
        if (rows[0]) {
          applyRun(rows[0]);
        }
      })
      .catch(() => {});
  }, []);

  const applyRun = (r: OnboardingRun) => {
    setRun(r);
    setEditName(r.profile.business_name || "");
    setEditSummary(r.profile.business_summary || "");
    setEditTone(r.voice_guide.tone || "");
    setEditForbidden((r.voice_guide.forbidden_phrases || []).join(", "));
  };

  const handleAnalyze = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError("");
    setNotice("");
    try {
      const res = await apiFetch<OnboardingRun>("/api/muse/onboarding/analyze", {
        method: "POST",
        body: JSON.stringify({ website_url: url, max_pages: maxPages }),
      });
      applyRun(res);
      setNotice(`Analyzed ${res.pages_fetched} page(s). Review and edit below before saving.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Analysis failed");
    } finally {
      setLoading(false);
    }
  };

  const handleSave = async () => {
    if (!run) return;
    setError("");
    setNotice("");
    try {
      const res = await apiFetch<{ voice_version: number }>(`/api/muse/onboarding/runs/${run.id}/save`, {
        method: "POST",
        body: JSON.stringify({
          business_name: editName,
          business_summary: editSummary,
          target_audience: run.profile.target_audience || "",
          language,
          tone: editTone,
          persona: run.voice_guide.persona || "",
          vocabulary: run.voice_guide.vocabulary || [],
          preferred_phrases: run.voice_guide.preferred_phrases || [],
          forbidden_phrases: editForbidden.split(",").map((s) => s.trim()).filter(Boolean),
          guidelines: run.voice_guide.guidelines || "",
        }),
      });
      setNotice(`Brand & Voice profile saved (v${res.voice_version}).`);
      await onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Save failed");
    }
  };

  return (
    <div className="space-y-6">
      {error && <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</div>}
      {notice && <div className="rounded-lg border border-teal-200 bg-teal-50 p-3 text-sm text-teal-800">{notice}</div>}

      <form onSubmit={handleAnalyze} className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-3">
        <h2 className="text-base font-bold">Website URL Onboarding (SSRF-safe)</h2>
        <p className="text-xs text-slate-500">
          Reads the submitted page by default (respects robots.txt, blocks internal IPs). Optionally enable bounded crawl up to 5 pages.
        </p>
        <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
          <input
            required
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            placeholder="https://example.com"
            className="sm:col-span-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
          />
          <select value={maxPages} onChange={(e) => setMaxPages(Number(e.target.value))} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
            <option value={1}>Single page (default)</option>
            <option value={3}>Bounded crawl (3 pages)</option>
            <option value={5}>Bounded crawl (5 pages)</option>
          </select>
          <button disabled={!canWrite || loading} type="submit" className="rounded-lg bg-[#8B5CF6] hover:bg-violet-700 text-white px-4 py-2 text-sm font-medium disabled:opacity-60">
            {loading ? "Analyzing..." : "Analyze Site"}
          </button>
        </div>
      </form>

      {run && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="font-bold text-sm">Review &amp; Edit Before Saving</h3>
              {run.is_simulated && <SimulatedBadge label="Simulated" />}
            </div>
            <input value={editName} onChange={(e) => setEditName(e.target.value)} placeholder="Brand name" className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <textarea rows={3} value={editSummary} onChange={(e) => setEditSummary(e.target.value)} placeholder="Business summary" className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <input value={editTone} onChange={(e) => setEditTone(e.target.value)} placeholder="Brand tone" className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <input value={editForbidden} onChange={(e) => setEditForbidden(e.target.value)} placeholder="Forbidden phrases (comma-separated)" className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <div className="flex items-center gap-2">
              <select value={language} onChange={(e) => setLanguage(e.target.value)} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
                <option value="en">English</option>
                <option value="hi">Hindi</option>
                <option value="hinglish">Hinglish</option>
              </select>
              {canWrite && (
                <button type="button" onClick={handleSave} className="rounded-lg bg-[#8B5CF6] text-white px-4 py-2 text-sm font-medium">
                  Save Brand &amp; Voice
                </button>
              )}
            </div>
          </div>

          <div className="space-y-4">
            <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-2">
              <div className="flex items-center justify-between">
                <h3 className="font-bold text-sm">Likely Competitors</h3>
                <span className="text-[11px] rounded-full bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300 px-2 py-0.5 font-medium">Inferred — verify in Clarity</span>
              </div>
              {run.inferred_competitors.map((c, idx) => (
                <div key={idx} className="text-xs border-b last:border-0 border-slate-100 dark:border-slate-800 pb-2">
                  <div className="font-semibold">{c.name}</div>
                  <div className="text-slate-500">{c.positioning}</div>
                </div>
              ))}
            </div>

            <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-2">
              <h3 className="font-bold text-sm">Basic On-Page SEO Snapshot ({run.seo_snapshot.score ?? 0}/100)</h3>
              <ul className="text-xs text-slate-600 dark:text-slate-400 list-disc pl-4 space-y-1">
                {(run.seo_snapshot.issues || []).length === 0 ? (
                  <li>No obvious basic issues found.</li>
                ) : (
                  (run.seo_snapshot.issues || []).map((i, idx) => <li key={idx}>{i}</li>)
                )}
              </ul>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export function BrandsTab({
  brands,
  canWrite,
  onRefresh,
}: {
  brands: SubBrand[];
  canWrite: boolean;
  onRefresh: () => Promise<void>;
}) {
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [selectedBrandId, setSelectedBrandId] = useState("");
  const [language, setLanguage] = useState("en");
  const [tone, setTone] = useState("Clear, warm, practical");
  const [forbidden, setForbidden] = useState("guaranteed, hack, secret trick");
  const [preferred, setPreferred] = useState("clarity, real results");
  const [testText, setTestText] = useState("");
  const [testResult, setTestResult] = useState<{ score: number; passed: boolean; violations: string[] } | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!selectedBrandId && brands[0]) setSelectedBrandId(brands[0].id);
  }, [brands, selectedBrandId]);

  const handleCreateBrand = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      await apiFetch("/api/muse/brands", {
        method: "POST",
        body: JSON.stringify({ name, description }),
      });
      setName("");
      setDescription("");
      await onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create brand");
    }
  };

  const handleCreateVoice = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedBrandId) return;
    setError("");
    try {
      await apiFetch(`/api/muse/brands/${selectedBrandId}/voices`, {
        method: "POST",
        body: JSON.stringify({
          language,
          tone,
          preferred_phrases: preferred.split(",").map((s) => s.trim()).filter(Boolean),
          forbidden_phrases: forbidden.split(",").map((s) => s.trim()).filter(Boolean),
        }),
      });
      await onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save voice version");
    }
  };

  const handleValidate = async () => {
    const res = await apiFetch<{ score: number; passed: boolean; violations: string[] }>("/api/muse/voices/validate", {
      method: "POST",
      body: JSON.stringify({
        text: testText,
        preferred_phrases: preferred.split(",").map((s) => s.trim()).filter(Boolean),
        forbidden_phrases: forbidden.split(",").map((s) => s.trim()).filter(Boolean),
      }),
    });
    setTestResult(res);
  };

  return (
    <div className="space-y-6">
      {error && <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</div>}
      {canWrite && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <form onSubmit={handleCreateBrand} className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-3">
            <h2 className="text-base font-bold">Add Sub-Brand / Product Line</h2>
            <input required value={name} onChange={(e) => setName(e.target.value)} placeholder="Sub-brand name" className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <input value={description} onChange={(e) => setDescription(e.target.value)} placeholder="Short description" className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <button type="submit" className="rounded-lg bg-[#8B5CF6] text-white px-4 py-2 text-sm font-medium">Create Sub-Brand</button>
          </form>

          <form onSubmit={handleCreateVoice} className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-3">
            <h2 className="text-base font-bold">New Versioned Language Voice</h2>
            <div className="grid grid-cols-2 gap-2">
              <select value={selectedBrandId} onChange={(e) => setSelectedBrandId(e.target.value)} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
                {brands.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
              </select>
              <select value={language} onChange={(e) => setLanguage(e.target.value)} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
                <option value="en">English</option>
                <option value="hi">Hindi</option>
                <option value="hinglish">Hinglish</option>
              </select>
            </div>
            <input required value={tone} onChange={(e) => setTone(e.target.value)} placeholder="Tone & voice" className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <input value={preferred} onChange={(e) => setPreferred(e.target.value)} placeholder="Preferred phrases (comma-separated)" className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <input value={forbidden} onChange={(e) => setForbidden(e.target.value)} placeholder="Forbidden phrases (enforced post-generation)" className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <button disabled={!selectedBrandId} type="submit" className="rounded-lg bg-[#8B5CF6] text-white px-4 py-2 text-sm font-medium disabled:opacity-50">Save New Voice Version</button>
          </form>
        </div>
      )}

      <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-3">
        <h3 className="font-bold text-sm">Forbidden-Phrase Validator Check</h3>
        <div className="flex flex-col sm:flex-row gap-2">
          <input value={testText} onChange={(e) => setTestText(e.target.value)} placeholder="Paste text to check against forbidden phrases..." className="flex-1 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          <button type="button" onClick={handleValidate} className="rounded-lg border border-violet-300 text-violet-700 px-4 py-2 text-sm font-medium">Validate</button>
        </div>
        {testResult && (
          <div className={`text-xs rounded-lg p-2.5 ${testResult.passed ? "bg-teal-50 text-teal-800" : "bg-red-50 text-red-700"}`}>
            Score: {testResult.score}/100 · {testResult.passed ? "Passed — no forbidden phrases found." : `Blocked phrases detected: ${testResult.violations.join(", ")}`}
          </div>
        )}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {brands.length === 0 ? (
          <p className="text-sm text-slate-500">No sub-brands yet. Complete URL Onboarding or add one above.</p>
        ) : (
          brands.map((b) => (
            <div key={b.id} className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-2">
              <div className="font-bold text-sm">{b.name} {b.is_default && <span className="text-[10px] rounded bg-violet-100 text-violet-800 px-1.5 py-0.5 ml-1">Default</span>}</div>
              <p className="text-xs text-slate-500">{b.description}</p>
              <div className="space-y-1.5 pt-1">
                {b.voices.map((v) => (
                  <div key={v.id} className="text-xs rounded-lg bg-slate-50 dark:bg-slate-950 p-2">
                    <span className="font-semibold uppercase">{v.language}</span> · v{v.version} {v.is_active ? "(active)" : "(archived)"} — {v.tone}
                    {v.forbidden_phrases.length > 0 && (
                      <div className="text-red-600 dark:text-red-400 mt-0.5">Avoid: {v.forbidden_phrases.join(", ")}</div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
