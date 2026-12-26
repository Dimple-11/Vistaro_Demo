import React, { useEffect, useState } from "react";
import { Layout } from "../../components/Layout";
import { SimulatedBadge } from "../../components/Badge";
import { getProduct } from "../../config/products";
import { apiFetch } from "../../lib/api";
import { useAuth } from "../../lib/auth";

interface BrandAudit {
  id: string;
  source_type: string;
  overall_score: number;
  messaging_score: number;
  voice_score: number;
  visual_score: number;
  reasons: string[];
  fixes: string[];
  is_simulated: boolean;
}

interface VisibilityRunRow {
  run_id: string;
  prompt_question: string;
  platform: string;
  sample_size: number;
  mention_count: number;
  mention_rate: number;
  avg_position: number | null;
  sentiment: string;
  competitors_mentioned: string[];
  is_simulated: boolean;
}

export function ClarityPage() {
  const clarity = getProduct("clarity");
  const { currentWorkspace } = useAuth();
  const [tab, setTab] = useState<"audit" | "visibility">("audit");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  // Brand Profile & Audit
  const [mission, setMission] = useState("");
  const [voice, setVoice] = useState("Warm, clear, encouraging");
  const [wordsUse, setWordsUse] = useState("live, interactive, concept clarity");
  const [wordsAvoid, setWordsAvoid] = useState("guaranteed, hack");
  const [colors, setColors] = useState("#1E3A5F, #EC4899");
  const [auditInput, setAuditInput] = useState("");
  const [auditType, setAuditType] = useState<"text" | "url" | "image">("text");
  const [audits, setAudits] = useState<BrandAudit[]>([]);

  // AI Visibility
  const [prompts, setPrompts] = useState<Array<{ id: string; question: string }>>([]);
  const [suggestions, setSuggestions] = useState<string[]>([]);
  const [disclaimer, setDisclaimer] = useState("");
  const [newQuestion, setNewQuestion] = useState("");
  const [runs, setRuns] = useState<VisibilityRunRow[]>([]);

  const canWrite = currentWorkspace?.role === "owner" || currentWorkspace?.role === "editor";

  const loadData = async () => {
    try {
      const [profile, auditList, pData, rData] = await Promise.all([
        apiFetch<{ mission: string; voice: string; words_to_use: string[]; words_to_avoid: string[]; colors: string[] } | null>("/api/clarity/brand-profile"),
        apiFetch<BrandAudit[]>("/api/clarity/audits"),
        apiFetch<{ prompts: Array<{ id: string; question: string }>; suggestions: string[]; disclaimer: string }>("/api/clarity/visibility/prompts"),
        apiFetch<{ runs: VisibilityRunRow[]; disclaimer: string }>("/api/clarity/visibility/runs"),
      ]);
      if (profile) {
        setMission(profile.mission || "");
        setVoice(profile.voice || "");
        setWordsUse((profile.words_to_use || []).join(", "));
        setWordsAvoid((profile.words_to_avoid || []).join(", "));
        setColors((profile.colors || []).join(", "));
      }
      setAudits(auditList);
      setPrompts(pData.prompts);
      setSuggestions(pData.suggestions);
      setDisclaimer(pData.disclaimer || rData.disclaimer);
      setRuns(rData.runs);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load Clarity data");
    }
  };

  useEffect(() => {
    loadData();
  }, [currentWorkspace?.id]);

  const handleSaveProfile = async (approve: boolean) => {
    setError("");
    setNotice("");
    try {
      await apiFetch("/api/clarity/brand-profile", {
        method: "POST",
        body: JSON.stringify({
          mission,
          voice,
          words_to_use: wordsUse.split(",").map((s) => s.trim()).filter(Boolean),
          words_to_avoid: wordsAvoid.split(",").map((s) => s.trim()).filter(Boolean),
          colors: colors.split(",").map((s) => s.trim()).filter(Boolean),
          approve,
        }),
      });
      setNotice(approve ? "Brand profile approved and shared with Muse and all agents." : "Brand profile draft saved.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save profile");
    }
  };

  const handleAudit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      await apiFetch("/api/clarity/audit", {
        method: "POST",
        body: JSON.stringify({ source_type: auditType, source_input: auditInput }),
      });
      setAuditInput("");
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Audit failed");
    }
  };

  const handleAddPrompt = async (questionText: string) => {
    setError("");
    try {
      await apiFetch("/api/clarity/visibility/prompts", {
        method: "POST",
        body: JSON.stringify({ question: questionText }),
      });
      setNewQuestion("");
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add question");
    }
  };

  const handleRunVisibility = async (promptId: string) => {
    setError("");
    try {
      await apiFetch("/api/clarity/visibility/run", {
        method: "POST",
        body: JSON.stringify({
          prompt_id: promptId,
          platforms: ["chatgpt", "gemini", "perplexity", "google_ai_overviews"],
          sample_size: 3,
        }),
      });
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Visibility run failed");
    }
  };

  const handleFixGap = async (promptQuestion: string, platform: string) => {
    setError("");
    setNotice("");
    try {
      await apiFetch("/api/clarity/visibility/fix-gap", {
        method: "POST",
        body: JSON.stringify({ prompt_question: promptQuestion, platform }),
      });
      setNotice("Draft created in Muse! Open Muse to review and submit for approval.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not send gap to Muse");
    }
  };

  return (
    <Layout title={clarity.name} motive={clarity.motive} accentColor={clarity.accentColor}>
      <div className="space-y-5">
        <div className="flex flex-wrap gap-2">
          <button
            onClick={() => setTab("audit")}
            className={`rounded-lg px-4 py-2 text-sm font-medium ${tab === "audit" ? "bg-[#EC4899] text-white" : "bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800"}`}
          >
            Brand Profile &amp; Audit
          </button>
          <button
            onClick={() => setTab("visibility")}
            className={`rounded-lg px-4 py-2 text-sm font-medium ${tab === "visibility" ? "bg-[#EC4899] text-white" : "bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800"}`}
          >
            AI Visibility Agent
          </button>
        </div>

        {error && <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</div>}
        {notice && <div className="rounded-lg border border-teal-200 bg-teal-50 p-3 text-sm text-teal-800">{notice}</div>}

        {tab === "audit" ? (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-3 shadow-sm">
              <h2 className="text-base font-bold">Brand Profile</h2>
              <textarea value={mission} onChange={(e) => setMission(e.target.value)} rows={2} placeholder="Brand mission..." className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
              <input value={voice} onChange={(e) => setVoice(e.target.value)} placeholder="Brand voice" className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
              <input value={wordsUse} onChange={(e) => setWordsUse(e.target.value)} placeholder="Words to use (comma-separated)" className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
              <input value={wordsAvoid} onChange={(e) => setWordsAvoid(e.target.value)} placeholder="Words to avoid (comma-separated)" className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
              <input value={colors} onChange={(e) => setColors(e.target.value)} placeholder="Brand colours (#1E3A5F, #EC4899)" className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
              {canWrite && (
                <div className="flex gap-2">
                  <button onClick={() => handleSaveProfile(false)} className="rounded-lg border border-slate-300 dark:border-slate-700 px-4 py-2 text-sm font-medium">Save Draft</button>
                  <button onClick={() => handleSaveProfile(true)} className="rounded-lg bg-[#EC4899] text-white px-4 py-2 text-sm font-medium">Approve Profile</button>
                </div>
              )}
            </section>

            <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-3 shadow-sm">
              <h2 className="text-base font-bold">Run Brand Audit</h2>
              <form onSubmit={handleAudit} className="space-y-3">
                <select value={auditType} onChange={(e) => setAuditType(e.target.value as "text" | "url" | "image")} className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
                  <option value="text">Pasted copy / text</option>
                  <option value="url">Website text / URL</option>
                  <option value="image">Image metadata / caption</option>
                </select>
                <textarea required rows={4} value={auditInput} onChange={(e) => setAuditInput(e.target.value)} placeholder="Paste your landing copy, post caption, or image description..." className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
                {canWrite && (
                  <button type="submit" className="rounded-lg bg-[#EC4899] text-white px-4 py-2 text-sm font-medium">Audit Now</button>
                )}
              </form>

              <div className="pt-3 space-y-3">
                {audits.map((a) => (
                  <div key={a.id} className="rounded-xl border border-slate-200 dark:border-slate-800 p-3 text-xs space-y-1.5">
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-sm">Overall: {a.overall_score}/100</span>
                      {a.is_simulated && <SimulatedBadge label="Simulated" />}
                    </div>
                    <div className="text-slate-500">Messaging: {a.messaging_score} · Voice: {a.voice_score} · Visual: {a.visual_score}</div>
                    <ul className="list-disc pl-4 space-y-0.5">{a.fixes.map((f, i) => <li key={i}>{f}</li>)}</ul>
                  </div>
                ))}
              </div>
            </section>
          </div>
        ) : (
          <div className="space-y-5">
            <div className="rounded-xl border border-amber-200 bg-amber-50 dark:border-amber-800 dark:bg-amber-950/40 p-3 text-xs text-amber-800 dark:text-amber-300 flex items-center justify-between gap-3">
              <span>{disclaimer || "API answers may differ from consumer apps. Fixing a gap never guarantees higher visibility."}</span>
              <SimulatedBadge label="Simulated" />
            </div>

            {canWrite && (
              <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-3 shadow-sm">
                <h2 className="text-base font-bold">Buyer Questions</h2>
                <div className="flex gap-2">
                  <input value={newQuestion} onChange={(e) => setNewQuestion(e.target.value)} placeholder="e.g. Best Class 10 Science coaching online in India?" className="flex-1 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
                  <button onClick={() => newQuestion && handleAddPrompt(newQuestion)} className="rounded-lg bg-[#EC4899] text-white px-4 py-2 text-sm font-medium">Save Question</button>
                </div>
                <div className="flex flex-wrap gap-2">
                  {suggestions.map((s) => (
                    <button key={s} onClick={() => handleAddPrompt(s)} className="rounded-full border border-slate-200 dark:border-slate-700 px-3 py-1 text-xs hover:bg-slate-100 dark:hover:bg-slate-800">
                      + {s}
                    </button>
                  ))}
                </div>
              </div>
            )}

            <div className="space-y-2">
              {prompts.map((p) => (
                <div key={p.id} className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 flex items-center justify-between gap-3">
                  <span className="text-sm font-medium">{p.question}</span>
                  {canWrite && (
                    <button onClick={() => handleRunVisibility(p.id)} className="rounded-lg bg-[#EC4899] text-white px-3 py-1.5 text-xs font-medium shrink-0">
                      Run 4 Platforms
                    </button>
                  )}
                </div>
              ))}
            </div>

            {runs.length > 0 && (
              <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 overflow-x-auto shadow-sm">
                <h3 className="text-base font-bold mb-3">Platform Mention Report</h3>
                <table className="w-full text-xs text-left">
                  <thead className="border-b border-slate-200 dark:border-slate-800 uppercase text-slate-500">
                    <tr>
                      <th className="py-2 pr-3">Platform</th>
                      <th className="py-2 pr-3">Question</th>
                      <th className="py-2 pr-3">Mention Rate</th>
                      <th className="py-2 pr-3">Competitors</th>
                      <th className="py-2">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                    {runs.map((r) => (
                      <tr key={r.run_id}>
                        <td className="py-2 pr-3 font-medium capitalize">{r.platform.replace(/_/g, " ")}</td>
                        <td className="py-2 pr-3">{r.prompt_question}</td>
                        <td className="py-2 pr-3">{Math.round(r.mention_rate * 100)}% ({r.mention_count}/{r.sample_size})</td>
                        <td className="py-2 pr-3">{r.competitors_mentioned.join(", ")}</td>
                        <td className="py-2">
                          {canWrite && (
                            <button onClick={() => handleFixGap(r.prompt_question, r.platform)} className="text-violet-600 hover:underline font-medium">
                              Fix this gap →
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}
      </div>
    </Layout>
  );
}
