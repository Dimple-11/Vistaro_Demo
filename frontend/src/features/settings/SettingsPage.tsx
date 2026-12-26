import React, { useEffect, useState } from "react";
import { Layout } from "../../components/Layout";
import { apiFetch } from "../../lib/api";
import { useAuth } from "../../lib/auth";

interface Member {
  id: string;
  user_id: string;
  email: string;
  full_name: string;
  role: "owner" | "editor" | "approver" | "viewer";
  created_at: string;
}

export function SettingsPage() {
  const { currentWorkspace, refreshSessionData } = useAuth();
  const [members, setMembers] = useState<Member[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [newWsName, setNewWsName] = useState("");
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteName, setInviteName] = useState("");
  const [inviteRole, setInviteRole] = useState<Member["role"]>("editor");

  const isOwner = currentWorkspace?.role === "owner";

  const loadMembers = async () => {
    setLoading(true);
    try {
      const data = await apiFetch<Member[]>("/api/workspaces/current/members");
      setMembers(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load members");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadMembers();
  }, [currentWorkspace?.id]);

  const handleCreateWorkspace = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      await apiFetch("/api/workspaces", {
        method: "POST",
        body: JSON.stringify({ name: newWsName }),
      });
      setNewWsName("");
      await refreshSessionData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create workspace");
    }
  };

  const handleInvite = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setNotice("");
    try {
      const res = await apiFetch<{ email: string; email_status?: string; is_simulated?: boolean }>(
        "/api/workspaces/current/invites",
        {
          method: "POST",
          body: JSON.stringify({
            email: inviteEmail,
            full_name: inviteName,
            role: inviteRole,
          }),
        }
      );
      setInviteEmail("");
      setInviteName("");
      setNotice(
        `Invitation created for ${res.email}${res.is_simulated ? " (email simulated locally)" : ""}.`
      );
      await loadMembers();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to invite member");
    }
  };

  const handleRoleChange = async (membershipId: string, role: Member["role"]) => {
    setError("");
    try {
      await apiFetch(`/api/workspaces/current/members/${membershipId}`, {
        method: "PATCH",
        body: JSON.stringify({ role }),
      });
      await loadMembers();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update role");
    }
  };

  return (
    <Layout title="Settings & Members" motive="Manage workspaces, team access, and role permissions." accentColor="#1E3A5F">
      <div className="space-y-6 max-w-4xl">
        {error && (
          <div role="alert" className="rounded-lg border border-red-200 bg-red-50 dark:border-red-800 dark:bg-red-950/50 p-3 text-sm text-red-700 dark:text-red-300">
            {error}
          </div>
        )}
        {notice && (
          <div className="rounded-lg border border-teal-200 bg-teal-50 dark:border-teal-800 dark:bg-teal-950/50 p-3 text-sm text-teal-800 dark:text-teal-300">
            {notice}
          </div>
        )}

        {/* Create Workspace */}
        <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm">
          <h2 className="text-base font-bold mb-3">Create a new workspace</h2>
          <form onSubmit={handleCreateWorkspace} className="flex flex-col sm:flex-row gap-3">
            <input
              type="text"
              required
              minLength={2}
              value={newWsName}
              onChange={(e) => setNewWsName(e.target.value)}
              placeholder="e.g. Weekend Coding Bootcamp"
              aria-label="New workspace name"
              className="flex-1 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
            />
            <button
              type="submit"
              className="rounded-lg bg-[#1E3A5F] hover:bg-[#162d4a] text-white px-4 py-2 text-sm font-medium"
            >
              Create workspace
            </button>
          </form>
        </section>

        {/* Members List */}
        <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm">
          <h2 className="text-base font-bold mb-3">Workspace members</h2>
          {loading ? (
            <p className="text-sm text-slate-500">Loading members...</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm text-left">
                <thead className="border-b border-slate-200 dark:border-slate-800 text-xs uppercase text-slate-500">
                  <tr>
                    <th className="py-2 pr-4">Name</th>
                    <th className="py-2 pr-4">Email</th>
                    <th className="py-2">Role</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {members.map((m) => (
                    <tr key={m.id}>
                      <td className="py-2.5 pr-4 font-medium">{m.full_name}</td>
                      <td className="py-2.5 pr-4 text-slate-600 dark:text-slate-400">{m.email}</td>
                      <td className="py-2.5">
                        {isOwner ? (
                          <select
                            aria-label={`Role for ${m.full_name}`}
                            value={m.role}
                            onChange={(e) => handleRoleChange(m.id, e.target.value as Member["role"])}
                            className="rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-2 py-1 text-xs font-medium"
                          >
                            <option value="owner">Owner</option>
                            <option value="editor">Editor</option>
                            <option value="approver">Approver</option>
                            <option value="viewer">Viewer</option>
                          </select>
                        ) : (
                          <span className="capitalize font-medium">{m.role}</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {isOwner && (
            <form onSubmit={handleInvite} className="mt-5 pt-5 border-t border-slate-200 dark:border-slate-800 grid grid-cols-1 sm:grid-cols-4 gap-3">
              <input
                type="text"
                required
                minLength={2}
                value={inviteName}
                onChange={(e) => setInviteName(e.target.value)}
                placeholder="Full name"
                aria-label="Member full name"
                className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
              />
              <input
                type="email"
                required
                value={inviteEmail}
                onChange={(e) => setInviteEmail(e.target.value)}
                placeholder="Email address"
                aria-label="Member email"
                className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
              />
              <select
                value={inviteRole}
                onChange={(e) => setInviteRole(e.target.value as Member["role"])}
                aria-label="Member role"
                className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
              >
                <option value="editor">Editor</option>
                <option value="approver">Approver</option>
                <option value="viewer">Viewer</option>
                <option value="owner">Owner</option>
              </select>
              <button
                type="submit"
                className="rounded-lg bg-[#1E3A5F] hover:bg-[#162d4a] text-white px-4 py-2 text-sm font-medium"
              >
                Add member
              </button>
            </form>
          )}
        </section>
      </div>
    </Layout>
  );
}
