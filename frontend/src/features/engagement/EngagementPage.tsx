import { useEffect, useState } from "react";
import { Layout } from "../../components/Layout";
import { SimulatedBadge } from "../../components/Badge";
import { getProduct } from "../../config/products";
import { apiFetch } from "../../lib/api";
import { useAuth } from "../../lib/auth";

interface ForecastResult {
  platform: string;
  reach_low: number;
  reach_high: number;
  conv_low: number;
  conv_high: number;
  confidence: string;
  note: string;
}

interface Experiment {
  id: string;
  name: string;
  status: string;
  winner_label: string | null;
  is_simulated: boolean;
}

interface WeeklySummary {
  summary_text: string;
  what_changed: string[];
  at_risk: string[];
  next_actions: string[];
}

export function EngagementPage() {
  const eng = getProduct("engagement");
  const { currentWorkspace } = useAuth();
  const [forecast, setForecast] = useState<ForecastResult | null>(null);
  const [experiments, setExperiments] = useState<Experiment[]>([]);
  const [summary, setSummary] = useState<WeeklySummary | null>(null);
  const [error, setError] = useState("");

  const loadData = async () => {
    try {
      const [exps, sum] = await Promise.all([
        apiFetch<Experiment[]>("/api/engagement/experiments"),
        apiFetch<WeeklySummary>("/api/ops/weekly-summary"),
      ]);
      setExperiments(exps);
      setSummary(sum);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load Engagement Tracking");
    }
  };

  useEffect(() => {
    loadData();
  }, [currentWorkspace?.id]);

  const handleForecast = async () => {
    setError("");
    try {
      setForecast(
        await apiFetch<ForecastResult>("/api/engagement/forecast", {
          method: "POST",
          body: JSON.stringify({ platform: "instagram" }),
        })
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Forecast failed");
    }
  };

  return (
    <Layout title={eng.name} motive={eng.motive} accentColor={eng.accentColor}>
      <div className="space-y-6">
        <div className="flex items-center justify-between">
          <p className="text-xs text-slate-500">Forecasts show ranges with confidence; experiments require sufficient sample size.</p>
          <SimulatedBadge label="Simulated" />
        </div>
        {error && <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</div>}

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-bold">Pre-Post Forecast</h2>
              <button onClick={handleForecast} className="rounded-lg bg-[#0EA5E9] text-white px-3 py-1.5 text-xs font-medium">
                Run Forecast
              </button>
            </div>
            {forecast ? (
              <div className="rounded-xl bg-slate-50 dark:bg-slate-800 p-4 text-sm space-y-1">
                <div><strong>Reach range:</strong> {forecast.reach_low} – {forecast.reach_high}</div>
                <div><strong>Conversions range:</strong> {forecast.conv_low} – {forecast.conv_high}</div>
                <div><strong>Confidence:</strong> <span className="capitalize">{forecast.confidence.replace(/_/g, " ")}</span></div>
                <p className="text-xs text-slate-500">{forecast.note}</p>
              </div>
            ) : (
              <p className="text-sm text-slate-500">Click "Run Forecast" to estimate reach and conversions for your next post.</p>
            )}
          </section>

          <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm space-y-3">
            <h2 className="text-base font-bold">A/B Experiments</h2>
            {experiments.length === 0 ? (
              <p className="text-sm text-slate-500">No experiments yet.</p>
            ) : (
              experiments.map((ex) => (
                <div key={ex.id} className="rounded-xl border border-slate-200 dark:border-slate-800 p-3 text-sm flex items-center justify-between">
                  <div>
                    <div className="font-semibold">{ex.name}</div>
                    <div className="text-xs text-slate-500 capitalize">
                      Status: {ex.status} {ex.winner_label ? `· Winner: ${ex.winner_label}` : ""}
                    </div>
                  </div>
                  {ex.is_simulated && <SimulatedBadge label="Simulated" />}
                </div>
              ))
            )}
          </section>
        </div>

        {summary && (
          <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm space-y-3">
            <h2 className="text-base font-bold">Weekly Business Ops Summary</h2>
            <p className="text-sm">{summary.summary_text}</p>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
              <div className="rounded-xl bg-slate-50 dark:bg-slate-800 p-3">
                <div className="font-bold uppercase text-slate-500 mb-1">What Changed</div>
                <ul className="list-disc pl-4 space-y-1">{summary.what_changed.map((i, idx) => <li key={idx}>{i}</li>)}</ul>
              </div>
              <div className="rounded-xl bg-slate-50 dark:bg-slate-800 p-3">
                <div className="font-bold uppercase text-slate-500 mb-1">At Risk</div>
                <ul className="list-disc pl-4 space-y-1">{summary.at_risk.map((i, idx) => <li key={idx}>{i}</li>)}</ul>
              </div>
              <div className="rounded-xl bg-slate-50 dark:bg-slate-800 p-3">
                <div className="font-bold uppercase text-slate-500 mb-1">3 Next Actions</div>
                <ul className="list-disc pl-4 space-y-1">{summary.next_actions.map((i, idx) => <li key={idx}>{i}</li>)}</ul>
              </div>
            </div>
          </section>
        )}
      </div>
    </Layout>
  );
}
