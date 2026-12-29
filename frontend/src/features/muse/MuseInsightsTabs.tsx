import { FormEvent, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { apiFetch } from "../../lib/api";

interface AnalyticsSummary {
  pipeline_funnel: Record<string, number>;
  by_channel: Record<string, number>;
  video_projects: number;
  ai_video_clips: number;
  totals: { impressions: number; likes: number; comments: number; shares: number };
  metric_source_breakdown: Record<string, number>;
  geo_trend_link: string;
  note: string;
}

interface ActivityJob {
  id: string;
  job_type: string;
  status: string;
  attempts: number;
  max_attempts: number;
  last_error: string | null;
  created_at: string;
}

interface PdfTemplate {
  id: string;
  title: string;
  category: string;
  description: string;
  pages: number;
  format: string;
}

export function AnalyticsTab({ canWrite }: { canWrite: boolean }) {
  const [data, setData] = useState<AnalyticsSummary | null>(null);
  const [channel, setChannel] = useState("linkedin");
  const [impressions, setImpressions] = useState(0);
  const [engagement, setEngagement] = useState(0);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  const load = async () => {
    try {
      setData(await apiFetch<AnalyticsSummary>("/api/muse/analytics/summary"));
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to load analytics");
    }
  };

  useEffect(() => {
    load();
  }, []);

  const submitManual = async (e: FormEvent) => {
    e.preventDefault();
    try {
      await apiFetch("/api/muse/analytics/manual", {
        method: "POST",
        body: JSON.stringify({ channel, impressions, engagement, clicks: 0 }),
      });
      setMsg("Manual metric recorded (metric_source: manual).");
      await load();
    } catch (error) {
      setErr(error instanceof Error ? error.message : "Failed to save metric");
    }
  };

  return (
    <div className="space-y-4">
      {err && <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-700">{err}</div>}
      {msg && <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-700">{msg}</div>}
      {data && (
        <>
          <div className="rounded-xl border border-slate-200 dark:border-slate-800 p-4 space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="font-semibold text-sm">Muse Analytics (Source-Attributed)</h3>
              <Link to={data.geo_trend_link} className="text-xs text-[#8B5CF6] underline">
                Open Clarity for GEO Trends →
              </Link>
            </div>
            <p className="text-xs text-slate-500">{data.note}</p>
            <div className="grid gap-3 sm:grid-cols-4 pt-2 text-xs">
              <div className="rounded-lg bg-slate-50 dark:bg-slate-900 p-3">Impressions: <strong className="block text-lg">{data.totals.impressions.toLocaleString()}</strong></div>
              <div className="rounded-lg bg-slate-50 dark:bg-slate-900 p-3">Likes / Eng.: <strong className="block text-lg">{data.totals.likes.toLocaleString()}</strong></div>
              <div className="rounded-lg bg-slate-50 dark:bg-slate-900 p-3">Video Projects: <strong className="block text-lg">{data.video_projects}</strong></div>
              <div className="rounded-lg bg-slate-50 dark:bg-slate-900 p-3">AI Clips: <strong className="block text-lg">{data.ai_video_clips}</strong></div>
            </div>
            <div className="flex flex-wrap gap-2 pt-2 text-[11px]">
              <span className="rounded bg-emerald-50 dark:bg-emerald-950 text-emerald-700 dark:text-emerald-300 px-2 py-0.5">API rows: {data.metric_source_breakdown.api || 0}</span>
              <span className="rounded bg-blue-50 dark:bg-blue-950 text-blue-700 dark:text-blue-300 px-2 py-0.5">Manual rows: {data.metric_source_breakdown.manual || 0}</span>
              <span className="rounded bg-amber-50 dark:bg-amber-950 text-amber-700 dark:text-amber-300 px-2 py-0.5">Simulated rows: {data.metric_source_breakdown.simulated || 0}</span>
            </div>
          </div>
          {canWrite && (
            <form onSubmit={submitManual} className="rounded-xl border border-slate-200 dark:border-slate-800 p-4 grid gap-2 sm:grid-cols-4">
              <div className="sm:col-span-4 text-xs font-medium">Manual Metric Entry Fallback (for channels without API read access)</div>
              <select value={channel} onChange={(e) => setChannel(e.target.value)} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-2 py-1.5 text-xs">
                <option value="linkedin">LinkedIn</option>
                <option value="x">X</option>
                <option value="instagram">Instagram</option>
                <option value="youtube">YouTube</option>
              </select>
              <input type="number" min={0} value={impressions} onChange={(e) => setImpressions(Number(e.target.value))} placeholder="Impressions" className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-2 py-1.5 text-xs" />
              <input type="number" min={0} value={engagement} onChange={(e) => setEngagement(Number(e.target.value))} placeholder="Engagement" className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-2 py-1.5 text-xs" />
              <button type="submit" className="rounded-lg bg-[#8B5CF6] text-white px-3 py-1.5 text-xs font-medium">Record Manual Metric</button>
            </form>
          )}
        </>
      )}
    </div>
  );
}

export function ActivityTab() {
  const [jobs, setJobs] = useState<ActivityJob[]>([]);
  const [err, setErr] = useState("");

  useEffect(() => {
    apiFetch<ActivityJob[]>("/api/muse/activity")
      .then(setJobs)
      .catch((e) => setErr(e instanceof Error ? e.message : "Failed to load activity"));
  }, []);

  return (
    <div className="rounded-xl border border-slate-200 dark:border-slate-800 p-4 space-y-3">
      <h3 className="font-semibold text-sm">Activity &amp; Background Jobs</h3>
      {err && <div role="alert" className="text-xs text-red-600">{err}</div>}
      {jobs.length === 0 ? (
        <p className="text-xs text-slate-500">No background jobs recorded yet.</p>
      ) : (
        <div className="space-y-2">
          {jobs.map((j) => (
            <div key={j.id} className="rounded-lg border border-slate-200 dark:border-slate-700 p-2.5 text-xs flex flex-wrap justify-between gap-2">
              <div>
                <span className="font-medium">{j.job_type}</span> · Attempts {j.attempts}/{j.max_attempts}
                {j.last_error && <div className="text-red-600">{j.last_error}</div>}
              </div>
              <span className="rounded bg-slate-100 dark:bg-slate-800 px-2 py-0.5">{j.status}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export function LibraryTab() {
  const [templates, setTemplates] = useState<PdfTemplate[]>([]);

  useEffect(() => {
    apiFetch<{ templates: PdfTemplate[] }>("/api/muse/library/templates")
      .then((res) => setTemplates(res.templates))
      .catch(() => setTemplates([]));
  }, []);

  return (
    <div className="rounded-xl border border-slate-200 dark:border-slate-800 p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-semibold text-sm">Shared Library &amp; Attachable PDF Templates</h3>
        <Link to="/llms" className="text-xs text-[#8B5CF6] underline">Open public /llms generator →</Link>
      </div>
      <div className="grid gap-3 sm:grid-cols-3">
        {templates.map((t) => (
          <div key={t.id} className="rounded-lg border border-slate-200 dark:border-slate-700 p-3 text-xs space-y-1">
            <div className="font-semibold">{t.title}</div>
            <p className="text-slate-500">{t.description}</p>
            <div className="text-[11px] text-slate-400">{t.format} · {t.pages} pages · {t.category}</div>
          </div>
        ))}
      </div>
    </div>
  );
}
