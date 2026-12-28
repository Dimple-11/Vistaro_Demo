import React, { useEffect, useState } from "react";
import { SimulatedBadge } from "../../components/Badge";
import { apiFetch } from "../../lib/api";
import { AutopilotConfig, CampaignSummary, SubBrand } from "./types";

interface StockResult {
  provider: string;
  url: string;
  thumbnail_url: string;
  title: string;
  license_name: string;
  attribution_text: string;
  is_simulated: boolean;
}

export function StudioTab({
  brands,
  canWrite,
  onCreated,
}: {
  brands: SubBrand[];
  canWrite: boolean;
  onCreated: () => Promise<void>;
}) {
  const [title, setTitle] = useState("");
  const [brief, setBrief] = useState("");
  const [sourceUrl, setSourceUrl] = useState("");
  const [language, setLanguage] = useState<"en" | "hi" | "hinglish">("en");
  const [platform, setPlatform] = useState("linkedin");
  const [contentType, setContentType] = useState("post");
  const [subBrandId, setSubBrandId] = useState("");
  const [batchIdeas, setBatchIdeas] = useState("");
  const [cloneText, setCloneText] = useState("");
  const [cloneUrl, setCloneUrl] = useState("");
  const [cloneTopic, setCloneTopic] = useState("");
  const [cloneResult, setCloneResult] = useState<string>("");
  const [imgQuery, setImgQuery] = useState("");
  const [stockResults, setStockResults] = useState<StockResult[]>([]);
  const [imgPrompt, setImgPrompt] = useState("");
  const [imgModel, setImgModel] = useState("flux");
  const [genImage, setGenImage] = useState<{ url: string; attribution_text: string; points_cost: number; is_simulated: boolean } | null>(null);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(""); setNotice("");
    try {
      await apiFetch("/api/muse/generate", {
        method: "POST",
        body: JSON.stringify({
          title,
          brief,
          language,
          content_type: contentType,
          platform,
          source_url: sourceUrl || undefined,
          sub_brand_id: subBrandId || undefined,
        }),
      });
      setTitle(""); setBrief(""); setSourceUrl("");
      setNotice("Draft created and validated against brand voice.");
      await onCreated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Generation failed");
    }
  };

  const handleBatch = async () => {
    setError(""); setNotice("");
    const ideas = batchIdeas.split("\n").map((s) => s.trim()).filter(Boolean);
    if (ideas.length === 0) return;
    try {
      const rows = await apiFetch<unknown[]>("/api/muse/generate/batch", {
        method: "POST",
        body: JSON.stringify({ ideas, platform, language, content_type: contentType, sub_brand_id: subBrandId || undefined }),
      });
      setBatchIdeas("");
      setNotice(`Created ${rows.length} draft(s) in Content Board.`);
      await onCreated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Batch generation failed");
    }
  };

  const handlePack = async () => {
    if (!brief.trim()) {
      setError("Enter a brief above to generate a multi-channel content pack.");
      return;
    }
    setError(""); setNotice("");
    try {
      const rows = await apiFetch<unknown[]>("/api/muse/generate/pack", {
        method: "POST",
        body: JSON.stringify({ brief, language, sub_brand_id: subBrandId || undefined }),
      });
      setNotice(`Created ${rows.length}-piece multi-channel content pack in Content Board.`);
      await onCreated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Pack generation failed");
    }
  };

  const handleClone = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(""); setCloneResult("");
    try {
      const res = await apiFetch<{ similarity_score: number; is_original: boolean; item: { body: string } }>("/api/muse/studio/clone", {
        method: "POST",
        body: JSON.stringify({
          reference_url: cloneUrl || undefined,
          reference_text: cloneText,
          topic_override: cloneTopic,
          platform,
          language,
          sub_brand_id: subBrandId || undefined,
        }),
      });
      setCloneResult(`Saved to Content Board · Similarity: ${(res.similarity_score * 100).toFixed(0)}% (${res.is_original ? "Original ✓" : "Too similar — review"})`);
      await onCreated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Clone failed");
    }
  };

  const handleStockSearch = async () => {
    if (!imgQuery.trim()) return;
    setError("");
    try {
      const res = await apiFetch<{ results: StockResult[] }>(`/api/muse/images/search?q=${encodeURIComponent(imgQuery)}`);
      setStockResults(res.results);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Image search failed");
    }
  };

  const handleAiImage = async () => {
    if (!imgPrompt.trim()) return;
    setError("");
    try {
      const res = await apiFetch<{ url: string; attribution_text: string; points_cost: number; is_simulated: boolean }>("/api/muse/images/generate", {
        method: "POST",
        body: JSON.stringify({ prompt: imgPrompt, model_key: imgModel }),
      });
      setGenImage(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "AI image failed");
    }
  };

  return (
    <div className="space-y-6">
      {error && <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</div>}
      {notice && <div className="rounded-lg border border-teal-200 bg-teal-50 p-3 text-sm text-teal-800">{notice}</div>}

      {canWrite && (
        <form onSubmit={handleGenerate} className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-3">
          <h2 className="text-base font-bold">Generate Post / Multi-Channel Pack</h2>
          <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
            <input required value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Content title" className="sm:col-span-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <select value={platform} onChange={(e) => setPlatform(e.target.value)} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
              <option value="linkedin">LinkedIn</option>
              <option value="x">X / Twitter</option>
              <option value="instagram">Instagram</option>
              <option value="email">Newsletter / Email</option>
            </select>
            <select value={contentType} onChange={(e) => setContentType(e.target.value)} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
              <option value="post">Post</option>
              <option value="reel_script">Reel / Short Script</option>
              <option value="carousel">Carousel</option>
              <option value="newsletter">Newsletter</option>
              <option value="caption">Caption</option>
              <option value="email">Email</option>
            </select>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
            <input required value={brief} onChange={(e) => setBrief(e.target.value)} placeholder="Idea or brief" className="sm:col-span-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <select value={language} onChange={(e) => setLanguage(e.target.value as "en" | "hi" | "hinglish")} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
              <option value="en">English</option>
              <option value="hi">Hindi</option>
              <option value="hinglish">Hinglish</option>
            </select>
            <select value={subBrandId} onChange={(e) => setSubBrandId(e.target.value)} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
              <option value="">Clarity / Default Voice</option>
              {brands.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
            </select>
          </div>
          <input value={sourceUrl} onChange={(e) => setSourceUrl(e.target.value)} placeholder="Optional source URL to ground facts (SSRF-safe)" className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          <div className="flex flex-wrap gap-2">
            <button type="submit" className="rounded-lg bg-[#8B5CF6] hover:bg-violet-700 text-white px-4 py-2 text-sm font-medium">Generate Single Draft</button>
            <button type="button" onClick={handlePack} className="rounded-lg border border-violet-300 text-violet-700 dark:border-violet-700 dark:text-violet-300 px-4 py-2 text-sm font-medium">Generate 6-Channel Pack</button>
          </div>
        </form>
      )}

      {canWrite && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-3">
            <h3 className="font-bold text-sm">Batch Generate (one idea per line)</h3>
            <textarea rows={4} value={batchIdeas} onChange={(e) => setBatchIdeas(e.target.value)} placeholder={"5 lessons from shipping v1\nHow to run a calm launch\nCommon onboarding mistakes"} className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <button type="button" onClick={handleBatch} className="rounded-lg bg-[#8B5CF6] text-white px-4 py-2 text-sm font-medium">Generate Batch Drafts</button>
          </div>

          <form onSubmit={handleClone} className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-3">
            <h3 className="font-bold text-sm">Clone a Post (Structure Only + Similarity Guard)</h3>
            <input value={cloneUrl} onChange={(e) => setCloneUrl(e.target.value)} placeholder="Reference URL (optional)" className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <textarea rows={2} value={cloneText} onChange={(e) => setCloneText(e.target.value)} placeholder="Or paste reference post text..." className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <input value={cloneTopic} onChange={(e) => setCloneTopic(e.target.value)} placeholder="Your new original angle/topic" className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <button type="submit" className="rounded-lg bg-[#8B5CF6] text-white px-4 py-2 text-sm font-medium">Clone Structure Originally</button>
            {cloneResult && <div className="text-xs text-teal-700">{cloneResult}</div>}
          </form>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-3">
          <h3 className="font-bold text-sm">Stock Image Search (Pexels / Pixabay / Openverse)</h3>
          <div className="flex gap-2">
            <input value={imgQuery} onChange={(e) => setImgQuery(e.target.value)} placeholder="e.g. science classroom" className="flex-1 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <button type="button" onClick={handleStockSearch} className="rounded-lg border border-slate-300 dark:border-slate-700 px-4 py-2 text-sm font-medium">Search</button>
          </div>
          <div className="grid grid-cols-3 gap-2">
            {stockResults.map((r, i) => (
              <div key={i} className="rounded-lg border border-slate-200 dark:border-slate-800 overflow-hidden text-[10px]">
                <img src={r.thumbnail_url} alt={r.title} className="w-full h-20 object-cover bg-slate-100" />
                <div className="p-1.5 space-y-0.5">
                  <div className="font-medium truncate">{r.license_name}</div>
                  <div className="text-slate-500 truncate">{r.attribution_text}</div>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-3">
          <h3 className="font-bold text-sm">AI Image Generation (fal.ai · spends Muse Points)</h3>
          <div className="flex gap-2">
            <input value={imgPrompt} onChange={(e) => setImgPrompt(e.target.value)} placeholder="Describe the visual..." className="flex-1 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <select value={imgModel} onChange={(e) => setImgModel(e.target.value)} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-2 py-2 text-xs">
              <option value="flux">Flux (5 pts)</option>
              <option value="seedream">Seedream (10 pts)</option>
              <option value="nano_banana">Nano Banana (5 pts)</option>
            </select>
            {canWrite && (
              <button type="button" onClick={handleAiImage} className="rounded-lg bg-[#8B5CF6] text-white px-3 py-2 text-sm font-medium">Generate</button>
            )}
          </div>
          {genImage && (
            <div className="space-y-1.5">
              <div className="flex items-center gap-2 text-xs">
                {genImage.is_simulated && <SimulatedBadge label="Simulated" />}
                <span className="text-slate-500">Charged {genImage.points_cost} Muse Points</span>
              </div>
              <img src={genImage.url} alt={imgPrompt} className="w-40 h-40 rounded-lg object-cover border border-slate-200" />
              <div className="text-[11px] text-slate-500">{genImage.attribution_text}</div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

export function CampaignsTab({
  canWrite,
  onRefreshItems,
}: {
  canWrite: boolean;
  onRefreshItems: () => Promise<void>;
}) {
  const [campaigns, setCampaigns] = useState<CampaignSummary[]>([]);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [channel, setChannel] = useState("linkedin");
  const [postCount, setPostCount] = useState(3);
  const [groundingText, setGroundingText] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const load = async () => {
    try {
      setCampaigns(await apiFetch<CampaignSummary[]>("/api/muse/campaigns"));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load campaigns");
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(""); setNotice("");
    try {
      await apiFetch("/api/muse/campaigns", {
        method: "POST",
        body: JSON.stringify({ name, description, channel, post_count: postCount, grounding_text: groundingText }),
      });
      setName(""); setDescription(""); setGroundingText("");
      setNotice("Campaign created with grounded drafts in Content Board.");
      await Promise.all([load(), onRefreshItems()]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create campaign");
    }
  };

  const handleScheduleCadence = async (id: string) => {
    setError(""); setNotice("");
    try {
      const start = new Date(Date.now() + 86400 * 1000).toISOString();
      const res = await apiFetch<{ scheduled_count: number }>(`/api/muse/campaigns/${id}/schedule`, {
        method: "POST",
        body: JSON.stringify({ start_date: start, cadence_days: 2 }),
      });
      setNotice(`Scheduled ${res.scheduled_count} approved post(s) every 2 days.`);
      await onRefreshItems();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Approve campaign posts in Sentinel first");
    }
  };

  return (
    <div className="space-y-6">
      {error && <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</div>}
      {notice && <div className="rounded-lg border border-teal-200 bg-teal-50 p-3 text-sm text-teal-800">{notice}</div>}
      {canWrite && (
        <form onSubmit={handleCreate} className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-3">
          <h2 className="text-base font-bold">Create Grounded Campaign</h2>
          <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
            <input required value={name} onChange={(e) => setName(e.target.value)} placeholder="Campaign topic" className="sm:col-span-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <select value={channel} onChange={(e) => setChannel(e.target.value)} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
              <option value="linkedin">LinkedIn</option>
              <option value="x">X / Twitter</option>
              <option value="instagram">Instagram</option>
            </select>
            <input type="number" min={1} max={10} value={postCount} onChange={(e) => setPostCount(Number(e.target.value))} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          </div>
          <input value={description} onChange={(e) => setDescription(e.target.value)} placeholder="Goal / key angle" className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          <textarea rows={2} value={groundingText} onChange={(e) => setGroundingText(e.target.value)} placeholder="Optional factual reference text to ground posts (prevents invented claims)" className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
          <button type="submit" className="rounded-lg bg-[#8B5CF6] text-white px-4 py-2 text-sm font-medium">Generate Campaign Posts</button>
        </form>
      )}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {campaigns.map((c) => (
          <div key={c.id} className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-2">
            <div className="flex items-center justify-between">
              <div className="font-bold text-sm">{c.name}</div>
              <span className="text-xs text-slate-500 capitalize">{c.channel} · {c.post_count} posts</span>
            </div>
            <p className="text-xs text-slate-500">{c.description || "No description"}</p>
            {canWrite && (
              <button type="button" onClick={() => handleScheduleCadence(c.id)} className="rounded-lg border border-violet-300 text-violet-700 px-3 py-1.5 text-xs font-medium">
                Schedule Approved (every 2d)
              </button>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}

export function AutopilotTab({
  canWrite,
  onRefreshItems,
}: {
  canWrite: boolean;
  onRefreshItems: () => Promise<void>;
}) {
  const [configs, setConfigs] = useState<AutopilotConfig[]>([]);
  const [dailyCap, setDailyCap] = useState(1);
  const [name, setName] = useState("");
  const [theme, setTheme] = useState("");
  const [channel, setChannel] = useState("linkedin");
  const [count, setCount] = useState(1);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  const load = async () => {
    try {
      const res = await apiFetch<{ plan_daily_cap: number; configs: AutopilotConfig[] }>("/api/muse/autopilot");
      setDailyCap(res.plan_daily_cap);
      setConfigs(res.configs);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load Autopilot");
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(""); setNotice("");
    try {
      await apiFetch("/api/muse/autopilot", {
        method: "POST",
        body: JSON.stringify({ name, theme, channel, daily_post_count: count }),
      });
      setName(""); setTheme("");
      setNotice("Autopilot created. Scheduled runs place drafts in 'In Review' only.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Create failed");
    }
  };

  const handleToggle = async (cfg: AutopilotConfig) => {
    await apiFetch(`/api/muse/autopilot/${cfg.id}`, {
      method: "PATCH",
      body: JSON.stringify({ is_enabled: !cfg.is_enabled }),
    });
    await load();
  };

  const handleRunNow = async (cfg: AutopilotConfig) => {
    setError(""); setNotice("");
    try {
      const res = await apiFetch<{ drafts_created: number; status: string }>(`/api/muse/autopilot/${cfg.id}/run-now`, { method: "POST" });
      setNotice(`Run ${res.status}: created ${res.drafts_created} draft(s) in In Review.`);
      await Promise.all([load(), onRefreshItems()]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Run now failed");
    }
  };

  const handleDelete = async (id: string) => {
    await apiFetch(`/api/muse/autopilot/${id}`, { method: "DELETE" });
    await load();
  };

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-amber-200 bg-amber-50 dark:bg-amber-950/30 dark:border-amber-800 p-3 text-xs text-amber-800 dark:text-amber-300">
        <strong>Human-approval guarantee:</strong> Autopilot runs on a durable Celery Beat scheduler with run locks and idempotency, and <strong>only creates drafts in &ldquo;In Review&rdquo;</strong>. It never publishes automatically. Plan daily cap: <strong>{dailyCap}</strong> post(s)/day.
      </div>
      {error && <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</div>}
      {notice && <div className="rounded-lg border border-teal-200 bg-teal-50 p-3 text-sm text-teal-800">{notice}</div>}
      {canWrite && (
        <form onSubmit={handleCreate} className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-3">
          <h2 className="text-base font-bold">New Autopilot Config</h2>
          <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
            <input required value={name} onChange={(e) => setName(e.target.value)} placeholder="Config name" className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <select value={channel} onChange={(e) => setChannel(e.target.value)} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
              <option value="linkedin">LinkedIn</option>
              <option value="x">X / Twitter</option>
              <option value="instagram">Instagram</option>
            </select>
            <input type="number" min={1} max={dailyCap} value={count} onChange={(e) => setCount(Number(e.target.value))} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <button type="submit" className="rounded-lg bg-[#8B5CF6] text-white px-4 py-2 text-sm font-medium">Create</button>
          </div>
          <input required value={theme} onChange={(e) => setTheme(e.target.value)} placeholder="Daily content theme" className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
        </form>
      )}
      <div className="space-y-3">
        {configs.map((c) => (
          <div key={c.id} className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 flex flex-wrap items-center justify-between gap-3">
            <div>
              <div className="font-bold text-sm">{c.name} <span className="text-xs font-normal text-slate-500 capitalize">({c.channel} · {c.daily_post_count}/day)</span></div>
              <div className="text-xs text-slate-500">{c.theme} · Last run: {c.last_run_date || "Never"}</div>
            </div>
            {canWrite && (
              <div className="flex gap-2">
                <button type="button" onClick={() => handleRunNow(c)} className="rounded-lg bg-[#8B5CF6] text-white px-3 py-1.5 text-xs font-medium">Run Now</button>
                <button type="button" onClick={() => handleToggle(c)} className="rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs font-medium">{c.is_enabled ? "Disable" : "Enable"}</button>
                <button type="button" onClick={() => handleDelete(c.id)} className="rounded-lg border border-red-200 text-red-700 px-3 py-1.5 text-xs font-medium">Remove</button>
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
