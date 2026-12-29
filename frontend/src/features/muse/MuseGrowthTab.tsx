import { FormEvent, useEffect, useState } from "react";
import { apiFetch } from "../../lib/api";

interface GrowthStatus {
  whisper: { configured: boolean; mode: string; missing_env: string[]; note: string };
  reddit: { configured: boolean; mode: string; missing_env: string[]; manual_only: boolean };
  youtube: { configured: boolean; mode: string; missing_env: string[]; upload_enabled: boolean; note: string };
  hacker_news: { configured: boolean; mode: string; manual_only: boolean };
  influencer: { configured: boolean; mode: string; note: string };
}

interface VoiceMemo {
  id: string;
  title: string;
  transcript: string;
  content_pillars: string[];
  linkedin_draft: string;
  x_draft: string;
  is_simulated: boolean;
}

interface SeoArticle {
  id: string;
  article_type: string;
  title: string;
  slug: string;
  target_keyword: string;
  meta_description: string;
  body_markdown: string;
  faq_json_ld: Record<string, unknown>;
  faq_json_ld_valid: boolean;
  internal_links: Array<{ anchor: string; url: string }>;
  status: string;
  wordpress_url: string | null;
  wordpress_status: string | null;
  is_simulated: boolean;
}

interface GrowthDraft {
  id: string;
  channel: string;
  draft_type: string;
  title: string;
  body: string;
  source_url: string | null;
  subreddit: string | null;
  relevance_score: number | null;
  disclosure_included: boolean;
  manual_only: boolean;
  is_simulated: boolean;
}

interface RedditThread {
  id: string;
  subreddit: string;
  title: string;
  selftext: string;
  url: string;
  ups: number;
  num_comments: number;
  scores: { total: number; intent: number; relevance: number; recency: number; engagement: number };
  is_simulated: boolean;
}

interface YoutubeVideo {
  id: string;
  video_id: string;
  video_url: string;
  title: string;
  channel_title: string;
  view_count: number;
  like_count: number;
  comment_count: number;
  metric_source: string;
  is_simulated: boolean;
}

type SubTab = "voice" | "seo" | "hn" | "reddit" | "youtube" | "influencer";

export function GrowthChannelsTab({ canWrite }: { canWrite: boolean }) {
  const [sub, setSub] = useState<SubTab>("voice");
  const [status, setStatus] = useState<GrowthStatus | null>(null);
  const [memos, setMemos] = useState<VoiceMemo[]>([]);
  const [articles, setArticles] = useState<SeoArticle[]>([]);
  const [drafts, setDrafts] = useState<GrowthDraft[]>([]);
  const [redditThreads, setRedditThreads] = useState<RedditThread[]>([]);
  const [ytVideos, setYtVideos] = useState<YoutubeVideo[]>([]);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  // Voice Memo form
  const [memoTitle, setMemoTitle] = useState("");
  const [memoFile, setMemoFile] = useState<File | null>(null);

  // SEO form
  const [seoType, setSeoType] = useState<"alternatives" | "cost_guide" | "blog">("alternatives");
  const [seoTopic, setSeoTopic] = useState("");
  const [seoKeyword, setSeoKeyword] = useState("");
  const [seoComp, setSeoComp] = useState("");
  const [wpUrl, setWpUrl] = useState("");
  const [wpUser, setWpUser] = useState("");
  const [wpPassword, setWpPassword] = useState("");
  const [wpConnected, setWpConnected] = useState(false);

  // HN form
  const [hnType, setHnType] = useState<"show_hn" | "ask_hn">("show_hn");
  const [hnTopic, setHnTopic] = useState("");
  const [hnSummary, setHnSummary] = useState("");

  // Reddit form
  const [redditKeywords, setRedditKeywords] = useState("content workflow, ai marketing");
  const [redditSubs, setRedditSubs] = useState("SaaS, entrepreneur");

  // YouTube form
  const [ytUrl, setYtUrl] = useState("");

  const loadAll = async () => {
    try {
      const [st, vm, ar, dr, yv, wp] = await Promise.all([
        apiFetch<GrowthStatus>("/api/muse/growth/status"),
        apiFetch<VoiceMemo[]>("/api/muse/growth/voice-memos"),
        apiFetch<SeoArticle[]>("/api/muse/growth/seo/articles"),
        apiFetch<GrowthDraft[]>("/api/muse/growth/drafts"),
        apiFetch<YoutubeVideo[]>("/api/muse/growth/youtube/videos"),
        apiFetch<{ connected: boolean; site_url?: string }>("/api/muse/growth/wordpress/connection"),
      ]);
      setStatus(st);
      setMemos(vm);
      setArticles(ar);
      setDrafts(dr);
      setYtVideos(yv);
      setWpConnected(wp.connected);
      if (wp.site_url) setWpUrl(wp.site_url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load Growth Channels");
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const flash = (msg: string) => {
    setError("");
    setMessage(msg);
  };

  const handleUploadMemo = async (e: FormEvent) => {
    e.preventDefault();
    if (!memoFile) {
      setError("Please select an audio file to transcribe.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const form = new FormData();
      form.append("title", memoTitle || "Founder Voice Note");
      form.append("language", "en");
      form.append("file", memoFile);
      const token = localStorage.getItem("vistaro_access_token") || "";
      const wsId = localStorage.getItem("vistaro_workspace_id") || "";
      const resp = await fetch("/api/muse/growth/voice-memos", {
        method: "POST",
        headers: {
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
          ...(wsId ? { "X-Workspace-Id": wsId } : {}),
        },
        body: form,
      });
      if (!resp.ok) {
        const d = await resp.json().catch(() => ({}));
        throw new Error(d.detail || `Upload failed (${resp.status})`);
      }
      setMemoTitle("");
      setMemoFile(null);
      flash("Voice memo transcribed into LinkedIn & X drafts + content pillars.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Voice memo upload failed");
    } finally {
      setBusy(false);
    }
  };

  const handleGenerateSeo = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      await apiFetch("/api/muse/growth/seo/articles", {
        method: "POST",
        body: JSON.stringify({
          article_type: seoType,
          topic: seoTopic,
          target_keyword: seoKeyword,
          competitor_or_category: seoComp,
        }),
      });
      setSeoTopic("");
      setSeoKeyword("");
      setSeoComp("");
      flash("SEO article draft generated with FAQPage JSON-LD.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "SEO generation failed");
    } finally {
      setBusy(false);
    }
  };

  const handleSaveWp = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      await apiFetch("/api/muse/growth/wordpress/connection", {
        method: "POST",
        body: JSON.stringify({ site_url: wpUrl, username: wpUser, app_password: wpPassword }),
      });
      setWpPassword("");
      setWpConnected(true);
      flash("WordPress REST connection saved (app password AES-256-GCM encrypted).");
    } catch (err) {
      setError(err instanceof Error ? err.message : "WordPress connection failed");
    } finally {
      setBusy(false);
    }
  };

  const handlePushWp = async (articleId: string, wpStatus: "draft" | "publish") => {
    setBusy(true);
    try {
      const res = await apiFetch<{ status: string }>(`/api/muse/growth/seo/articles/${articleId}/wordpress`, {
        method: "POST",
        body: JSON.stringify({ wp_status: wpStatus }),
      });
      flash(
        res.status === "queued_for_approval"
          ? "Queued in Sentinel Approvals before pushing to WordPress."
          : `Sent to WordPress as ${wpStatus}.`
      );
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "WordPress push failed");
    } finally {
      setBusy(false);
    }
  };

  const handleHnDraft = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      await apiFetch("/api/muse/growth/hacker-news/drafts", {
        method: "POST",
        body: JSON.stringify({ draft_type: hnType, product_or_topic: hnTopic, summary: hnSummary }),
      });
      setHnTopic("");
      setHnSummary("");
      flash("Hacker News draft created. Muse never auto-submits — copy and post manually.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "HN draft failed");
    } finally {
      setBusy(false);
    }
  };

  const handleRedditSearch = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      const res = await apiFetch<{ threads: RedditThread[]; is_simulated: boolean }>("/api/muse/growth/reddit/search", {
        method: "POST",
        body: JSON.stringify({
          keywords: redditKeywords.split(",").map((s) => s.trim()).filter(Boolean),
          subreddits: redditSubs.split(",").map((s) => s.trim()).filter(Boolean),
        }),
      });
      setRedditThreads(res.threads);
      flash(res.is_simulated ? "Showing simulated Reddit threads (add REDDIT_CLIENT_ID/SECRET for live search)." : "Loaded live Reddit threads.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reddit search failed");
    } finally {
      setBusy(false);
    }
  };

  const handleRedditReplyDraft = async (t: RedditThread) => {
    setBusy(true);
    try {
      await apiFetch("/api/muse/growth/reddit/reply-draft", {
        method: "POST",
        body: JSON.stringify({
          thread_title: t.title,
          thread_excerpt: t.selftext,
          thread_url: t.url,
          subreddit: t.subreddit,
          relevance_score: t.scores.total,
          include_disclosure: true,
        }),
      });
      flash("Reddit reply draft saved with affiliation disclosure. Post manually.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reply draft failed");
    } finally {
      setBusy(false);
    }
  };

  const handleTrackYoutube = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      await apiFetch("/api/muse/growth/youtube/videos", {
        method: "POST",
        body: JSON.stringify({ video_url: ytUrl }),
      });
      setYtUrl("");
      flash("YouTube video stats tracked (read-only).");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to track YouTube video");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        {([
          ["voice", "Voice Memo"],
          ["seo", "SEO & Writer"],
          ["hn", "Hacker News"],
          ["reddit", "Reddit"],
          ["youtube", "YouTube (Read-Only)"],
          ["influencer", "Influencer"],
        ] as Array<[SubTab, string]>).map(([key, label]) => (
          <button
            key={key}
            type="button"
            onClick={() => setSub(key)}
            className={`rounded-md px-3 py-1.5 text-xs font-medium border ${
              sub === key
                ? "bg-[#8B5CF6] text-white border-[#8B5CF6]"
                : "border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {error && <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-700">{error}</div>}
      {message && <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-700">{message}</div>}

      {sub === "voice" && (
        <div className="space-y-4 rounded-xl border border-slate-200 dark:border-slate-800 p-4">
          <div className="flex items-center justify-between gap-2">
            <div>
              <h3 className="font-semibold text-sm">Founder Voice Memo → Drafts & Content Pillars</h3>
              <p className="text-xs text-slate-500">
                Transcribes audio with Whisper into LinkedIn &amp; X drafts plus content pillars.{" "}
                <strong>Does not train a custom voice model.</strong>
              </p>
            </div>
            <span className="rounded-full bg-slate-100 dark:bg-slate-800 px-2.5 py-0.5 text-[11px] font-medium">
              {status?.whisper.mode === "live" ? "Live Whisper" : status?.whisper.mode === "demo_simulated" ? "Demo simulated" : "Setup required"}
            </span>
          </div>
          {canWrite && (
            <form onSubmit={handleUploadMemo} className="grid gap-2 sm:grid-cols-3">
              <input value={memoTitle} onChange={(e) => setMemoTitle(e.target.value)} placeholder="Memo title" className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-xs" />
              <input type="file" accept="audio/*" onChange={(e) => setMemoFile(e.target.files?.[0] || null)} className="rounded-lg border border-slate-300 dark:border-slate-700 px-2 py-1.5 text-xs" />
              <button disabled={busy} type="submit" className="rounded-lg bg-[#8B5CF6] text-white px-3 py-2 text-xs font-medium disabled:opacity-50">
                Transcribe Memo (5 Points)
              </button>
            </form>
          )}
          <div className="space-y-3">
            {memos.map((m) => (
              <div key={m.id} className="rounded-lg border border-slate-200 dark:border-slate-700 p-3 text-xs space-y-2">
                <div className="flex justify-between font-medium">
                  <span>{m.title}</span>
                  {m.is_simulated && <span className="text-amber-600">Demo data</span>}
                </div>
                <p className="text-slate-600 dark:text-slate-300">{m.transcript}</p>
                <div className="flex flex-wrap gap-1.5">
                  {m.content_pillars.map((p, i) => (
                    <span key={i} className="rounded bg-violet-50 dark:bg-violet-950 text-violet-700 dark:text-violet-300 px-2 py-0.5 text-[11px]">{p}</span>
                  ))}
                </div>
                <div className="grid gap-2 sm:grid-cols-2">
                  <div className="rounded bg-slate-50 dark:bg-slate-900 p-2 whitespace-pre-wrap"><strong>LinkedIn:</strong> {m.linkedin_draft}</div>
                  <div className="rounded bg-slate-50 dark:bg-slate-900 p-2 whitespace-pre-wrap"><strong>X:</strong> {m.x_draft}</div>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {sub === "seo" && (
        <div className="space-y-4 rounded-xl border border-slate-200 dark:border-slate-800 p-4">
          <h3 className="font-semibold text-sm">SEO Engine &amp; Writer Agent (with WordPress REST)</h3>
          {canWrite && (
            <form onSubmit={handleGenerateSeo} className="grid gap-2 sm:grid-cols-4">
              <select value={seoType} onChange={(e) => setSeoType(e.target.value as "alternatives" | "cost_guide" | "blog")} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-2 py-2 text-xs">
                <option value="alternatives">Alternatives Page</option>
                <option value="cost_guide">Cost Guide</option>
                <option value="blog">Brand Blog Draft</option>
              </select>
              <input required value={seoTopic} onChange={(e) => setSeoTopic(e.target.value)} placeholder="Topic" className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-xs" />
              <input required value={seoKeyword} onChange={(e) => setSeoKeyword(e.target.value)} placeholder="Target keyword" className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-xs" />
              <button disabled={busy} type="submit" className="rounded-lg bg-[#8B5CF6] text-white px-3 py-2 text-xs font-medium">Generate Article</button>
              <input value={seoComp} onChange={(e) => setSeoComp(e.target.value)} placeholder="Competitor / category (optional)" className="sm:col-span-4 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-xs" />
            </form>
          )}
          <form onSubmit={handleSaveWp} className="rounded-lg bg-slate-50 dark:bg-slate-900 p-3 grid gap-2 sm:grid-cols-4">
            <div className="sm:col-span-4 text-xs font-medium">
              WordPress REST (optional) — {wpConnected ? "Connected" : "Setup required"} (pushes always require Sentinel approval)
            </div>
            <input required value={wpUrl} onChange={(e) => setWpUrl(e.target.value)} placeholder="https://example.com" className="rounded border border-slate-300 dark:border-slate-700 bg-transparent px-2 py-1.5 text-xs" />
            <input required value={wpUser} onChange={(e) => setWpUser(e.target.value)} placeholder="WP Username" className="rounded border border-slate-300 dark:border-slate-700 bg-transparent px-2 py-1.5 text-xs" />
            <input required type="password" value={wpPassword} onChange={(e) => setWpPassword(e.target.value)} placeholder="WP App Password" className="rounded border border-slate-300 dark:border-slate-700 bg-transparent px-2 py-1.5 text-xs" />
            <button disabled={busy} type="submit" className="rounded bg-slate-800 dark:bg-slate-200 text-white dark:text-slate-900 px-3 py-1.5 text-xs font-medium">Save WP</button>
          </form>
          <div className="space-y-3">
            {articles.map((a) => (
              <div key={a.id} className="rounded-lg border border-slate-200 dark:border-slate-700 p-3 text-xs space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="font-semibold">{a.title}</div>
                  <div className="flex items-center gap-2">
                    <span className="rounded bg-slate-100 dark:bg-slate-800 px-2 py-0.5">{a.article_type}</span>
                    {a.faq_json_ld_valid && <span className="text-emerald-600 font-medium">FAQ JSON-LD valid</span>}
                    {a.is_simulated && <span className="text-amber-600">Demo data</span>}
                  </div>
                </div>
                <p className="text-slate-500">{a.meta_description}</p>
                {wpConnected && canWrite && (
                  <div className="flex gap-2">
                    <button type="button" onClick={() => handlePushWp(a.id, "draft")} className="rounded border border-slate-300 dark:border-slate-600 px-2 py-1">Send WP Draft (Sentinel)</button>
                    <button type="button" onClick={() => handlePushWp(a.id, "publish")} className="rounded border border-violet-400 text-violet-700 dark:text-violet-300 px-2 py-1">Publish WP (Sentinel)</button>
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {sub === "hn" && (
        <div className="space-y-4 rounded-xl border border-slate-200 dark:border-slate-800 p-4">
          <h3 className="font-semibold text-sm">Hacker News Agent (Draft-Only — Never Auto-Submits)</h3>
          {canWrite && (
            <form onSubmit={handleHnDraft} className="space-y-2">
              <div className="grid gap-2 sm:grid-cols-3">
                <select value={hnType} onChange={(e) => setHnType(e.target.value as "show_hn" | "ask_hn")} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-2 py-2 text-xs">
                  <option value="show_hn">Show HN</option>
                  <option value="ask_hn">Ask HN</option>
                </select>
                <input required value={hnTopic} onChange={(e) => setHnTopic(e.target.value)} placeholder="What you built / question" className="sm:col-span-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-xs" />
              </div>
              <textarea required value={hnSummary} onChange={(e) => setHnSummary(e.target.value)} rows={3} placeholder="Concise technical summary and trade-offs..." className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-xs" />
              <button disabled={busy} type="submit" className="rounded-lg bg-[#8B5CF6] text-white px-3 py-2 text-xs font-medium">Generate HN Draft</button>
            </form>
          )}
          <div className="space-y-2">
            {drafts.filter((d) => d.channel === "hacker_news").map((d) => (
              <div key={d.id} className="rounded-lg border border-slate-200 dark:border-slate-700 p-3 text-xs space-y-1">
                <div className="flex justify-between font-medium"><span>{d.title}</span><span className="text-slate-500">Manual post only</span></div>
                <p className="whitespace-pre-wrap text-slate-600 dark:text-slate-300">{d.body}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      {sub === "reddit" && (
        <div className="space-y-4 rounded-xl border border-slate-200 dark:border-slate-800 p-4">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="font-semibold text-sm">Reddit Agent (Ranked Discovery + Disclosure Reply Drafts)</h3>
              <p className="text-xs text-slate-500">Manual post only. Reply drafts include an affiliation disclosure reminder.</p>
            </div>
            <span className="rounded-full bg-slate-100 dark:bg-slate-800 px-2.5 py-0.5 text-[11px]">{status?.reddit.mode || "demo_simulated"}</span>
          </div>
          <form onSubmit={handleRedditSearch} className="grid gap-2 sm:grid-cols-3">
            <input value={redditKeywords} onChange={(e) => setRedditKeywords(e.target.value)} placeholder="Keywords (comma separated)" className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-xs" />
            <input value={redditSubs} onChange={(e) => setRedditSubs(e.target.value)} placeholder="Subreddits (e.g. SaaS, marketing)" className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-xs" />
            <button disabled={busy} type="submit" className="rounded-lg bg-[#8B5CF6] text-white px-3 py-2 text-xs font-medium">Find &amp; Rank Threads</button>
          </form>
          <div className="space-y-2">
            {redditThreads.map((t) => (
              <div key={t.id} className="rounded-lg border border-slate-200 dark:border-slate-700 p-3 text-xs space-y-1.5">
                <div className="flex justify-between gap-2">
                  <span className="font-medium">r/{t.subreddit}: {t.title}</span>
                  <span className="rounded bg-violet-50 dark:bg-violet-950 px-2 py-0.5 font-semibold text-violet-700 dark:text-violet-300">Score {t.scores.total}</span>
                </div>
                <p className="text-slate-500">{t.selftext}</p>
                {canWrite && (
                  <button type="button" onClick={() => handleRedditReplyDraft(t)} className="rounded border border-slate-300 dark:border-slate-600 px-2.5 py-1">Draft Reply w/ Disclosure</button>
                )}
              </div>
            ))}
            {drafts.filter((d) => d.channel === "reddit").map((d) => (
              <div key={d.id} className="rounded-lg bg-slate-50 dark:bg-slate-900 p-3 text-xs space-y-1">
                <div className="font-medium">{d.title} (Manual post only)</div>
                <p className="whitespace-pre-wrap">{d.body}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      {sub === "youtube" && (
        <div className="space-y-4 rounded-xl border border-slate-200 dark:border-slate-800 p-4">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="font-semibold text-sm">YouTube Agent (Read-Only Stats Tracking)</h3>
              <p className="text-xs text-slate-500">Tracks public views, likes, and comments via YouTube Data API v3. Upload is disabled by default.</p>
            </div>
            <span className="rounded-full bg-slate-100 dark:bg-slate-800 px-2.5 py-0.5 text-[11px]">{status?.youtube.mode || "demo_simulated"}</span>
          </div>
          {canWrite && (
            <form onSubmit={handleTrackYoutube} className="flex gap-2">
              <input required value={ytUrl} onChange={(e) => setYtUrl(e.target.value)} placeholder="https://www.youtube.com/watch?v=..." className="flex-1 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-xs" />
              <button disabled={busy} type="submit" className="rounded-lg bg-[#8B5CF6] text-white px-3 py-2 text-xs font-medium">Track Video</button>
            </form>
          )}
          <div className="grid gap-2 sm:grid-cols-2">
            {ytVideos.map((v) => (
              <div key={v.id} className="rounded-lg border border-slate-200 dark:border-slate-700 p-3 text-xs space-y-1">
                <div className="font-medium">{v.title}</div>
                <div className="text-slate-500">{v.channel_title} · Source: <strong>{v.metric_source}</strong></div>
                <div className="flex gap-4 pt-1">
                  <span>Views: <strong>{v.view_count.toLocaleString()}</strong></span>
                  <span>Likes: <strong>{v.like_count.toLocaleString()}</strong></span>
                  <span>Comments: <strong>{v.comment_count.toLocaleString()}</strong></span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {sub === "influencer" && (
        <div className="rounded-xl border border-dashed border-slate-300 dark:border-slate-700 p-6 text-center space-y-2">
          <span className="inline-block rounded-full bg-amber-100 dark:bg-amber-900/40 text-amber-800 dark:text-amber-200 px-3 py-1 text-xs font-semibold">Coming Soon — Roadmap Only</span>
          <h3 className="font-semibold text-base">Influencer Agent</h3>
          <p className="text-xs text-slate-500 max-w-md mx-auto">
            Creator discovery, outreach briefs, and campaign tracking are planned on the roadmap and are not implemented yet.
            No outreach or payments are triggered from this view.
          </p>
        </div>
      )}
    </div>
  );
}
