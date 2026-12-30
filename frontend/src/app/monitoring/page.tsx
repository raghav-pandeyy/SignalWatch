"use client";

import React, { useCallback, useEffect, useState } from "react";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { AppShell } from "@/components/AppShell";
import { useAuth } from "@/lib/auth-context";
import { apiRequest } from "@/lib/api";
import { Play, RefreshCw } from "lucide-react";

interface Dataset {
  id: string;
  display_name: string;
}

interface ScheduledJob {
  id: string;
  dataset_id: string;
  job_type: string;
  status: string;
  attempt_count: number;
  started_at: string;
  finished_at: string | null;
  error_message: string | null;
}

export default function MonitoringPage() {
  const { accessToken, activeOrg } = useAuth();
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [runs, setRuns] = useState<ScheduledJob[]>([]);
  const [selectedDatasetId, setSelectedDatasetId] = useState("");
  const [error, setError] = useState<string | null>(null);

  const canWrite = activeOrg?.role === "ADMIN" || activeOrg?.role === "DATA_ENGINEER";

  const loadData = useCallback(async () => {
    if (!accessToken || !activeOrg) return;
    try {
      const [dsList, jobList] = await Promise.all([
        apiRequest<Dataset[]>("/datasets", {
          token: accessToken,
          organizationId: activeOrg.organization_id,
        }),
        apiRequest<ScheduledJob[]>("/monitoring/runs", {
          token: accessToken,
          organizationId: activeOrg.organization_id,
        }),
      ]);
      setDatasets(dsList);
      setRuns(jobList);
      if (dsList.length > 0 && !selectedDatasetId) {
        setSelectedDatasetId(dsList[0].id);
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load monitoring runs.");
    }
  }, [accessToken, activeOrg, selectedDatasetId]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleTrigger = async () => {
    if (!accessToken || !activeOrg || !selectedDatasetId) return;
    setError(null);
    try {
      await apiRequest(`/monitoring/datasets/${selectedDatasetId}/run`, {
        method: "POST",
        token: accessToken,
        organizationId: activeOrg.organization_id,
      });
      loadData();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to enqueue monitoring.");
    }
  };

  return (
    <ProtectedRoute>
      <AppShell>
        <div className="max-w-6xl space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <h1 className="text-2xl font-semibold text-slate-900">Background Monitoring</h1>
              <p className="text-sm text-slate-600 mt-1">
                Scheduled Celery executions, job statuses, and manual monitoring triggers.
              </p>
            </div>
            <div className="flex items-center gap-2">
              {canWrite && datasets.length > 0 && (
                <>
                  <select
                    value={selectedDatasetId}
                    onChange={(e) => setSelectedDatasetId(e.target.value)}
                    className="px-3 py-2 border border-slate-300 rounded-md text-sm bg-white"
                  >
                    {datasets.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.display_name}
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    onClick={handleTrigger}
                    className="inline-flex items-center gap-1.5 px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white text-sm font-medium rounded-md"
                  >
                    <Play className="h-4 w-4" /> Run Now
                  </button>
                </>
              )}
              <button
                type="button"
                onClick={loadData}
                className="inline-flex items-center gap-1.5 px-3 py-2 bg-slate-100 hover:bg-slate-200 text-slate-700 text-sm font-medium rounded-md"
              >
                <RefreshCw className="h-4 w-4" /> Refresh
              </button>
            </div>
          </div>

          {error && (
            <div role="alert" className="p-3 rounded-md bg-red-50 border border-red-200 text-sm text-red-700">
              {error}
            </div>
          )}

          <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
            {runs.length === 0 ? (
              <div className="p-6 text-sm text-slate-500">No monitoring executions recorded yet.</div>
            ) : (
              <table className="w-full text-sm text-left">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                  <tr>
                    <th className="py-3 px-4 font-medium">Job Type</th>
                    <th className="py-3 px-4 font-medium">Status</th>
                    <th className="py-3 px-4 font-medium">Attempts</th>
                    <th className="py-3 px-4 font-medium">Started</th>
                    <th className="py-3 px-4 font-medium">Error</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {runs.map((r) => (
                    <tr key={r.id}>
                      <td className="py-3 px-4 font-medium text-slate-900">{r.job_type}</td>
                      <td className="py-3 px-4">
                        <span
                          className={`text-xs font-medium px-2 py-0.5 rounded-full ${
                            r.status === "COMPLETED"
                              ? "bg-emerald-50 text-emerald-700"
                              : r.status === "FAILED"
                              ? "bg-red-50 text-red-700"
                              : "bg-slate-100 text-slate-700"
                          }`}
                        >
                          {r.status}
                        </span>
                      </td>
                      <td className="py-3 px-4 text-slate-600">{r.attempt_count}</td>
                      <td className="py-3 px-4 text-slate-600">
                        {new Date(r.started_at).toLocaleString()}
                      </td>
                      <td className="py-3 px-4 text-xs text-red-600">{r.error_message ?? "—"}</td>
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
