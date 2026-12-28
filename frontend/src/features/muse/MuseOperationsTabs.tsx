import { useEffect, useState } from "react";
import { SimulatedBadge } from "../../components/Badge";
import { apiFetch } from "../../lib/api";
import { ContentItem, SocialConnection, SocialPlatformStatus } from "./types";

const STATUS_BADGE: Record<string, string> = {
  draft: "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-200",
  in_review: "bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300",
  approved: "bg-teal-100 text-teal-800 dark:bg-teal-950/60 dark:text-teal-300",
  scheduled: "bg-sky-100 text-sky-800 dark:bg-sky-950/60 dark:text-sky-300",
  published: "bg-violet-100 text-violet-800 dark:bg-violet-950/60 dark:text-violet-200",
  failed: "bg-red-100 text-red-700 dark:bg-red-950/60 dark:text-red-300",
  cancelled: "bg-slate-200 text-slate-600 dark:bg-slate-800 dark:text-slate-400",
};

export function ContentBoardTab({
  items,
  canWrite,
  onRefresh,
}: {
  items: ContentItem[];
  canWrite: boolean;
  onRefresh: () => Promise<void>;
}) {
  const [filterStatus, setFilterStatus] = useState("all");
  const [scheduleAt, setScheduleAt] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const filtered = filterStatus === "all" ? items : items.filter((i) => i.status === filterStatus);

  const act = async (fn: () => Promise<unknown>, msg: string) => {
    setError(""); setNotice("");
    try {
      await fn();
      setNotice(msg);
      await onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed");
    }
  };

  return (
    <div className="space-y-4">
      {error && <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</div>}
      {notice && <div className="rounded-lg border border-teal-200 bg-teal-50 p-3 text-sm text-teal-800">{notice}</div>}
      <div className="flex flex-wrap gap-2">
        {["all", "draft", "in_review", "approved", "scheduled", "published", "failed", "cancelled"].map((st) => (
          <button
            key={st}
            type="button"
            onClick={() => setFilterStatus(st)}
            className={`rounded-full px-3 py-1 text-xs font-medium capitalize ${
              filterStatus === st ? "bg-[#8B5CF6] text-white" : "bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700"
            }`}
          >
            {st === "published" ? "Posted" : st.replace("_", " ")}
          </button>
        ))}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {filtered.length === 0 ? (
          <p className="text-sm text-slate-500">No items match this status.</p>
        ) : (
          filtered.map((item) => (
            <div key={item.id} className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-3">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h3 className="font-bold text-sm">{item.title}</h3>
                  <p className="text-xs text-slate-500 capitalize">
                    {item.platform} · {item.language} · v{item.version} · Score: {item.brand_check_score}/100
                    {item.similarity_score !== null && ` · Similarity: ${(item.similarity_score * 100).toFixed(0)}%`}
                  </p>
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  {item.is_simulated && <SimulatedBadge label="Simulated" />}
                  <span className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium capitalize ${STATUS_BADGE[item.status] || STATUS_BADGE.draft}`}>
                    {item.status === "published" ? "Posted" : item.status.replace("_", " ")}
                  </span>
                </div>
              </div>
              {item.forbidden_violations && item.forbidden_violations.length > 0 && (
                <div className="text-xs rounded bg-red-50 text-red-700 px-2 py-1">
                  Forbidden phrase warning: {item.forbidden_violations.join(", ")}
                </div>
              )}
              {item.failure_reason && (
                <div className="text-xs rounded bg-red-50 text-red-700 px-2 py-1">Failure: {item.failure_reason}</div>
              )}
              <p className="text-sm whitespace-pre-wrap">{item.body}</p>
              {item.scheduled_for && <p className="text-[11px] text-sky-700">Scheduled: {new Date(item.scheduled_for).toLocaleString()}</p>}
              {item.external_post_id && <p className="text-[11px] text-slate-500 font-mono">External ID: {item.external_post_id}</p>}

              {canWrite && (
                <div className="flex flex-wrap items-center gap-2 pt-1">
                  {item.status === "draft" && (
                    <button
                      type="button"
                      onClick={() => act(() => apiFetch(`/api/muse/items/${item.id}/submit-review`, { method: "POST" }), "Submitted to Sentinel.")}
                      className="rounded-lg bg-[#8B5CF6] text-white px-3 py-1.5 text-xs font-medium"
                    >
                      Submit for Approval
                    </button>
                  )}
                  {(item.status === "in_review" || item.status === "approved" || item.status === "scheduled") && (
                    <button
                      type="button"
                      onClick={() => act(() => apiFetch(`/api/muse/items/${item.id}/publish`, { method: "POST" }), "Publish dispatched.")}
                      className="rounded-lg border border-violet-300 text-violet-700 px-3 py-1.5 text-xs font-medium"
                    >
                      Publish Now
                    </button>
                  )}
                  {item.status === "approved" && (
                    <div className="flex items-center gap-1">
                      <input
                        type="datetime-local"
                        value={scheduleAt[item.id] || ""}
                        onChange={(e) => setScheduleAt((prev) => ({ ...prev, [item.id]: e.target.value }))}
                        className="rounded border border-slate-300 dark:border-slate-700 px-2 py-1 text-[11px]"
                      />
                      <button
                        type="button"
                        onClick={() => {
                          const iso = scheduleAt[item.id] ? new Date(scheduleAt[item.id]).toISOString() : new Date(Date.now() + 3600 * 1000).toISOString();
                          act(() => apiFetch(`/api/muse/items/${item.id}/schedule`, { method: "POST", body: JSON.stringify({ scheduled_for: iso }) }), "Post scheduled.");
                        }}
                        className="rounded-lg border border-sky-300 text-sky-700 px-2.5 py-1 text-xs font-medium"
                      >
                        Schedule
                      </button>
                    </div>
                  )}
                  {item.status === "failed" && (
                    <button
                      type="button"
                      onClick={() => act(() => apiFetch(`/api/muse/items/${item.id}/retry`, { method: "POST" }), "Retry queued.")}
                      className="rounded-lg bg-red-600 text-white px-3 py-1.5 text-xs font-medium"
                    >
                      Retry
                    </button>
                  )}
                  {item.status !== "published" && item.status !== "cancelled" && (
                    <button
                      type="button"
                      onClick={() => act(() => apiFetch(`/api/muse/items/${item.id}/cancel`, { method: "POST" }), "Item cancelled.")}
                      className="rounded-lg border border-slate-300 text-slate-600 px-2.5 py-1 text-xs"
                    >
                      Cancel
                    </button>
                  )}
                </div>
              )}
            </div>
          ))
        )}
      </div>
    </div>
  );
}

export function CalendarTab({ canWrite }: { canWrite: boolean }) {
  const [timezone, setTimezone] = useState("Asia/Kolkata");
  const [month, setMonth] = useState(() => new Date().toISOString().slice(0, 7));
  const [events, setEvents] = useState<Array<{ id: string; title: string; platform: string; status: string; local_date: string; local_time: string; is_simulated: boolean }>>([]);
  const [notice, setNotice] = useState("");

  const load = async (m = month) => {
    const res = await apiFetch<{ timezone: string; month: string; events: typeof events }>(`/api/muse/calendar?month=${m}`);
    setTimezone(res.timezone);
    setEvents(res.events);
  };

  useEffect(() => {
    load(month);
  }, [month]);

  const handleTzSave = async (nextTz: string) => {
    setTimezone(nextTz);
    await apiFetch("/api/muse/workspace/timezone", { method: "PATCH", body: JSON.stringify({ timezone: nextTz }) });
    setNotice(`Timezone updated to ${nextTz}.`);
    await load(month);
  };

  const [y, m] = month.split("-").map(Number);
  const daysInMonth = new Date(y, m, 0).getDate();
  const byDate: Record<string, typeof events> = {};
  for (const ev of events) {
    byDate[ev.local_date] = [...(byDate[ev.local_date] || []), ev];
  }

  return (
    <div className="space-y-4">
      {notice && <div className="rounded-lg border border-teal-200 bg-teal-50 p-2.5 text-xs text-teal-800">{notice}</div>}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
        <input type="month" value={month} onChange={(e) => setMonth(e.target.value)} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-1.5 text-sm" />
        <div className="flex items-center gap-2 text-xs">
          <span className="text-slate-500">Workspace Timezone:</span>
          <select disabled={!canWrite} value={timezone} onChange={(e) => handleTzSave(e.target.value)} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-2.5 py-1 text-xs">
            <option value="Asia/Kolkata">Asia/Kolkata (IST)</option>
            <option value="UTC">UTC</option>
            <option value="America/New_York">America/New_York</option>
            <option value="Europe/London">Europe/London</option>
            <option value="Asia/Singapore">Asia/Singapore</option>
          </select>
        </div>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-4 md:grid-cols-7 gap-2">
        {Array.from({ length: daysInMonth }, (_, idx) => {
          const day = String(idx + 1).padStart(2, "0");
          const key = `${month}-${day}`;
          const dayEvents = byDate[key] || [];
          return (
            <div key={key} className="min-h-[84px] rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-2 space-y-1">
              <div className="text-[11px] font-semibold text-slate-500">{day}</div>
              {dayEvents.map((ev) => (
                <div key={ev.id} className="rounded bg-violet-50 dark:bg-violet-950/50 text-violet-900 dark:text-violet-200 px-1.5 py-1 text-[10px]">
                  <div className="font-semibold truncate">{ev.title}</div>
                  <div className="opacity-75">{ev.local_time} · {ev.platform}</div>
                </div>
              ))}
            </div>
          );
        })}
      </div>
    </div>
  );
}

export function ConnectionsTab({ canWrite }: { canWrite: boolean }) {
  const [platforms, setPlatforms] = useState<SocialPlatformStatus[]>([]);
  const [connections, setConnections] = useState<SocialConnection[]>([]);
  const [demoName, setDemoName] = useState("Demo Brand Account");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const load = async () => {
    const [p, c] = await Promise.all([
      apiFetch<SocialPlatformStatus[]>("/api/muse/connections/platforms"),
      apiFetch<SocialConnection[]>("/api/muse/connections"),
    ]);
    setPlatforms(p);
    setConnections(c);
  };

  useEffect(() => {
    load();
  }, []);

  const handleDemoConnect = async (platform: "linkedin" | "x", accountType: "personal" | "organization" = "personal") => {
    setError(""); setNotice("");
    try {
      await apiFetch("/api/muse/connections/demo-connect", {
        method: "POST",
        body: JSON.stringify({ platform, account_type: accountType, account_name: demoName }),
      });
      setNotice(`Connected simulated ${platform} account (AES-256-GCM encrypted token stored).`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Connect failed");
    }
  };

  const handleOAuthStart = async (platform: "linkedin" | "x") => {
    setError("");
    try {
      const res = await apiFetch<{ authorize_url: string }>("/api/muse/connections/oauth/start", {
        method: "POST",
        body: JSON.stringify({ platform, account_type: "personal" }),
      });
      window.location.href = res.authorize_url;
    } catch (err) {
      setError(err instanceof Error ? err.message : "OAuth start failed");
    }
  };

  const handleDisconnect = async (id: string) => {
    await apiFetch(`/api/muse/connections/${id}`, { method: "DELETE" });
    await load();
  };

  return (
    <div className="space-y-6">
      {error && <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</div>}
      {notice && <div className="rounded-lg border border-teal-200 bg-teal-50 p-3 text-sm text-teal-800">{notice}</div>}

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {platforms.map((p) => (
          <div key={p.platform} className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-3">
            <div className="flex items-center justify-between">
              <div className="font-bold capitalize">{p.platform === "x" ? "X (Twitter)" : p.platform}</div>
              <span className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${
                p.mode === "live"
                  ? "bg-teal-100 text-teal-800"
                  : p.mode === "demo_simulated"
                  ? "bg-amber-100 text-amber-800"
                  : "bg-slate-200 text-slate-700"
              }`}>
                {p.mode === "live" ? "Ready" : p.mode === "demo_simulated" ? "Setup required (Demo active)" : p.mode === "not_available_yet" ? "Not available yet" : "Setup required"}
              </span>
            </div>
            <div className="text-[11px] text-slate-500">Scopes: {p.scopes.join(", ")}</div>
            {p.missing_env.length > 0 && (
              <div className="text-[11px] text-slate-500 font-mono">Missing: {p.missing_env.join(", ")}</div>
            )}
            {canWrite && p.mode === "live" && (p.platform === "linkedin" || p.platform === "x") && (
              <button type="button" onClick={() => handleOAuthStart(p.platform as "linkedin" | "x")} className="rounded-lg bg-[#8B5CF6] text-white px-3 py-1.5 text-xs font-medium">
                Connect with OAuth
              </button>
            )}
            {canWrite && p.mode === "demo_simulated" && (p.platform === "linkedin" || p.platform === "x") && (
              <div className="space-y-2">
                <input value={demoName} onChange={(e) => setDemoName(e.target.value)} className="w-full rounded border border-slate-300 dark:border-slate-700 px-2 py-1 text-xs" />
                <button type="button" onClick={() => handleDemoConnect(p.platform as "linkedin" | "x")} className="rounded-lg border border-violet-300 text-violet-700 px-3 py-1.5 text-xs font-medium">
                  Connect Simulated Account
                </button>
              </div>
            )}
          </div>
        ))}
      </div>

      <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-3">
        <h3 className="font-bold text-sm">Connected Accounts (AES-256-GCM Encrypted Tokens)</h3>
        {connections.length === 0 ? (
          <p className="text-xs text-slate-500">No social accounts connected yet.</p>
        ) : (
          <div className="space-y-2">
            {connections.map((c) => (
              <div key={c.id} className="flex items-center justify-between gap-2 rounded-lg border border-slate-100 dark:border-slate-800 p-3 text-sm">
                <div>
                  <div className="font-semibold flex items-center gap-2">
                    {c.account_name}
                    {c.is_simulated && <SimulatedBadge label="Simulated" />}
                  </div>
                  <div className="text-xs text-slate-500 capitalize">
                    {c.platform} ({c.account_type}) · Status: {c.status.replace("_", " ")}
                  </div>
                </div>
                {canWrite && (
                  <button type="button" onClick={() => handleDisconnect(c.id)} className="rounded-lg border border-red-200 text-red-700 px-3 py-1 text-xs font-medium">
                    Disconnect
                  </button>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
