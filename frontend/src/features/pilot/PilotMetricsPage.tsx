import React, { useEffect, useState } from "react";
import { Layout } from "../../components/Layout";
import { apiFetch } from "../../lib/api";
import { useAuth } from "../../lib/auth";

interface PilotTarget {
  metric: string;
  target: string;
  status: string;
}

interface Measurement {
  id: string;
  phase: string;
  coordination_hours_per_week: number;
  campaign_setup_days: number;
  monthly_tool_spend_inr: number;
  campaign_completed: boolean;
  notes: string;
}

export function PilotMetricsPage() {
  const { currentWorkspace } = useAuth();
  const [targets, setTargets] = useState<PilotTarget[]>([]);
  const [targetsNote, setTargetsNote] = useState("");
  const [measurements, setMeasurements] = useState<Measurement[]>([]);
  const [phase, setPhase] = useState<"baseline" | "followup">("followup");
  const [hours, setHours] = useState("6");
  const [setupDays, setSetupDays] = useState("1");
  const [spend, setSpend] = useState("1500");
  const [completed, setCompleted] = useState(true);
  const [feedback, setFeedback] = useState("");
  const [notice, setNotice] = useState("");

  const loadDashboard = async () => {
    const data = await apiFetch<{ targets_note: string; targets: PilotTarget[]; measurements: Measurement[] }>("/api/pilot/dashboard");
    setTargetsNote(data.targets_note);
    setTargets(data.targets);
    setMeasurements(data.measurements);
  };

  useEffect(() => {
    loadDashboard().catch(() => {});
  }, [currentWorkspace?.id]);

  const handleRecord = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiFetch("/api/pilot/measurements", {
      method: "POST",
      body: JSON.stringify({
        phase,
        coordination_hours_per_week: Number(hours),
        campaign_setup_days: Number(setupDays),
        monthly_tool_spend_inr: Number(spend),
        campaign_completed: completed,
      }),
    });
    setNotice("Measurement recorded.");
    await loadDashboard();
  };

  const handleFeedback = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiFetch("/api/pilot/feedback", {
      method: "POST",
      body: JSON.stringify({ entry_type: "feedback", rating: 5, summary: feedback }),
    });
    setFeedback("");
    setNotice("Feedback saved.");
  };

  return (
    <Layout title="Pilot Metrics" motive="Measure coordination time, setup speed, and campaign completion." accentColor="#1E3A5F">
      <div className="space-y-6 max-w-5xl">
        <div className="rounded-xl border border-amber-200 bg-amber-50 dark:border-amber-800 dark:bg-amber-950/40 p-3 text-xs text-amber-800 dark:text-amber-300">
          {targetsNote || "The benchmarks below are prototype pilot targets, NOT achieved results."}
        </div>
        {notice && <div className="rounded-lg border border-teal-200 bg-teal-50 p-3 text-sm text-teal-800">{notice}</div>}

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {targets.map((t) => (
            <div key={t.metric} className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-sm">
              <div className="text-xs text-slate-500">{t.metric}</div>
              <div className="text-sm font-bold mt-1">{t.target}</div>
              <div className="text-[11px] text-amber-700 dark:text-amber-400 mt-1">{t.status}</div>
            </div>
          ))}
        </div>

        <form onSubmit={handleRecord} className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm grid grid-cols-1 sm:grid-cols-6 gap-3 items-end">
          <div>
            <label className="block text-xs font-medium mb-1">Phase</label>
            <select value={phase} onChange={(e) => setPhase(e.target.value as "baseline" | "followup")} className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-2 py-2 text-sm">
              <option value="baseline">Baseline</option>
              <option value="followup">Follow-up</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Coord hrs/wk</label>
            <input type="number" step="0.5" value={hours} onChange={(e) => setHours(e.target.value)} className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-2 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Setup days</label>
            <input type="number" step="0.5" value={setupDays} onChange={(e) => setSetupDays(e.target.value)} className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-2 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Tool spend (₹)</label>
            <input type="number" value={spend} onChange={(e) => setSpend(e.target.value)} className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-2 py-2 text-sm" />
          </div>
          <label className="flex items-center gap-2 text-xs pb-2">
            <input type="checkbox" checked={completed} onChange={(e) => setCompleted(e.target.checked)} />
            Completed
          </label>
          <button type="submit" className="rounded-lg bg-[#1E3A5F] text-white px-4 py-2 text-sm font-medium">Save</button>
        </form>

        <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-bold">Recorded Measurements ({measurements.length})</h2>
            <a href="/api/pilot/export.csv" className="rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs font-medium hover:bg-slate-100 dark:hover:bg-slate-800">
              Export CSV
            </a>
          </div>
          {measurements.length === 0 ? (
            <p className="text-sm text-slate-500">No measurements recorded yet.</p>
          ) : (
            <div className="divide-y divide-slate-100 dark:divide-slate-800 text-xs">
              {measurements.map((m) => (
                <div key={m.id} className="py-2 flex flex-wrap justify-between gap-2">
                  <span className="font-semibold capitalize">{m.phase}</span>
                  <span>{m.coordination_hours_per_week} hrs/wk · {m.campaign_setup_days} days · ₹{m.monthly_tool_spend_inr}/mo</span>
                </div>
              ))}
            </div>
          )}
        </section>

        <form onSubmit={handleFeedback} className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm flex gap-3">
          <input required value={feedback} onChange={(e) => setFeedback(e.target.value)} placeholder="Log pilot feedback or interview takeaway..." className="flex-1 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          <button type="submit" className="rounded-lg bg-[#1E3A5F] text-white px-4 py-2 text-sm font-medium">Log Feedback</button>
        </form>
      </div>
    </Layout>
  );
}
