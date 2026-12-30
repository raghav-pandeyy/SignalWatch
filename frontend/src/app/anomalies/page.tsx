"use client";

import React, { useCallback, useEffect, useState } from "react";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { AppShell } from "@/components/AppShell";
import { useAuth } from "@/lib/auth-context";
import { apiRequest } from "@/lib/api";
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

interface Dataset {
  id: string;
  display_name: string;
}

interface MetricObservation {
  id: string;
  metric_name: string;
  metric_value: number;
  observed_at: string;
}

interface BaselineSummary {
  count: number;
  established: boolean;
  mean: number;
  std: number;
  median: number;
}

interface Anomaly {
  id: string;
  dataset_id: string;
  metric_name: string;
  column_name: string;
  observed_value: number;
  expected_baseline: number;
  deviation_score: number;
  detection_method: string;
  severity: string;
  detected_at: string;
}

export default function AnomaliesPage() {
  const { accessToken, activeOrg } = useAuth();
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [selectedDatasetId, setSelectedDatasetId] = useState("");
  const [anomalies, setAnomalies] = useState<Anomaly[]>([]);
  const [observations, setObservations] = useState<MetricObservation[]>([]);
  const [baseline, setBaseline] = useState<BaselineSummary | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadAnomalies = useCallback(async () => {
    if (!accessToken || !activeOrg) return;
    try {
      const [dsList, anomList] = await Promise.all([
        apiRequest<Dataset[]>("/datasets", {
          token: accessToken,
          organizationId: activeOrg.organization_id,
        }),
        apiRequest<Anomaly[]>("/anomalies", {
          token: accessToken,
          organizationId: activeOrg.organization_id,
        }),
      ]);
      setDatasets(dsList);
      setAnomalies(anomList);
      if (dsList.length > 0) {
        setSelectedDatasetId((prev) => prev || dsList[0].id);
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load anomalies.");
    }
  }, [accessToken, activeOrg]);

  useEffect(() => {
    loadAnomalies();
  }, [loadAnomalies]);

  useEffect(() => {
    if (!accessToken || !activeOrg || !selectedDatasetId) return;
    apiRequest<{ observations: MetricObservation[]; baseline: BaselineSummary }>(
      `/monitoring/datasets/${selectedDatasetId}/metrics?metric_name=row_count`,
      { token: accessToken, organizationId: activeOrg.organization_id }
    )
      .then((res) => {
        setObservations(res.observations);
        setBaseline(res.baseline);
      })
      .catch(() => {});
  }, [accessToken, activeOrg, selectedDatasetId]);

  const chartData = observations.map((o) => ({
    time: new Date(o.observed_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
    value: o.metric_value,
  }));

  return (
    <ProtectedRoute>
      <AppShell>
        <div className="max-w-6xl space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <h1 className="text-2xl font-semibold text-slate-900">Anomaly Detection</h1>
              <p className="text-sm text-slate-600 mt-1">
                Historical baselines, Z-score / IQR / Isolation Forest deviations, and metric trends.
              </p>
            </div>
            {datasets.length > 0 && (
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
            )}
          </div>

          {error && (
            <div role="alert" className="p-3 rounded-md bg-red-50 border border-red-200 text-sm text-red-700">
              {error}
            </div>
          )}

          {baseline && (
            <div className="bg-white border border-slate-200 rounded-lg p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-base font-semibold text-slate-900">Row Count vs. Baseline</h2>
                <span
                  className={`text-xs font-medium px-2.5 py-1 rounded-full ${
                    baseline.established
                      ? "bg-emerald-50 text-emerald-700"
                      : "bg-amber-50 text-amber-700"
                  }`}
                >
                  {baseline.established
                    ? `Baseline Established (mean=${baseline.mean}, n=${baseline.count})`
                    : `Baseline Not Established (${baseline.count}/7 observations)`}
                </span>
              </div>

              {chartData.length > 0 ? (
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={chartData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="time" tick={{ fontSize: 12 }} />
                      <YAxis tick={{ fontSize: 12 }} />
                      <Tooltip />
                      {baseline.established && (
                        <ReferenceLine
                          y={baseline.mean}
                          stroke="#64748b"
                          strokeDasharray="4 4"
                          label="Baseline"
                        />
                      )}
                      <Line type="monotone" dataKey="value" stroke="#2563eb" strokeWidth={2} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <p className="text-sm text-slate-500">No metric observations recorded yet.</p>
              )}
            </div>
          )}

          <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
            {anomalies.length === 0 ? (
              <div className="p-6 text-sm text-slate-500">No statistical anomalies detected.</div>
            ) : (
              <table className="w-full text-sm text-left">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                  <tr>
                    <th className="py-3 px-4 font-medium">Metric</th>
                    <th className="py-3 px-4 font-medium">Column</th>
                    <th className="py-3 px-4 font-medium">Observed</th>
                    <th className="py-3 px-4 font-medium">Expected Baseline</th>
                    <th className="py-3 px-4 font-medium">Method</th>
                    <th className="py-3 px-4 font-medium">Severity</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {anomalies.map((a) => (
                    <tr key={a.id}>
                      <td className="py-3 px-4 font-medium text-slate-900">{a.metric_name}</td>
                      <td className="py-3 px-4 font-mono text-xs text-slate-600">{a.column_name}</td>
                      <td className="py-3 px-4 text-slate-900">{a.observed_value}</td>
                      <td className="py-3 px-4 text-slate-600">{a.expected_baseline}</td>
                      <td className="py-3 px-4 text-xs font-mono text-slate-600">
                        {a.detection_method}
                      </td>
                      <td className="py-3 px-4">
                        <span className="text-xs font-medium px-2 py-0.5 rounded-full bg-amber-50 text-amber-800">
                          {a.severity}
                        </span>
                      </td>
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
