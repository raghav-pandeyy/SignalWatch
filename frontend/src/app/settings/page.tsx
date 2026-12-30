"use client";

import React, { useEffect, useState } from "react";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { AppShell } from "@/components/AppShell";
import { useAuth } from "@/lib/auth-context";
import { apiRequest, OrganizationRole } from "@/lib/api";

interface Member {
  user_id: string;
  email: string;
  full_name: string;
  role: OrganizationRole;
  joined_at: string;
}

export default function SettingsPage() {
  const { accessToken, activeOrg } = useAuth();
  const [members, setMembers] = useState<Member[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!accessToken || !activeOrg || activeOrg.role !== "ADMIN") return;
    apiRequest<Member[]>("/organizations/members", {
      token: accessToken,
      organizationId: activeOrg.organization_id,
    })
      .then(setMembers)
      .catch((err) => setError(err.message));
  }, [accessToken, activeOrg]);

  return (
    <ProtectedRoute>
      <AppShell>
        <div className="max-w-4xl space-y-6">
          <div>
            <h1 className="text-2xl font-semibold text-slate-900">Organization Settings</h1>
            <p className="text-sm text-slate-600 mt-1">
              Manage workspace details and role-based access control.
            </p>
          </div>

          <div className="bg-white border border-slate-200 rounded-lg p-6">
            <h2 className="text-base font-semibold text-slate-900 mb-3">Organization Members</h2>
            {activeOrg?.role !== "ADMIN" ? (
              <p className="text-sm text-slate-600">
                Only organization administrators can view and manage member roles.
              </p>
            ) : error ? (
              <p className="text-sm text-red-600">{error}</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm text-left">
                  <thead className="border-b border-slate-200 text-slate-500">
                    <tr>
                      <th className="py-2 pr-4 font-medium">Name</th>
                      <th className="py-2 pr-4 font-medium">Email</th>
                      <th className="py-2 font-medium">Role</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {members.map((m) => (
                      <tr key={m.user_id}>
                        <td className="py-2.5 pr-4 font-medium text-slate-900">{m.full_name}</td>
                        <td className="py-2.5 pr-4 text-slate-600">{m.email}</td>
                        <td className="py-2.5">
                          <span className="px-2 py-0.5 text-xs rounded-full bg-slate-100 text-slate-700 font-medium">
                            {m.role}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      </AppShell>
    </ProtectedRoute>
  );
}
