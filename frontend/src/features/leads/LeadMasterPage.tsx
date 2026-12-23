import React, { useEffect, useState } from "react";
import { Layout } from "../../components/Layout";
import { getProduct } from "../../config/products";
import { apiFetch } from "../../lib/api";
import { useAuth } from "../../lib/auth";

interface Lead {
  id: string;
  name: string;
  email: string | null;
  phone: string | null;
  source: string;
  stage: string;
  score: number;
  score_explanation: string[];
  opted_out: boolean;
}

export function LeadMasterPage() {
  const leadMaster = getProduct("lead_master");
  const { currentWorkspace } = useAuth();
  const [leads, setLeads] = useState<Lead[]>([]);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [notes, setNotes] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const canWrite = currentWorkspace?.role === "owner" || currentWorkspace?.role === "editor";

  const loadLeads = async () => {
    try {
      setLeads(await apiFetch<Lead[]>("/api/leads"));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load leads");
    }
  };

  useEffect(() => {
    loadLeads();
  }, [currentWorkspace?.id]);

  const handleAddLead = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setNotice("");
    try {
      await apiFetch("/api/leads", {
        method: "POST",
        body: JSON.stringify({
          name,
          email: email || null,
          phone: phone || null,
          source: "manual",
          consent_given: true,
          notes,
        }),
      });
      setName("");
      setEmail("");
      setPhone("");
      setNotes("");
      setNotice("Lead added and scored.");
      await loadLeads();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add lead");
    }
  };

  const handleQueueFollowUp = async (id: string, channel: "email" | "whatsapp") => {
    setError("");
    try {
      await apiFetch(`/api/leads/${id}/follow-up`, {
        method: "POST",
        body: JSON.stringify({ channel }),
      });
      setNotice(`Follow-up (${channel}) queued in Sentinel for approval.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not queue follow-up");
    }
  };

  const handleOptOut = async (id: string) => {
    setError("");
    try {
      await apiFetch(`/api/leads/${id}/opt-out`, { method: "POST" });
      await loadLeads();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not opt out lead");
    }
  };

  const stages = ["new", "contacted", "qualified", "booked", "won"];

  return (
    <Layout title={leadMaster.name} motive={leadMaster.motive} accentColor={leadMaster.accentColor}>
      <div className="space-y-6">
        {error && <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</div>}
        {notice && <div className="rounded-lg border border-teal-200 bg-teal-50 p-3 text-sm text-teal-800">{notice}</div>}

        {currentWorkspace && (
          <div className="rounded-xl border border-teal-200 bg-teal-50/60 dark:border-teal-800 dark:bg-teal-950/30 p-3 text-xs flex flex-wrap items-center justify-between gap-2">
            <span>
              Public Lead Form:{" "}
              <a href={`/lead-form/${currentWorkspace.slug}`} className="font-mono underline text-teal-700 dark:text-teal-300">
                /lead-form/{currentWorkspace.slug}
              </a>
            </span>
          </div>
        )}

        {canWrite && (
          <form onSubmit={handleAddLead} className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm grid grid-cols-1 sm:grid-cols-5 gap-3">
            <input required value={name} onChange={(e) => setName(e.target.value)} placeholder="Lead name" className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="Email" className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="Phone" className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <input value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Enquiry notes" className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm" />
            <button type="submit" className="rounded-lg bg-[#14B8A6] hover:bg-teal-600 text-white px-4 py-2 text-sm font-medium">Add Lead</button>
          </form>
        )}

        <div className="grid grid-cols-1 md:grid-cols-3 xl:grid-cols-5 gap-3">
          {stages.map((stage) => (
            <div key={stage} className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3 space-y-2.5">
              <div className="flex items-center justify-between text-xs font-bold uppercase tracking-wider text-slate-500">
                <span>{stage}</span>
                <span>{leads.filter((l) => l.stage === stage).length}</span>
              </div>
              {leads
                .filter((l) => l.stage === stage)
                .map((lead) => (
                  <div key={lead.id} className="rounded-xl border border-slate-200 dark:border-slate-800 p-3 space-y-1.5 text-xs">
                    <div className="font-bold text-sm">{lead.name}</div>
                    <div className="text-slate-500">Score: <strong>{lead.score}/100</strong> · {lead.source}</div>
                    {lead.opted_out && <span className="inline-block rounded bg-red-100 text-red-700 px-1.5 py-0.5 text-[10px]">Opted out</span>}
                    {canWrite && !lead.opted_out && (
                      <div className="flex flex-wrap gap-1.5 pt-1">
                        <button onClick={() => handleQueueFollowUp(lead.id, "email")} className="rounded bg-teal-600 text-white px-2 py-0.5 text-[11px]">Email Seq</button>
                        <button onClick={() => handleQueueFollowUp(lead.id, "whatsapp")} className="rounded border border-teal-300 text-teal-700 px-2 py-0.5 text-[11px]">WA (Sim)</button>
                        <button onClick={() => handleOptOut(lead.id)} className="text-red-600 hover:underline text-[11px]">Opt out</button>
                      </div>
                    )}
                  </div>
                ))}
            </div>
          ))}
        </div>
      </div>
    </Layout>
  );
}
