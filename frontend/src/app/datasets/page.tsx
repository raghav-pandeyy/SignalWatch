"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { AppShell } from "@/components/AppShell";
import { useAuth } from "@/lib/auth-context";
import { apiRequest } from "@/lib/api";

interface Dataset {
  id: string;
  schema_name: string;
  table_name: string;
  display_name: string;
  monitoring_enabled: boolean;
  health_status: string;
  last_profiled_at: string | null;
}

export default function DatasetsPage() {
  const { accessToken, activeOrg } = useAuth();
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!accessToken || !activeOrg) return;
    apiRequest<Dataset[]>("/datasets", {
      token: accessToken,
      organizationId: activeOrg.organization_id,
    })
      .then(setDatasets)
      .catch((err) => setError(err.message));
  }, [accessToken, activeOrg]);

  return (
    <ProtectedRoute>
      <AppShell>
        <div className="max-w-5xl space-y-6">
          <div>
            <h1 className="text-2xl font-semibold text-slate-900">Monitored Datasets</h1>
            <p className="text-sm text-slate-600 mt-1">
              Inspect dataset schemas, profiling history, and monitoring status.
            </p>
          </div>

          {error && (
            <div role="alert" className="p-3 rounded-md bg-red-50 border border-red-200 text-sm text-red-700">
              {error}
            </div>
          )}

          <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
            {datasets.length === 0 ? (
              <div className="p-6 text-sm text-slate-500">
                No datasets selected yet. Connect a data source on the Data Sources page first.
              </div>
            ) : (
              <table className="w-full text-sm text-left">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                  <tr>
                    <th className="py-3 px-4 font-medium">Dataset</th>
                    <th className="py-3 px-4 font-medium">Target</th>
                    <th className="py-3 px-4 font-medium">Monitoring</th>
                    <th className="py-3 px-4 font-medium">Health</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {datasets.map((ds) => (
                    <tr key={ds.id} className="hover:bg-slate-50">
                      <td className="py-3 px-4 font-medium">
                        <Link href={`/datasets/${ds.id}`} className="text-blue-600 hover:underline">
                          {ds.display_name}
                        </Link>
                      </td>
                      <td className="py-3 px-4 text-slate-600">
                        {ds.schema_name}.{ds.table_name}
                      </td>
                      <td className="py-3 px-4">
                        <span className="text-xs font-medium px-2 py-0.5 rounded-full bg-slate-100 text-slate-700">
                          {ds.monitoring_enabled ? "Enabled" : "Paused"}
                        </span>
                      </td>
                      <td className="py-3 px-4 text-slate-700">{ds.health_status}</td>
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
