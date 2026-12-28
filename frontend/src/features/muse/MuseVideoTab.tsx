import React, { useEffect, useState } from "react";
import { SimulatedBadge } from "../../components/Badge";
import { apiFetch } from "../../lib/api";

interface Beat {
  index: number;
  role: string;
  narration: string;
  broll_keywords: string[];
  duration_ms: number;
}

interface VideoProject {
  id: string;
  title: string;
  topic: string;
  format_type: string;
  language: string;
  blueprint_source: string | null;
  current_stage: string;
  stage_status: Record<string, string>;
  revision: number;
  beats: Beat[];
  caption: string;
  hashtags: string[];
  audio_url: string | null;
  audio_duration_seconds: number | null;
  word_timings_count: number;
  render_url: string | null;
  render_status: string;
  render_error: string | null;
  content_item_id: string | null;
  engine_mode: string;
  is_simulated: boolean;
}

interface VideoClip {
  id: string;
  prompt: string;
  model_key: string;
  duration_seconds: number;
  status: string;
  video_url: string | null;
  points_cost: number;
  error_message: string | null;
  is_simulated: boolean;
}

interface EngineHealth {
  status: string;
  mode: string;
  version?: string;
  note?: string;
}

const STAGES = ["script", "audio", "scene", "reel", "distribution"] as const;

export function VideoTab({
  canWrite,
  onDistributed,
}: {
  canWrite: boolean;
  onDistributed: () => Promise<void>;
}) {
  const [health, setHealth] = useState<EngineHealth | null>(null);
  const [projects, setProjects] = useState<VideoProject[]>([]);
  const [clips, setClips] = useState<VideoClip[]>([]);
  const [falConfigured, setFalConfigured] = useState(false);

  const [title, setTitle] = useState("");
  const [topic, setTopic] = useState("");
  const [formatType, setFormatType] = useState<"short" | "long">("short");
  const [language, setLanguage] = useState<"en" | "hi" | "hinglish">("en");

  const [clipPrompt, setClipPrompt] = useState("");
  const [clipModel, setClipModel] = useState<"wan" | "kling">("wan");
  const [clipDuration, setClipDuration] = useState(5);

  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const load = async () => {
    try {
      const [h, p, c] = await Promise.all([
        apiFetch<EngineHealth>("/api/muse/video/engine/health"),
        apiFetch<VideoProject[]>("/api/muse/video/projects"),
        apiFetch<{ configured: boolean; clips: VideoClip[] }>("/api/muse/video/clips"),
      ]);
      setHealth(h);
      setProjects(p);
      setFalConfigured(c.configured);
      setClips(c.clips);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load Video workspace");
    }
  };

  useEffect(() => {
    load();
  }, []);

  const act = async (fn: () => Promise<unknown>, msg: string) => {
    setError("");
    setNotice("");
    try {
      await fn();
      setNotice(msg);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed");
    }
  };

  const handleCreateProject = async (e: React.FormEvent) => {
    e.preventDefault();
    await act(async () => {
      await apiFetch("/api/muse/video/projects", {
        method: "POST",
        body: JSON.stringify({ title, topic, format_type: formatType, language }),
      });
      setTitle("");
      setTopic("");
    }, "Attention Wizard project created at Stage 1 (Script).");
  };

  const handleCloneReel = async () => {
    if (!topic.trim()) {
      setError("Enter a topic above to rewrite the Clarity blueprint narration in your brand voice.");
      return;
    }
    await act(
      () =>
        apiFetch("/api/muse/video/clone-reel", {
          method: "POST",
          body: JSON.stringify({
            title: title || `Cloned Reel: ${topic.slice(0, 40)}`,
            topic,
            blueprint_id: "clarity-sample-blueprint-01",
            blueprint_beats: [{ role: "Hook" }, { role: "Tension" }, { role: "Payoff" }, { role: "CTA" }],
            language,
          }),
        }),
      "Created Clone-a-Reel project (reuses beat structure only, fresh narration)."
    );
  };

  const handleCreateClip = async (e: React.FormEvent) => {
    e.preventDefault();
    await act(async () => {
      await apiFetch("/api/muse/video/clips", {
        method: "POST",
        body: JSON.stringify({ prompt: clipPrompt, model_key: clipModel, duration_seconds: clipDuration }),
      });
      setClipPrompt("");
    }, "AI Video clip job submitted (Points held, committed on completion or refunded on failure).");
  };

  return (
    <div className="space-y-6">
      {error && <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</div>}
      {notice && <div className="rounded-lg border border-teal-200 bg-teal-50 p-3 text-sm text-teal-800">{notice}</div>}

      {health && (
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 px-4 py-3 flex flex-wrap items-center justify-between gap-2 text-xs">
          <div>
            <span className="font-semibold">Render Engine:</span>{" "}
            <span className="uppercase">{health.mode}</span> · {health.status} ({health.version || "v1"})
            {health.note && <span className="text-slate-500 ml-2">{health.note}</span>}
          </div>
          {health.mode === "mock" && <SimulatedBadge label="Simulated" />}
        </div>
      )}

      {canWrite && (
        <form onSubmit={handleCreateProject} className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-3">
          <h2 className="text-base font-bold">Attention Wizard — Topic to Full Reel (5 Approval-Gated Stages)</h2>
          <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
            <input required value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Reel title" className="sm:col-span-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <select value={formatType} onChange={(e) => setFormatType(e.target.value as "short" | "long")} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
              <option value="short">Short Reel (4 beats)</option>
              <option value="long">Long Form (6 beats)</option>
            </select>
            <select value={language} onChange={(e) => setLanguage(e.target.value as "en" | "hi" | "hinglish")} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
              <option value="en">English</option>
              <option value="hi">Hindi</option>
              <option value="hinglish">Hinglish</option>
            </select>
          </div>
          <input required value={topic} onChange={(e) => setTopic(e.target.value)} placeholder="Topic or angle (e.g. 3 common mistakes in Class 10 Physics)" className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          <div className="flex flex-wrap gap-2">
            <button type="submit" className="rounded-lg bg-[#8B5CF6] text-white px-4 py-2 text-sm font-medium">Start Attention Wizard</button>
            <button type="button" onClick={handleCloneReel} className="rounded-lg border border-violet-300 text-violet-700 dark:border-violet-700 dark:text-violet-300 px-4 py-2 text-sm font-medium">
              Clone a Reel Blueprint (Beats Only)
            </button>
          </div>
        </form>
      )}

      <div className="space-y-4">
        {projects.map((p) => (
          <div key={p.id} className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-3">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <h3 className="font-bold text-sm flex items-center gap-2">
                  {p.title}
                  {p.blueprint_source && (
                    <span className="text-[10px] rounded bg-sky-100 text-sky-800 px-1.5 py-0.5">Cloned Beat Structure</span>
                  )}
                </h3>
                <p className="text-xs text-slate-500 capitalize">
                  {p.format_type} · {p.language} · Stage: {p.current_stage} · v{p.revision}
                </p>
              </div>
              {p.is_simulated && <SimulatedBadge label="Simulated" />}
            </div>

            <div className="flex flex-wrap gap-1.5">
              {STAGES.map((stage) => {
                const st = p.stage_status[stage] || "pending";
                const cls =
                  st === "approved"
                    ? "bg-teal-100 text-teal-800"
                    : st === "in_review"
                    ? "bg-amber-100 text-amber-800"
                    : "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300";
                return (
                  <span key={stage} className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium capitalize ${cls}`}>
                    {stage}: {st.replace("_", " ")}
                  </span>
                );
              })}
            </div>

            <div className="space-y-1.5 rounded-xl bg-slate-50 dark:bg-slate-950 p-3 text-xs">
              {p.beats.map((b) => (
                <div key={b.index} className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-1">
                  <div>
                    <span className="font-semibold">{b.role}:</span> {b.narration}
                  </div>
                  <span className="text-slate-500 shrink-0">B-roll: {(b.broll_keywords || []).join(", ")}</span>
                </div>
              ))}
            </div>

            {p.audio_url && (
              <div className="text-xs text-slate-600 dark:text-slate-300">
                Audio: {p.audio_duration_seconds}s · {p.word_timings_count} word timings
              </div>
            )}
            {p.render_url && (
              <div className="text-xs text-violet-700 dark:text-violet-300 font-mono truncate">Render asset: {p.render_url}</div>
            )}
            {p.render_error && <div className="text-xs text-red-600">Render error: {p.render_error}</div>}

            {canWrite && (
              <div className="flex flex-wrap gap-2 pt-1">
                {p.stage_status.script !== "approved" && (
                  <button
                    type="button"
                    onClick={() => act(() => apiFetch(`/api/muse/video/projects/${p.id}/script/approve`, { method: "POST" }), "Script approved.")}
                    className="rounded-lg bg-[#8B5CF6] text-white px-3 py-1.5 text-xs font-medium"
                  >
                    Approve Script
                  </button>
                )}
                {p.stage_status.script === "approved" && p.stage_status.audio !== "approved" && (
                  <>
                    <button
                      type="button"
                      onClick={() => act(() => apiFetch(`/api/muse/video/projects/${p.id}/audio/generate`, { method: "POST" }), "Audio generated (10 pts).")}
                      className="rounded-lg border border-violet-300 text-violet-700 px-3 py-1.5 text-xs font-medium"
                    >
                      {p.audio_url ? "Regenerate Audio (10 pts)" : "Generate Audio (10 pts)"}
                    </button>
                    {p.audio_url && (
                      <button
                        type="button"
                        onClick={() => act(() => apiFetch(`/api/muse/video/projects/${p.id}/audio/approve`, { method: "POST" }), "Audio approved.")}
                        className="rounded-lg bg-[#8B5CF6] text-white px-3 py-1.5 text-xs font-medium"
                      >
                        Approve Audio
                      </button>
                    )}
                  </>
                )}
                {p.stage_status.audio === "approved" && p.stage_status.scene !== "approved" && (
                  <button
                    type="button"
                    onClick={() => act(() => apiFetch(`/api/muse/video/projects/${p.id}/scene/approve`, { method: "POST" }), "Scene plan approved.")}
                    className="rounded-lg bg-[#8B5CF6] text-white px-3 py-1.5 text-xs font-medium"
                  >
                    Approve Scenes
                  </button>
                )}
                {p.stage_status.scene === "approved" && p.stage_status.reel !== "approved" && (
                  <>
                    <button
                      type="button"
                      onClick={() => act(() => apiFetch(`/api/muse/video/projects/${p.id}/reel/render`, { method: "POST" }), "Reel rendered (40 pts).")}
                      className="rounded-lg border border-violet-300 text-violet-700 px-3 py-1.5 text-xs font-medium"
                    >
                      {p.render_url ? "Re-render Reel (40 pts)" : "Render Reel (40 pts)"}
                    </button>
                    {p.render_status === "completed" && (
                      <button
                        type="button"
                        onClick={() => act(() => apiFetch(`/api/muse/video/projects/${p.id}/reel/approve`, { method: "POST" }), "Reel approved.")}
                        className="rounded-lg bg-[#8B5CF6] text-white px-3 py-1.5 text-xs font-medium"
                      >
                        Approve Reel
                      </button>
                    )}
                  </>
                )}
                {p.stage_status.reel === "approved" && !p.content_item_id && (
                  <button
                    type="button"
                    onClick={() =>
                      act(async () => {
                        await apiFetch(`/api/muse/video/projects/${p.id}/distribute`, { method: "POST" });
                        await onDistributed();
                      }, "Logged reel draft to Content Board.")
                    }
                    className="rounded-lg bg-teal-600 text-white px-3 py-1.5 text-xs font-medium"
                  >
                    Send to Content Board
                  </button>
                )}
              </div>
            )}
          </div>
        ))}
      </div>

      <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-bold">AI Video — Prompt to Clip (fal.ai Wan / Kling)</h2>
          <span className="text-[11px] rounded-full bg-amber-100 text-amber-800 px-2.5 py-0.5 font-medium">
            {falConfigured ? "Live fal.ai configured" : "Setup required (FAL_API_KEY) — Simulated in demo"}
          </span>
        </div>
        {canWrite && (
          <form onSubmit={handleCreateClip} className="grid grid-cols-1 sm:grid-cols-4 gap-3">
            <input required value={clipPrompt} onChange={(e) => setClipPrompt(e.target.value)} placeholder="Describe the video clip..." className="sm:col-span-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <div className="flex gap-2">
              <select value={clipModel} onChange={(e) => setClipModel(e.target.value as "wan" | "kling")} className="flex-1 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-2 py-2 text-xs">
                <option value="wan">Wan 2.1</option>
                <option value="kling">Kling 1.6</option>
              </select>
              <select value={clipDuration} onChange={(e) => setClipDuration(Number(e.target.value))} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-2 py-2 text-xs">
                <option value={5}>5s (30 pts)</option>
                <option value={10}>10s (55 pts)</option>
              </select>
            </div>
            <button type="submit" className="rounded-lg bg-[#8B5CF6] text-white px-4 py-2 text-sm font-medium">Generate Clip</button>
          </form>
        )}
        <div className="space-y-2">
          {clips.map((c) => (
            <div key={c.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-100 dark:border-slate-800 p-3 text-xs">
              <div>
                <div className="font-semibold flex items-center gap-2">
                  {c.prompt}
                  {c.is_simulated && <SimulatedBadge label="Simulated" />}
                </div>
                <div className="text-slate-500 capitalize">{c.model_key} · {c.duration_seconds}s · {c.points_cost} pts · Status: {c.status}</div>
                {c.video_url && <div className="font-mono text-violet-700 dark:text-violet-300">{c.video_url}</div>}
              </div>
              {canWrite && c.status !== "completed" && (
                <button type="button" onClick={() => act(() => apiFetch(`/api/muse/video/clips/${c.id}/poll`, { method: "POST" }), "Polled clip status.")} className="rounded border border-slate-300 px-2.5 py-1 text-xs">
                  Poll Status
                </button>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
