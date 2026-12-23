import React, { useState } from "react";
import { useParams, useSearchParams } from "react-router-dom";

export function PublicLeadFormPage() {
  const { workspaceSlug } = useParams<{ workspaceSlug: string }>();
  const [params] = useSearchParams();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [notes, setNotes] = useState("");
  const [consent, setConsent] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState("");

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    const res = await fetch(`/api/leads/public/${workspaceSlug}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name,
        email: email || null,
        phone: phone || null,
        source: params.get("src") || "web_form",
        tracking_code: params.get("ref") || null,
        consent_given: consent,
        notes,
      }),
    });
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      setError(data.detail || "Could not submit enquiry");
      return;
    }
    setDone(true);
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-slate-50 dark:bg-slate-950 px-4 py-8">
      <div className="w-full max-w-md rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 shadow-sm">
        <h1 className="text-xl font-bold mb-1">Enquiry Form</h1>
        <p className="text-xs text-slate-500 mb-4">Share your details and we will follow up with batch information.</p>

        {done ? (
          <div className="rounded-lg border border-teal-200 bg-teal-50 p-4 text-sm text-teal-800">
            Thank you! Your enquiry has been received.
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-3">
            {error && <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-2.5 text-xs text-red-700">{error}</div>}
            <input required value={name} onChange={(e) => setName(e.target.value)} placeholder="Your full name" className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="Email address" className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="Phone / WhatsApp" className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <textarea rows={3} value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Which course or class are you interested in?" className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <label className="flex items-start gap-2 text-xs text-slate-600 dark:text-slate-400">
              <input type="checkbox" required checked={consent} onChange={(e) => setConsent(e.target.checked)} className="mt-0.5" />
              <span>I agree to be contacted regarding my enquiry. I can opt out at any time.</span>
            </label>
            <button type="submit" className="w-full rounded-lg bg-[#14B8A6] hover:bg-teal-600 text-white py-2.5 text-sm font-medium">Submit Enquiry</button>
          </form>
        )}
      </div>
    </div>
  );
}
