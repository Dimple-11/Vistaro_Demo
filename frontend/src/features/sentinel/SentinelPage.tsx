import React, { useEffect, useState } from "react";
import { Layout } from "../../components/Layout";
import { SimulatedBadge } from "../../components/Badge";
import { getProduct } from "../../config/products";
import { apiFetch } from "../../lib/api";
import { useAuth } from "../../lib/auth";

type Tab = "approvals" | "policies" | "audit" | "agents" | "usage";

interface Approval {
  id: string;
  agent_name: string;
  tool_name: string;
  channel: string;
  recipient: string | null;
  risk_level: string;
  status: string;
  payload: Record<string, unknown>;
  created_at: string;
}

interface Policy {
  id: string;
  name: string;
  agent_name: string;
  tool_name: string;
  action: "allow" | "block" | "approve";
  risk_level: "low" | "medium" | "high";
  is_active: boolean;
}

interface AuditEvent {
  id: string;
  actor_type: string;
  actor_id: string;
  event_type: string;
  resource_type: string;
  resource_id: string | null;
  details: Record<string, unknown>;
  created_at: string;
}

interface AgentInfo {
  id: string;
  agent_name: string;
  product_key: string;
  motive: string;
  allowed_tools: string[];
  is_enabled: boolean;
}

interface UsageSummary {
  total_calls: number;
  total_tokens: number;
  total_cost_usd: number;
  simulated_calls: number;
  records: Array<{
    id: string;
    provider: string;
    model: string;
    operation: string;
    total_tokens: number;
    cost_usd: number;
    is_simulated: boolean;
    created_at: string;
  }>;
}

export function SentinelPage() {
  const sentinel = getProduct("sentinel");
  const { currentWorkspace, refreshSessionData } = useAuth();
  const [tab, setTab] = useState<Tab>("approvals");
  const [error, setError] = useState("");

  const [approvals, setApprovals] = useState<Approval[]>([]);
  const [policies, setPolicies] = useState<Policy[]>([]);
  const [auditEvents, setAuditEvents] = useState<AuditEvent[]>([]);
  const [auditSearch, setAuditSearch] = useState("");
  const [agents, setAgents] = useState<AgentInfo[]>([]);
  const [usage, setUsage] = useState<UsageSummary | null>(null);

  const [newPolicyName, setNewPolicyName] = useState("");
  const [newPolicyTool, setNewPolicyTool] = useState("publish_content");
  const [newPolicyAction, setNewPolicyAction] = useState<Policy["action"]>("approve");

  const isOwner = currentWorkspace?.role === "owner";
  const canDecide = isOwner || currentWorkspace?.role === "approver";

  const loadTab = async (activeTab: Tab) => {
    setError("");
    try {
      if (activeTab === "approvals") {
        setApprovals(await apiFetch<Approval[]>("/api/sentinel/approvals"));
      } else if (activeTab === "policies") {
        setPolicies(await apiFetch<Policy[]>("/api/sentinel/policies"));
      } else if (activeTab === "audit") {
        const qs = auditSearch ? `?q=${encodeURIComponent(auditSearch)}` : "";
        setAuditEvents(await apiFetch<AuditEvent[]>(`/api/sentinel/audit${qs}`));
      } else if (activeTab === "agents") {
        setAgents(await apiFetch<AgentInfo[]>("/api/sentinel/agents"));
      } else if (activeTab === "usage") {
        setUsage(await apiFetch<UsageSummary>("/api/sentinel/usage"));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load Sentinel data");
    }
  };

  useEffect(() => {
    loadTab(tab);
  }, [tab, currentWorkspace?.id]);

  const handleDecision = async (id: string, decision: "approved" | "rejected") => {
    try {
      await apiFetch(`/api/sentinel/approvals/${id}/decide`, {
        method: "POST",
        body: JSON.stringify({ decision }),
      });
      await loadTab("approvals");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to record decision");
    }
  };

  const handleCreatePolicy = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiFetch("/api/sentinel/policies", {
        method: "POST",
        body: JSON.stringify({
          name: newPolicyName,
          agent_name: "*",
          tool_name: newPolicyTool,
          action: newPolicyAction,
          risk_level: newPolicyAction === "block" ? "high" : "medium",
        }),
      });
      setNewPolicyName("");
      await loadTab("policies");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create policy");
    }
  };

  const handleKillSwitch = async () => {
    try {
      await apiFetch("/api/sentinel/kill-switch", {
        method: "POST",
        body: JSON.stringify({ active: !currentWorkspace?.kill_switch_active }),
      });
      await refreshSessionData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to toggle kill switch");
    }
  };

  const tabs: Array<{ key: Tab; label: string }> = [
    { key: "approvals", label: "Approval Inbox" },
    { key: "policies", label: "Policies & Kill Switch" },
    { key: "audit", label: "Audit Log" },
    { key: "agents", label: "Agent Registry" },
    { key: "usage", label: "Usage & Cost" },
  ];

  return (
    <Layout title={sentinel.name} motive={sentinel.motive} accentColor={sentinel.accentColor}>
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap gap-2" role="tablist" aria-label="Sentinel sections">
            {tabs.map((t) => (
              <button
                key={t.key}
                role="tab"
                aria-selected={tab === t.key}
                onClick={() => setTab(t.key)}
                className={`rounded-lg px-3.5 py-2 text-sm font-medium transition-colors ${
                  tab === t.key
                    ? "bg-[#1E3A5F] text-white"
                    : "bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 hover:bg-slate-100 dark:hover:bg-slate-800"
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>

          {isOwner && (
            <button
              type="button"
              onClick={handleKillSwitch}
              className={`rounded-lg px-3.5 py-2 text-xs font-semibold ${
                currentWorkspace?.kill_switch_active
                  ? "bg-red-600 text-white hover:bg-red-700"
                  : "border border-red-300 text-red-700 dark:border-red-800 dark:text-red-300 hover:bg-red-50 dark:hover:bg-red-950/40"
              }`}
            >
              {currentWorkspace?.kill_switch_active ? "Kill Switch: ACTIVE (Resume)" : "Activate Kill Switch"}
            </button>
          )}
        </div>

        {error && (
          <div role="alert" className="rounded-lg border border-red-200 bg-red-50 dark:border-red-800 dark:bg-red-950/50 p-3 text-sm text-red-700 dark:text-red-300">
            {error}
          </div>
        )}

        {tab === "approvals" && (
          <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm">
            <h2 className="text-base font-bold mb-3">Approval Inbox</h2>
            {approvals.length === 0 ? (
              <p className="text-sm text-slate-500">No pending or past approvals yet. Public agent actions will appear here for human sign-off.</p>
            ) : (
              <div className="space-y-3">
                {approvals.map((a) => (
                  <div key={a.id} className="rounded-xl border border-slate-200 dark:border-slate-800 p-4 flex flex-col sm:flex-row sm:items-start justify-between gap-3">
                    <div className="space-y-1 min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-semibold text-sm">{a.tool_name}</span>
                        <span className="text-xs rounded-full bg-slate-100 dark:bg-slate-800 px-2 py-0.5">{a.agent_name}</span>
                        <span className="text-xs rounded-full bg-amber-100 dark:bg-amber-900/50 text-amber-800 dark:text-amber-200 px-2 py-0.5 uppercase">{a.risk_level}</span>
                        <span className="text-xs font-medium capitalize text-slate-600 dark:text-slate-400">Status: {a.status}</span>
                      </div>
                      <p className="text-xs text-slate-500">
                        Channel: {a.channel} {a.recipient ? `· Recipient: ${a.recipient}` : ""}
                      </p>
                      <pre className="mt-2 rounded-lg bg-slate-50 dark:bg-slate-800/70 p-2.5 text-xs overflow-x-auto">
                        {JSON.stringify(a.payload, null, 2)}
                      </pre>
                    </div>
                    {canDecide && a.status === "pending" && (
                      <div className="flex gap-2 shrink-0">
                        <button
                          onClick={() => handleDecision(a.id, "approved")}
                          className="rounded-lg bg-teal-600 hover:bg-teal-700 text-white px-3 py-1.5 text-xs font-medium"
                        >
                          Approve
                        </button>
                        <button
                          onClick={() => handleDecision(a.id, "rejected")}
                          className="rounded-lg border border-red-300 text-red-700 dark:border-red-800 dark:text-red-300 px-3 py-1.5 text-xs font-medium hover:bg-red-50 dark:hover:bg-red-950/40"
                        >
                          Reject
                        </button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {tab === "policies" && (
          <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm space-y-4">
            <h2 className="text-base font-bold">Policies</h2>
            <p className="text-xs text-slate-500">
              Publishing and customer messaging always require human approval and cannot be bypassed.
            </p>
            {isOwner && (
              <form onSubmit={handleCreatePolicy} className="grid grid-cols-1 sm:grid-cols-4 gap-3">
                <input
                  required
                  minLength={2}
                  value={newPolicyName}
                  onChange={(e) => setNewPolicyName(e.target.value)}
                  placeholder="Policy name"
                  className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
                />
                <input
                  required
                  value={newPolicyTool}
                  onChange={(e) => setNewPolicyTool(e.target.value)}
                  placeholder="Tool name (or *)"
                  className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
                />
                <select
                  value={newPolicyAction}
                  onChange={(e) => setNewPolicyAction(e.target.value as Policy["action"])}
                  className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
                >
                  <option value="approve">Require approval</option>
                  <option value="block">Block</option>
                  <option value="allow">Allow (internal only)</option>
                </select>
                <button type="submit" className="rounded-lg bg-[#1E3A5F] text-white px-4 py-2 text-sm font-medium">
                  Add policy
                </button>
              </form>
            )}
            <div className="divide-y divide-slate-100 dark:divide-slate-800">
              {policies.length === 0 ? (
                <p className="text-sm text-slate-500 py-2">No custom policies yet. Default safety rules remain active.</p>
              ) : (
                policies.map((p) => (
                  <div key={p.id} className="py-2.5 flex items-center justify-between text-sm">
                    <div>
                      <span className="font-medium">{p.name}</span>{" "}
                      <span className="text-xs text-slate-500">({p.agent_name} → {p.tool_name})</span>
                    </div>
                    <span className="rounded-full bg-slate-100 dark:bg-slate-800 px-2.5 py-0.5 text-xs font-medium capitalize">
                      {p.action}
                    </span>
                  </div>
                ))
              )}
            </div>
          </div>
        )}

        {tab === "audit" && (
          <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <h2 className="text-base font-bold">Immutable Audit Log</h2>
              <div className="flex gap-2">
                <input
                  value={auditSearch}
                  onChange={(e) => setAuditSearch(e.target.value)}
                  placeholder="Search event, actor, resource..."
                  className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-1.5 text-sm"
                />
                <button
                  onClick={() => loadTab("audit")}
                  className="rounded-lg bg-[#1E3A5F] text-white px-3 py-1.5 text-xs font-medium"
                >
                  Search
                </button>
              </div>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="border-b border-slate-200 dark:border-slate-800 uppercase text-slate-500">
                  <tr>
                    <th className="py-2 pr-3">Event</th>
                    <th className="py-2 pr-3">Actor</th>
                    <th className="py-2 pr-3">Resource</th>
                    <th className="py-2">Time</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {auditEvents.map((e) => (
                    <tr key={e.id}>
                      <td className="py-2 pr-3 font-medium">{e.event_type}</td>
                      <td className="py-2 pr-3">{e.actor_type}: {e.actor_id}</td>
                      <td className="py-2 pr-3">{e.resource_type}</td>
                      <td className="py-2 text-slate-500">{new Date(e.created_at).toLocaleString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {tab === "agents" && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {agents.map((ag) => (
              <div key={ag.id} className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-sm">
                <div className="font-bold text-sm">{ag.agent_name}</div>
                <p className="text-xs text-slate-600 dark:text-slate-400 mt-1">{ag.motive}</p>
                <div className="mt-3 flex flex-wrap gap-1.5">
                  {ag.allowed_tools.map((tool) => (
                    <span key={tool} className="rounded bg-slate-100 dark:bg-slate-800 px-2 py-0.5 text-[11px] font-mono">
                      {tool}
                    </span>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}

        {tab === "usage" && usage && (
          <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-bold">LLM &amp; Embedding Usage</h2>
              {usage.simulated_calls > 0 && <SimulatedBadge label="Simulated" />}
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div className="rounded-xl bg-slate-50 dark:bg-slate-800 p-3">
                <div className="text-xs text-slate-500">Total calls</div>
                <div className="text-xl font-bold">{usage.total_calls}</div>
              </div>
              <div className="rounded-xl bg-slate-50 dark:bg-slate-800 p-3">
                <div className="text-xs text-slate-500">Total tokens</div>
                <div className="text-xl font-bold">{usage.total_tokens}</div>
              </div>
              <div className="rounded-xl bg-slate-50 dark:bg-slate-800 p-3">
                <div className="text-xs text-slate-500">Estimated cost</div>
                <div className="text-xl font-bold">${usage.total_cost_usd.toFixed(4)}</div>
              </div>
            </div>
          </div>
        )}
      </div>
    </Layout>
  );
}
