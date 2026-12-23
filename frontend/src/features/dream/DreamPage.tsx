import React, { useEffect, useState } from "react";
import { Layout } from "../../components/Layout";
import { SimulatedBadge } from "../../components/Badge";
import { getProduct } from "../../config/products";
import { apiFetch } from "../../lib/api";
import { useAuth } from "../../lib/auth";

interface ContentItem {
  id: string;
  title: string;
  content_type: string;
  language: string;
  platform: string;
  body: string;
  status: string;
  version: number;
  brand_check_score: number;
  tracking_link: string | null;
  brief_source: string;
  is_simulated: boolean;
}

export function DreamPage() {
  const dream = getProduct("dream");
  const { currentWorkspace } = useAuth();
  const [items, setItems] = useState<ContentItem[]>([]);
  const [title, setTitle] = useState("");
  const [brief, setBrief] = useState("");
  const [language, setLanguage] = useState<"en" | "hi" | "hinglish">("hinglish");
  const [contentType, setContentType] = useState("post");
  const [platform, setPlatform] = useState("instagram");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const canWrite = currentWorkspace?.role === "owner" || currentWorkspace?.role === "editor";

  const loadItems = async () => {
    try {
      setItems(await apiFetch<ContentItem[]>("/api/dream/items"));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load Dream content");
    }
  };

  useEffect(() => {
    loadItems();
  }, [currentWorkspace?.id]);

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setNotice("");
    try {
      await apiFetch("/api/dream/generate", {
        method: "POST",
        body: JSON.stringify({ title, brief, language, content_type: contentType, platform }),
      });
      setTitle("");
      setBrief("");
      setNotice("Draft created and brand-checked against Lens.");
      await loadItems();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Generation failed");
    }
  };

  const handleSubmitReview = async (id: string) => {
    setError("");
    try {
      await apiFetch(`/api/dream/items/${id}/submit-review`, { method: "POST" });
      setNotice("Submitted to Sentinel Approval Inbox.");
      await loadItems();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not submit for review");
    }
  };

  const handlePublish = async (id: string) => {
    setError("");
    try {
      await apiFetch(`/api/dream/items/${id}/publish`, { method: "POST" });
      setNotice("Published (simulated) after Sentinel approval check.");
      await loadItems();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Publish blocked — approve in Sentinel first");
    }
  };

  return (
    <Layout title={dream.name} motive={dream.motive} accentColor={dream.accentColor}>
      <div className="space-y-6">
        {error && <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</div>}
        {notice && <div className="rounded-lg border border-teal-200 bg-teal-50 p-3 text-sm text-teal-800">{notice}</div>}

        {canWrite && (
          <form onSubmit={handleGenerate} className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm space-y-3">
            <h2 className="text-base font-bold">Generate On-Brand Content</h2>
            <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
              <input required value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Content title" className="sm:col-span-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
              <select value={language} onChange={(e) => setLanguage(e.target.value as "en" | "hi" | "hinglish")} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
                <option value="en">English</option>
                <option value="hi">Hindi</option>
                <option value="hinglish">Hinglish</option>
              </select>
              <select value={platform} onChange={(e) => setPlatform(e.target.value)} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
                <option value="instagram">Instagram</option>
                <option value="youtube">YouTube</option>
                <option value="email">Email</option>
                <option value="whatsapp">WhatsApp</option>
              </select>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
              <input required value={brief} onChange={(e) => setBrief(e.target.value)} placeholder="Brief (e.g. Class 10 Science revision batch)" className="sm:col-span-3 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
              <select value={contentType} onChange={(e) => setContentType(e.target.value)} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm">
                <option value="post">Post</option>
                <option value="caption">Caption</option>
                <option value="video_script">Video Script</option>
                <option value="lesson_script">Lesson Script</option>
                <option value="email">Email</option>
                <option value="campaign_plan">Campaign Plan</option>
              </select>
            </div>
            <button type="submit" className="rounded-lg bg-[#8B5CF6] hover:bg-violet-700 text-white px-4 py-2 text-sm font-medium">
              Generate Draft
            </button>
          </form>
        )}

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {items.length === 0 ? (
            <p className="text-sm text-slate-500">No content drafts yet.</p>
          ) : (
            items.map((item) => (
              <div key={item.id} className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm space-y-3">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h3 className="font-bold text-sm">{item.title}</h3>
                    <p className="text-xs text-slate-500 capitalize">
                      {item.platform} · {item.language} · v{item.version} · Lens Score: {item.brand_check_score}/100
                    </p>
                  </div>
                  <div className="flex items-center gap-1.5">
                    {item.is_simulated && <SimulatedBadge label="Simulated" />}
                    <span className="rounded-full bg-violet-100 dark:bg-violet-950/60 text-violet-800 dark:text-violet-200 px-2.5 py-0.5 text-[11px] font-medium capitalize">
                      {item.status.replace("_", " ")}
                    </span>
                  </div>
                </div>
                <p className="text-sm whitespace-pre-wrap">{item.body}</p>
                {item.tracking_link && (
                  <p className="text-[11px] text-slate-500 font-mono truncate">Tracking: {item.tracking_link}</p>
                )}
                {canWrite && (
                  <div className="flex flex-wrap gap-2 pt-1">
                    {item.status === "draft" && (
                      <button onClick={() => handleSubmitReview(item.id)} className="rounded-lg bg-[#8B5CF6] text-white px-3 py-1.5 text-xs font-medium">
                        Submit for Approval
                      </button>
                    )}
                    {(item.status === "in_review" || item.status === "approved" || item.status === "scheduled") && (
                      <button onClick={() => handlePublish(item.id)} className="rounded-lg border border-violet-300 text-violet-700 dark:border-violet-700 dark:text-violet-300 px-3 py-1.5 text-xs font-medium">
                        Publish (requires approval)
                      </button>
                    )}
                  </div>
                )}
              </div>
            ))
          )}
        </div>
      </div>
    </Layout>
  );
}
