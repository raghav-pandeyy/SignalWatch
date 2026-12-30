"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { AppShell } from "@/components/AppShell";
import { useAuth } from "@/lib/auth-context";
import { apiRequest } from "@/lib/api";

interface Incident {
  id: string;
  category: string;
  severity: string;
  status: string;
  title: string;
  affected_metric: string | null;
  observed_value: string | null;
  expected_value: string | null;
  occurrence_count: number;
  last_seen_at: string;
}

export default function IncidentsPage() {
  const { accessToken, activeOrg } = useAuth();
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [severityFilter, setSeverityFilter] = useState("");
  const [error, setError] = useState<string | null>(null);

  const loadIncidents = useCallback(async () => {
    if (!accessToken || !activeOrg) return;
    const params = new URLSearchParams();
    if (statusFilter) params.set("status", statusFilter);
    if (severityFilter) params.set("severity", severityFilter);
    const qs = params.toString() ? `?${params.toString()}` : "";
    try {
      const list = await apiRequest<Incident[]>(`/incidents${qs}`, {
        token: accessToken,
        organizationId: activeOrg.organization_id,
      });
      setIncidents(list);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load incidents.");
    }
  }, [accessToken, activeOrg, statusFilter, severityFilter]);

  useEffect(() => {
    loadIncidents();
  }, [loadIncidents]);

  return (
    <ProtectedRoute>
      <AppShell>
        <div className="max-w-6xl space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <h1 className="text-2xl font-semibold text-slate-900">Incidents</h1>
              <p className="text-sm text-slate-600 mt-1">
                Deduplicated data quality failures, statistical anomalies, and schema drift alerts.
              </p>
            </div>
            <div className="flex gap-2">
              <select
                aria-label="Filter by status"
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="px-3 py-2 border border-slate-300 rounded-md text-sm bg-white"
              >
                <option value="">All Statuses</option>
                <option value="OPEN">OPEN</option>
                <option value="INVESTIGATING">INVESTIGATING</option>
                <option value="RESOLVED">RESOLVED</option>
                <option value="IGNORED">IGNORED</option>
              </select>
              <select
                aria-label="Filter by severity"
                value={severityFilter}
                onChange={(e) => setSeverityFilter(e.target.value)}
                className="px-3 py-2 border border-slate-300 rounded-md text-sm bg-white"
              >
                <option value="">All Severities</option>
                <option value="CRITICAL">CRITICAL</option>
                <option value="HIGH">HIGH</option>
                <option value="MEDIUM">MEDIUM</option>
                <option value="LOW">LOW</option>
              </select>
            </div>
          </div>

          {error && (
            <div role="alert" className="p-3 rounded-md bg-red-50 border border-red-200 text-sm text-red-700">
              {error}
            </div>
          )}

          <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
            {incidents.length === 0 ? (
              <div className="p-6 text-sm text-slate-500">No incidents match the selected filters.</div>
            ) : (
              <table className="w-full text-sm text-left">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                  <tr>
                    <th className="py-3 px-4 font-medium">Incident</th>
                    <th className="py-3 px-4 font-medium">Category</th>
                    <th className="py-3 px-4 font-medium">Severity</th>
                    <th className="py-3 px-4 font-medium">Status</th>
                    <th className="py-3 px-4 font-medium">Occurrences</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {incidents.map((inc) => (
                    <tr key={inc.id} className="hover:bg-slate-50">
                      <td className="py-3 px-4 font-medium">
                        <Link href={`/incidents/${inc.id}`} className="text-blue-600 hover:underline">
                          {inc.title}
                        </Link>
                      </td>
                      <td className="py-3 px-4 text-xs font-mono text-slate-600">{inc.category}</td>
                      <td className="py-3 px-4">
                        <span
                          className={`text-xs font-medium px-2 py-0.5 rounded-full ${
                            inc.severity === "CRITICAL"
                              ? "bg-red-50 text-red-700"
                              : inc.severity === "HIGH"
                              ? "bg-amber-50 text-amber-800"
                              : "bg-slate-100 text-slate-700"
                          }`}
                        >
                          {inc.severity}
                        </span>
                      </td>
                      <td className="py-3 px-4 text-xs font-medium text-slate-700">{inc.status}</td>
                      <td className="py-3 px-4 text-slate-600">{inc.occurrence_count}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </div>
      </AppShell>
    </ProtectedRoute>
  );
}
