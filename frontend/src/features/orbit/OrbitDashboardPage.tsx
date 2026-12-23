import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Layout } from "../../components/Layout";
import { getProduct, PRODUCTS } from "../../config/products";
import { apiFetch } from "../../lib/api";
import { useAuth } from "../../lib/auth";

interface PlannedTask {
  temp_id: string;
  title: string;
  agent_name: string;
  input_payload: Record<string, unknown>;
  depends_on: string[];
  expected_output: string;
  risk_level: string;
}

export function OrbitDashboardPage() {
  const orbit = getProduct("orbit");
  const { currentWorkspace } = useAuth();
  const onboarding = (currentWorkspace?.onboarding_data || {}) as Record<string, unknown>;

  const [goalTitle, setGoalTitle] = useState("Get 50 qualified leads this month");
  const [targetValue, setTargetValue] = useState(50);
  const [deadlineDays, setDeadlineDays] = useState(30);
  const [plannedTasks, setPlannedTasks] = useState<PlannedTask[]>([]);
  const [planStatus, setPlanStatus] = useState("");
  const [planning, setPlanning] = useState(false);
  const [goals, setGoals] = useState<Array<{ id: string; title: string; target_value: number; status: string }>>([]);
  const [searchQ, setSearchQ] = useState("");
  const [searchRes, setSearchRes] = useState<{ goals: Array<{ id: string; title: string }>; leads: Array<{ id: string; name: string }>; content: Array<{ id: string; title: string }> } | null>(null);

  const canWriteGoals = currentWorkspace?.role === "owner" || currentWorkspace?.role === "editor";

  const loadGoals = async () => {
    try {
      setGoals(await apiFetch("/api/orbit/goals"));
    } catch {
      // ignore initial error when unauthenticated
    }
  };

  useEffect(() => {
    loadGoals();
  }, [currentWorkspace?.id]);

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!searchQ.trim()) return;
    const data = await apiFetch<{ goals: Array<{ id: string; title: string }>; leads: Array<{ id: string; name: string }>; content: Array<{ id: string; title: string }> }>(
      `/api/orbit/search?q=${encodeURIComponent(searchQ.trim())}`
    );
    setSearchRes(data);
  };

  const handleGeneratePlan = async (e: React.FormEvent) => {
    e.preventDefault();
    setPlanning(true);
    setPlanStatus("");
    try {
      const res = await apiFetch<{ tasks: PlannedTask[] }>("/api/orbit/plan", {
        method: "POST",
        body: JSON.stringify({
          title: goalTitle,
          target_metric: "qualified_leads",
          target_value: Number(targetValue),
          deadline_days: Number(deadlineDays),
        }),
      });
      setPlannedTasks(res.tasks);
    } catch (err) {
      setPlanStatus(err instanceof Error ? err.message : "Could not generate plan");
    } finally {
      setPlanning(false);
    }
  };

  const handleAcceptPlan = async () => {
    try {
      await apiFetch("/api/orbit/goals", {
        method: "POST",
        body: JSON.stringify({
          title: goalTitle,
          target_metric: "qualified_leads",
          target_value: Number(targetValue),
          deadline_days: Number(deadlineDays),
          tasks: plannedTasks,
          accept_plan: true,
        }),
      });
      setPlanStatus("Plan accepted and saved to Orbit.");
      setPlannedTasks([]);
      await loadGoals();
    } catch (err) {
      setPlanStatus(err instanceof Error ? err.message : "Could not save plan");
    }
  };

  return (
    <Layout title={orbit.name} motive={orbit.motive} accentColor={orbit.accentColor}>
      <div className="space-y-6">
        {/* Workspace Status Banner */}
        <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
            <div>
              <div className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                Active Workspace
              </div>
              <h2 className="text-xl font-bold mt-0.5">{currentWorkspace?.name}</h2>
              <p className="text-sm text-slate-600 dark:text-slate-400 mt-1">
                Role: <span className="font-semibold capitalize">{currentWorkspace?.role}</span> ·{" "}
                {currentWorkspace?.onboarding_completed
                  ? `Business: ${String(onboarding.business_type || "Configured")}`
                  : "Onboarding not completed yet"}
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <Link
                to="/onboarding"
                className="rounded-lg bg-[#1E3A5F] hover:bg-[#162d4a] text-white px-4 py-2 text-sm font-medium"
              >
                {currentWorkspace?.onboarding_completed ? "Update Business Profile" : "Complete Onboarding"}
              </Link>
              <Link
                to="/app/memory"
                className="rounded-lg border border-slate-300 dark:border-slate-700 px-4 py-2 text-sm font-medium hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                Business Memory
              </Link>
              <Link
                to="/app/sentinel"
                className="rounded-lg border border-slate-300 dark:border-slate-700 px-4 py-2 text-sm font-medium hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                Sentinel Approvals
              </Link>
            </div>
          </div>
        </section>

        {/* Autopilot Goal Planner */}
        {canWriteGoals && (
          <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm space-y-4">
            <div>
              <h3 className="text-base font-bold">Autopilot Goal Planner</h3>
              <p className="text-xs text-slate-500">Describe a goal with a number and deadline to generate an editable multi-agent task graph.</p>
            </div>
            <form onSubmit={handleGeneratePlan} className="grid grid-cols-1 sm:grid-cols-5 gap-3">
              <input
                required
                value={goalTitle}
                onChange={(e) => setGoalTitle(e.target.value)}
                placeholder="e.g. Get 50 qualified leads this month"
                className="sm:col-span-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
              />
              <input
                type="number"
                min={1}
                value={targetValue}
                onChange={(e) => setTargetValue(Number(e.target.value))}
                aria-label="Target value"
                className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
              />
              <input
                type="number"
                min={1}
                max={365}
                value={deadlineDays}
                onChange={(e) => setDeadlineDays(Number(e.target.value))}
                aria-label="Deadline in days"
                className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
              />
              <button
                type="submit"
                disabled={planning}
                className="rounded-lg bg-[#1E3A5F] hover:bg-[#162d4a] text-white px-4 py-2 text-sm font-medium disabled:opacity-60"
              >
                {planning ? "Planning..." : "Generate Plan"}
              </button>
            </form>

            {planStatus && <p className="text-xs font-medium text-teal-700 dark:text-teal-300">{planStatus}</p>}

            {plannedTasks.length > 0 && (
              <div className="space-y-3 pt-2">
                <div className="space-y-2">
                  {plannedTasks.map((t, idx) => (
                    <div key={t.temp_id} className="rounded-xl border border-slate-200 dark:border-slate-800 p-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                      <div>
                        <div className="text-sm font-semibold">
                          {idx + 1}. {t.title}
                        </div>
                        <div className="text-xs text-slate-500">
                          Agent: <span className="font-medium">{t.agent_name}</span> · Expected: {t.expected_output}
                        </div>
                      </div>
                      <span className="text-[11px] uppercase font-semibold rounded-full bg-slate-100 dark:bg-slate-800 px-2.5 py-0.5 self-start sm:self-center">
                        Risk: {t.risk_level}
                      </span>
                    </div>
                  ))}
                </div>
                <button
                  onClick={handleAcceptPlan}
                  className="rounded-lg bg-teal-600 hover:bg-teal-700 text-white px-4 py-2 text-sm font-medium"
                >
                  Accept &amp; Save Plan
                </button>
              </div>
            )}
          </section>
        )}

        {/* Search & Active Goals */}
        <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm space-y-4">
          <form onSubmit={handleSearch} className="flex gap-2">
            <input
              value={searchQ}
              onChange={(e) => setSearchQ(e.target.value)}
              placeholder="Search goals, content, leads, memory..."
              className="flex-1 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
            />
            <button type="submit" className="rounded-lg bg-[#1E3A5F] text-white px-4 py-2 text-sm font-medium">Search</button>
          </form>
          {searchRes && (
            <div className="text-xs text-slate-600 dark:text-slate-400">
              Matches — Goals: {searchRes.goals.length} · Leads: {searchRes.leads.length} · Content: {searchRes.content.length}
            </div>
          )}
          {goals.length > 0 && (
            <div className="space-y-2 pt-1">
              <h3 className="text-sm font-bold">Active Goals</h3>
              {goals.map((g) => (
                <Link
                  key={g.id}
                  to={`/app/orbit/goals/${g.id}`}
                  className="flex items-center justify-between rounded-xl border border-slate-200 dark:border-slate-800 p-3 hover:bg-slate-50 dark:hover:bg-slate-800/60"
                >
                  <span className="text-sm font-medium">{g.title}</span>
                  <span className="text-xs text-slate-500 capitalize">{g.status} →</span>
                </Link>
              ))}
            </div>
          )}
        </section>

        {/* Product Ecosystem Grid */}
        <section>
          <h3 className="text-base font-semibold mb-3">Connected Vistaro Products</h3>
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            {PRODUCTS.map((product) => (
              <Link
                key={product.key}
                to={product.route}
                className="group rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm hover:shadow-md transition-shadow"
              >
                <div className="flex items-center justify-between mb-2">
                  <span className="inline-flex items-center gap-2 font-bold text-base">
                    <span
                      className="h-3 w-3 rounded-full"
                      style={{ backgroundColor: product.accentColor }}
                      aria-hidden="true"
                    />
                    {product.name}
                  </span>
                  <span className="text-xs font-medium text-slate-500 group-hover:text-slate-900 dark:group-hover:text-white">
                    Open →
                  </span>
                </div>
                <p className="text-sm text-slate-600 dark:text-slate-400 mb-3">{product.motive}</p>
                <div className="flex flex-wrap gap-1.5">
                  {product.agents.map((agent) => (
                    <span
                      key={agent}
                      className="rounded-md bg-slate-100 dark:bg-slate-800 px-2 py-0.5 text-[11px] font-medium text-slate-700 dark:text-slate-300"
                    >
                      {agent}
                    </span>
                  ))}
                </div>
              </Link>
            ))}
          </div>
        </section>
      </div>
    </Layout>
  );
}
