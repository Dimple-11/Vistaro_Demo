import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { apiFetch } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { Layout } from "../../components/Layout";

export function OnboardingPage() {
  const { currentWorkspace, refreshSessionData } = useAuth();
  const navigate = useNavigate();

  const existing = (currentWorkspace?.onboarding_data || {}) as Record<string, unknown>;
  const [businessType, setBusinessType] = useState(String(existing.business_type || "Online Educator"));
  const [description, setDescription] = useState(String(existing.description || ""));
  const [audience, setAudience] = useState(String(existing.audience || ""));
  const [offerings, setOfferings] = useState(String(existing.offerings || ""));
  const [brandTone, setBrandTone] = useState(String(existing.brand_tone || "Clear, warm, encouraging"));
  const [colorsText, setColorsText] = useState(
    Array.isArray(existing.colors) ? (existing.colors as string[]).join(", ") : "#1E3A5F, #EC4899"
  );
  const [goalsText, setGoalsText] = useState(
    Array.isArray(existing.goals) ? (existing.goals as string[]).join(", ") : "Get 50 qualified leads this month"
  );
  const [toolsText, setToolsText] = useState(
    Array.isArray(existing.tools_currently_used)
      ? (existing.tools_currently_used as string[]).join(", ")
      : "YouTube, WhatsApp, Google Sheets"
  );
  const [monthlySpend, setMonthlySpend] = useState(String(existing.monthly_tool_spend_inr ?? "3500"));
  const [weeklyHours, setWeeklyHours] = useState(String(existing.weekly_coordination_hours ?? "10"));
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  const canEdit = currentWorkspace?.role === "owner" || currentWorkspace?.role === "editor";

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setSaving(true);
    try {
      await apiFetch("/api/workspaces/current/onboarding", {
        method: "POST",
        body: JSON.stringify({
          business_type: businessType,
          description,
          audience,
          offerings,
          brand_tone: brandTone,
          colors: colorsText.split(",").map((s) => s.trim()).filter(Boolean),
          goals: goalsText.split(",").map((s) => s.trim()).filter(Boolean),
          tools_currently_used: toolsText.split(",").map((s) => s.trim()).filter(Boolean),
          monthly_tool_spend_inr: Number(monthlySpend) || 0,
          weekly_coordination_hours: Number(weeklyHours) || 0,
        }),
      });
      await refreshSessionData();
      navigate("/app/orbit");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save onboarding");
    } finally {
      setSaving(false);
    }
  };

  return (
    <Layout title="Business Onboarding" motive="Tell Vistaro about your business so every agent stays aligned." accentColor="#1E3A5F">
      <div className="max-w-3xl rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 shadow-sm">
        {!canEdit && (
          <div className="mb-4 rounded-lg border border-amber-200 bg-amber-50 dark:border-amber-800 dark:bg-amber-950/50 p-3 text-sm text-amber-800 dark:text-amber-300">
            Your role ({currentWorkspace?.role}) is read-only for workspace settings.
          </div>
        )}
        {error && (
          <div role="alert" className="mb-4 rounded-lg border border-red-200 bg-red-50 dark:border-red-800 dark:bg-red-950/50 p-3 text-sm text-red-700 dark:text-red-300">
            {error}
          </div>
        )}
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label htmlFor="ob-type" className="block text-sm font-medium mb-1">Business type</label>
              <select
                id="ob-type"
                value={businessType}
                onChange={(e) => setBusinessType(e.target.value)}
                disabled={!canEdit}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
              >
                <option value="Online Educator">Online Educator</option>
                <option value="Creator">Creator</option>
                <option value="Small Business">Small Business</option>
                <option value="Startup">Startup</option>
              </select>
            </div>
            <div>
              <label htmlFor="ob-tone" className="block text-sm font-medium mb-1">Brand tone</label>
              <input
                id="ob-tone"
                type="text"
                required
                disabled={!canEdit}
                value={brandTone}
                onChange={(e) => setBrandTone(e.target.value)}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
              />
            </div>
          </div>

          <div>
            <label htmlFor="ob-desc" className="block text-sm font-medium mb-1">Business description</label>
            <textarea
              id="ob-desc"
              rows={3}
              required
              disabled={!canEdit}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Live science classes and concept videos for Class 8-10 students across India."
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label htmlFor="ob-audience" className="block text-sm font-medium mb-1">Target audience</label>
              <input
                id="ob-audience"
                type="text"
                required
                disabled={!canEdit}
                value={audience}
                onChange={(e) => setAudience(e.target.value)}
                placeholder="Class 8-10 students and parents in India"
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="ob-offerings" className="block text-sm font-medium mb-1">Key offerings</label>
              <input
                id="ob-offerings"
                type="text"
                required
                disabled={!canEdit}
                value={offerings}
                onChange={(e) => setOfferings(e.target.value)}
                placeholder="Class 10 Board Batch, Foundation Lab Kit"
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label htmlFor="ob-colors" className="block text-sm font-medium mb-1">Brand colours (comma-separated)</label>
              <input
                id="ob-colors"
                type="text"
                disabled={!canEdit}
                value={colorsText}
                onChange={(e) => setColorsText(e.target.value)}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="ob-goals" className="block text-sm font-medium mb-1">Primary goals (comma-separated)</label>
              <input
                id="ob-goals"
                type="text"
                disabled={!canEdit}
                value={goalsText}
                onChange={(e) => setGoalsText(e.target.value)}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div>
              <label htmlFor="ob-tools" className="block text-sm font-medium mb-1">Tools currently used</label>
              <input
                id="ob-tools"
                type="text"
                disabled={!canEdit}
                value={toolsText}
                onChange={(e) => setToolsText(e.target.value)}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="ob-spend" className="block text-sm font-medium mb-1">Monthly tool spend (₹)</label>
              <input
                id="ob-spend"
                type="number"
                min={0}
                disabled={!canEdit}
                value={monthlySpend}
                onChange={(e) => setMonthlySpend(e.target.value)}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="ob-hours" className="block text-sm font-medium mb-1">Weekly coordination hrs</label>
              <input
                id="ob-hours"
                type="number"
                min={0}
                step="0.5"
                disabled={!canEdit}
                value={weeklyHours}
                onChange={(e) => setWeeklyHours(e.target.value)}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
              />
            </div>
          </div>

          {canEdit && (
            <div className="pt-2 flex justify-end gap-3">
              <button
                type="submit"
                disabled={saving}
                className="rounded-lg bg-[#1E3A5F] hover:bg-[#162d4a] text-white font-medium px-5 py-2.5 text-sm disabled:opacity-60"
              >
                {saving ? "Saving..." : "Save & Open Orbit"}
              </button>
            </div>
          )}
        </form>
      </div>
    </Layout>
  );
}
