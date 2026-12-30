"use client";

import React, { useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { AppShell } from "@/components/AppShell";
import { useAuth } from "@/lib/auth-context";
import { apiRequest } from "@/lib/api";
import { Play } from "lucide-react";

interface Dataset {
  id: string;
  schema_name: string;
  table_name: string;
  display_name: string;
  monitoring_enabled: boolean;
  health_status: string;
}

interface SchemaVersion {
  id: string;
  version_number: number;
  columns_snapshot: { name: string; data_type: string; is_nullable: boolean }[];
}

interface ColumnProfile {
  id: string;
  column_name: string;
  inferred_type: string;
  native_type: string;
  null_count: number;
  null_percentage: number;
  distinct_count: number;
  duplicate_percentage: number;
  numeric_stats: Record<string, unknown> | null;
  top_values: { value: string; count: number }[] | null;
}

interface ProfilingRun {
  id: string;
  status: string;
  row_count: number;
  column_count: number;
  size_bytes: number | null;
  started_at: string;
  completed_at: string | null;
  column_profiles?: ColumnProfile[];
}

export default function DatasetDetailPage() {
  const params = useParams<{ id: string }>();
  const { accessToken, activeOrg } = useAuth();
  const [dataset, setDataset] = useState<Dataset | null>(null);
  const [schema, setSchema] = useState<SchemaVersion | null>(null);
  const [runs, setRuns] = useState<ProfilingRun[]>([]);
  const [selectedRun, setSelectedRun] = useState<ProfilingRun | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const canWrite = activeOrg?.role === "ADMIN" || activeOrg?.role === "DATA_ENGINEER";

  const loadData = useCallback(async () => {
    if (!accessToken || !activeOrg || !params?.id) return;
    try {
      const [ds, sv, profileRuns] = await Promise.all([
        apiRequest<Dataset>(`/datasets/${params.id}`, {
          token: accessToken,
          organizationId: activeOrg.organization_id,
        }),
        apiRequest<SchemaVersion>(`/datasets/${params.id}/schema`, {
          token: accessToken,
          organizationId: activeOrg.organization_id,
        }),
        apiRequest<ProfilingRun[]>(`/datasets/${params.id}/profiles`, {
          token: accessToken,
          organizationId: activeOrg.organization_id,
        }),
      ]);
      setDataset(ds);
      setSchema(sv);
      setRuns(profileRuns);
      if (profileRuns.length > 0) {
        const detail = await apiRequest<ProfilingRun>(
          `/datasets/${params.id}/profiles/${profileRuns[0].id}`,
          { token: accessToken, organizationId: activeOrg.organization_id }
        );
        setSelectedRun(detail);
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load dataset.");
    }
  }, [accessToken, activeOrg, params?.id]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleRunProfile = async () => {
    if (!accessToken || !activeOrg || !params?.id) return;
    setRunning(true);
    setError(null);
    try {
      const detail = await apiRequest<ProfilingRun>(`/datasets/${params.id}/profile`, {
        method: "POST",
        token: accessToken,
        organizationId: activeOrg.organization_id,
      });
      setSelectedRun(detail);
      setRuns((prev) => [detail, ...prev]);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Profiling failed.");
    } finally {
      setRunning(false);
    }
  };

  return (
    <ProtectedRoute>
      <AppShell>
        <div className="max-w-6xl space-y-6">
          {error && (
            <div role="alert" className="p-3 rounded-md bg-red-50 border border-red-200 text-sm text-red-700">
              {error}
            </div>
          )}

          {dataset && (
            <>
              <div className="flex flex-wrap items-center justify-between gap-4">
                <div>
                  <h1 className="text-2xl font-semibold text-slate-900">{dataset.display_name}</h1>
                  <p className="text-sm text-slate-600 mt-1">
                    {dataset.schema_name}.{dataset.table_name} &middot; Health: {dataset.health_status}
                  </p>
                </div>
                {canWrite && (
                  <button
                    type="button"
                    disabled={running}
                    onClick={handleRunProfile}
                    className="inline-flex items-center gap-2 px-4 py-2 bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white text-sm font-medium rounded-md"
                  >
                    <Play className="h-4 w-4" />
                    {running ? "Profiling..." : "Run Profile"}
                  </button>
                )}
              </div>

              {selectedRun && (
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                  <div className="bg-white border border-slate-200 rounded-lg p-4">
                    <div className="text-xs text-slate-500">Row Count</div>
                    <div className="text-2xl font-semibold text-slate-900 mt-1">
                      {selectedRun.row_count.toLocaleString()}
                    </div>
                  </div>
                  <div className="bg-white border border-slate-200 rounded-lg p-4">
                    <div className="text-xs text-slate-500">Column Count</div>
                    <div className="text-2xl font-semibold text-slate-900 mt-1">
                      {selectedRun.column_count}
                    </div>
                  </div>
                  <div className="bg-white border border-slate-200 rounded-lg p-4">
                    <div className="text-xs text-slate-500">Historical Runs</div>
                    <div className="text-2xl font-semibold text-slate-900 mt-1">{runs.length}</div>
                  </div>
                </div>
              )}

              {selectedRun?.column_profiles && (
                <div className="bg-white border border-slate-200 rounded-lg p-5 overflow-x-auto">
                  <h2 className="text-base font-semibold text-slate-900 mb-3">
                    Column Statistics
                  </h2>
                  <table className="w-full text-sm text-left">
                    <thead className="border-b border-slate-200 text-slate-500">
                      <tr>
                        <th className="py-2 pr-4 font-medium">Column</th>
                        <th className="py-2 pr-4 font-medium">Type</th>
                        <th className="py-2 pr-4 font-medium">NULL %</th>
                        <th className="py-2 pr-4 font-medium">Distinct</th>
                        <th className="py-2 pr-4 font-medium">Dup %</th>
                        <th className="py-2 font-medium">Distribution / Summary</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {selectedRun.column_profiles.map((col) => (
                        <tr key={col.id}>
                          <td className="py-2.5 pr-4 font-mono text-slate-900">{col.column_name}</td>
                          <td className="py-2.5 pr-4 text-slate-600">{col.inferred_type}</td>
                          <td className="py-2.5 pr-4 text-slate-700">{col.null_percentage}%</td>
                          <td className="py-2.5 pr-4 text-slate-700">{col.distinct_count}</td>
                          <td className="py-2.5 pr-4 text-slate-700">{col.duplicate_percentage}%</td>
                          <td className="py-2.5 text-xs text-slate-600">
                            {col.numeric_stats && "mean" in col.numeric_stats
                              ? `min=${String(col.numeric_stats.min)}, max=${String(col.numeric_stats.max)}, mean=${String(col.numeric_stats.mean)}`
                              : col.top_values && col.top_values.length > 0
                              ? `top: ${col.top_values[0].value} (${col.top_values[0].count})`
                              : "—"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              <div className="bg-white border border-slate-200 rounded-lg p-5">
                <h2 className="text-base font-semibold text-slate-900 mb-3">
                  Schema (Version {schema?.version_number ?? 1})
                </h2>
                <table className="w-full text-sm text-left">
                  <thead className="border-b border-slate-200 text-slate-500">
                    <tr>
                      <th className="py-2 pr-4 font-medium">Column</th>
                      <th className="py-2 pr-4 font-medium">Type</th>
                      <th className="py-2 font-medium">Nullable</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {(schema?.columns_snapshot ?? []).map((col) => (
                      <tr key={col.name}>
                        <td className="py-2 pr-4 font-mono text-slate-900">{col.name}</td>
                        <td className="py-2 pr-4 text-slate-600">{col.data_type}</td>
                        <td className="py-2 text-slate-600">{col.is_nullable ? "YES" : "NO"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </div>
      </AppShell>
    </ProtectedRoute>
  );
}
