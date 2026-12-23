import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Layout } from "../../components/Layout";
import { apiFetch } from "../../lib/api";
import { useAuth } from "../../lib/auth";

interface GoalDetail {
  id: string;
  title: string;
  target_metric: string;
  target_value: number;
  status: string;
  campaign: {
    id: string;
    name: string;
    tracking_code: string;
    lead_form_url: string;
  } | null;
  report: {
    funnel: {
      content_created: number;
      content_approved: number;
      content_published: number;
      leads_captured: number;
      leads_qualified: number;
      calls_booked: number;
    };
    progress: {
      current: number;
      target: number;
      percent: number;
      behind_pace: boolean;
    };
    suggested_adjustment: string;
  };
  tasks: Array<{
    id: string;
    title: string;
    agent_name: string;
    risk_level: string;
    status: string;
    expected_output: string;
    error_message: string | null;
  }>;
}

export function GoalDetailPage() {
  const { goalId } = useParams<{ goalId: string }>();
  const { currentWorkspace } = useAuth();
  const [goal, setGoal] = useState<GoalDetail | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const canWrite = currentWorkspace?.role === "owner" || currentWorkspace?.role === "editor";

  const loadGoal = async () => {
    if (!goalId) return;
    try {
      setGoal(await apiFetch<GoalDetail>(`/api/orbit/goals/${goalId}`));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load goal");
    }
  };

  useEffect(() => {
    loadGoal();
  }, [goalId, currentWorkspace?.id]);

  const handleExecute = async () => {
    if (!goalId) return;
    setError("");
    setNotice("");
    try {
      await apiFetch(`/api/orbit/goals/${goalId}/execute`, { method: "POST" });
      setNotice("Connected campaign launched! Review the queued draft in Sentinel.");
      await loadGoal();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Execution failed");
    }
  };

  const handleTaskAction = async (taskId: string, action: "retry" | "cancel" | "resume") => {
    setError("");
    try {
      await apiFetch(`/api/orbit/tasks/${taskId}/action`, {
        method: "POST",
        body: JSON.stringify({ action }),
      });
      await loadGoal();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Task action failed");
    }
  };

  if (!goal) {
    return (
      <Layout title="Goal Detail" motive="Track campaign progress, tasks, and attribution." accentColor="#1E3A5F">
        <p className="text-sm text-slate-500">{error || "Loading goal..."}</p>
      </Layout>
    );
  }

  return (
    <Layout title={goal.title} motive="Connected campaign attribution, live task board, and report." accentColor="#1E3A5F">
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Link to="/app/orbit" className="text-xs font-medium text-sky-600 hover:underline">← Back to Orbit</Link>
          {canWrite && (
            <button onClick={handleExecute} className="rounded-lg bg-[#1E3A5F] hover:bg-[#162d4a] text-white px-4 py-2 text-sm font-medium">
              Launch / Resume Campaign
            </button>
          )}
        </div>

        {error && <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</div>}
        {notice && <div className="rounded-lg border border-teal-200 bg-teal-50 p-3 text-sm text-teal-800">{notice}</div>}

        {/* Progress & Funnel */}
        <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-base font-bold">
              Progress: {goal.report.progress.current} / {goal.report.progress.target} ({goal.report.progress.percent}%)
            </h2>
            <span className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${goal.report.progress.behind_pace ? "bg-amber-100 text-amber-800" : "bg-teal-100 text-teal-800"}`}>
              {goal.report.progress.behind_pace ? "Behind pace" : "On track"}
            </span>
          </div>
          <p className="text-sm text-slate-600 dark:text-slate-400">{goal.report.suggested_adjustment}</p>
          <div className="grid grid-cols-2 sm:grid-cols-6 gap-3 text-center">
            {Object.entries(goal.report.funnel).map(([k, v]) => (
              <div key={k} className="rounded-xl bg-slate-50 dark:bg-slate-800 p-3">
                <div className="text-lg font-bold">{v}</div>
                <div className="text-[11px] text-slate-500 capitalize">{k.replace(/_/g, " ")}</div>
              </div>
            ))}
          </div>
          {goal.campaign && (
            <div className="text-xs text-slate-600 dark:text-slate-400 pt-1">
              Tracking Link:{" "}
              <a href={goal.campaign.lead_form_url} className="font-mono underline text-teal-700 dark:text-teal-300">
                {goal.campaign.lead_form_url}
              </a>
            </div>
          )}
        </section>

        {/* Live Task Board */}
        <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm space-y-3">
          <h2 className="text-base font-bold">Live Task Board</h2>
          {goal.tasks.map((t) => (
            <div key={t.id} className="rounded-xl border border-slate-200 dark:border-slate-800 p-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div>
                <div className="text-sm font-semibold">{t.title}</div>
                <div className="text-xs text-slate-500">
                  {t.agent_name} · Risk: {t.risk_level} · Expected: {t.expected_output}
                </div>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="rounded-full bg-slate-100 dark:bg-slate-800 px-2.5 py-0.5 text-xs font-medium capitalize">
                  {t.status.replace("_", " ")}
                </span>
                {canWrite && t.status === "failed" && (
                  <button onClick={() => handleTaskAction(t.id, "retry")} className="text-xs text-sky-600 hover:underline">Retry</button>
                )}
                {canWrite && ["pending", "running", "waiting_approval"].includes(t.status) && (
                  <button onClick={() => handleTaskAction(t.id, "cancel")} className="text-xs text-red-600 hover:underline">Cancel</button>
                )}
                {canWrite && t.status === "cancelled" && (
                  <button onClick={() => handleTaskAction(t.id, "resume")} className="text-xs text-teal-600 hover:underline">Resume</button>
                )}
              </div>
            </div>
          ))}
        </section>
      </div>
    </Layout>
  );
}
