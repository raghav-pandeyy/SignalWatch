"use client";

import React, { useCallback, useEffect, useState } from "react";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { AppShell } from "@/components/AppShell";
import { useAuth } from "@/lib/auth-context";
import { apiRequest } from "@/lib/api";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

interface DashboardSummary {
  total_datasets: number;
  healthy_datasets: number;
  warning_datasets: number;
  critical_datasets: number;
  open_incidents: number;
  critical_incidents: number;
  total_sources: number;
  active_sources: number;
  overall_quality_score: number;
  recent_job_count: number;
  recent_anomaly_count: number;
}

interface DashboardTrends {
  check_history: { date: string; passed: number; failed: number }[];
  incident_severity_distribution: { severity: string; count: number }[];
}

export default function DashboardPage() {
  const { accessToken, activeOrg } = useAuth();
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [trends, setTrends] = useState<DashboardTrends | null>(null);
  const [days, setDays] = useState("14");
  const [error, setError] = useState<string | null>(null);

  const loadDashboard = useCallback(async () => {
    if (!accessToken || !activeOrg) return;
    try {
      const [sum, tr] = await Promise.all([
        apiRequest<DashboardSummary>("/dashboard/summary", {
          token: accessToken,
          organizationId: activeOrg.organization_id,
        }),
        apiRequest<DashboardTrends>(`/dashboard/trends?days=${days}`, {
          token: accessToken,
          organizationId: activeOrg.organization_id,
        }),
      ]);
      setSummary(sum);
      setTrends(tr);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load dashboard.");
    }
  }, [accessToken, activeOrg, days]);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  return (
    <ProtectedRoute>
      <AppShell>
        <div className="max-w-6xl space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <h1 className="text-2xl font-semibold text-slate-900">Observability Overview</h1>
              <p className="text-sm text-slate-600 mt-1">
                Workspace: <span className="font-medium text-slate-900">{activeOrg?.organization_name}</span>
              </p>
            </div>
            <select
              aria-label="Date range"
              value={days}
              onChange={(e) => setDays(e.target.value)}
              className="px-3 py-2 border border-slate-300 rounded-md text-sm bg-white"
            >
              <option value="7">Last 7 days</option>
              <option value="14">Last 14 days</option>
              <option value="30">Last 30 days</option>
            </select>
          </div>

          {error && (
            <div role="alert" className="p-3 rounded-md bg-red-50 border border-red-200 text-sm text-red-700">
              {error}
            </div>
          )}

          {summary && (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              <div className="bg-white border border-slate-200 rounded-lg p-5">
                <div className="text-xs font-medium text-slate-500">Overall Quality Score</div>
                <div className="text-3xl font-semibold text-blue-600 mt-1">
                  {summary.overall_quality_score}%
                </div>
                <div className="text-xs text-slate-500 mt-1">
                  {summary.healthy_datasets}/{summary.total_datasets} datasets healthy
                </div>
              </div>
              <div className="bg-white border border-slate-200 rounded-lg p-5">
                <div className="text-xs font-medium text-slate-500">Open Incidents</div>
                <div className="text-3xl font-semibold text-slate-900 mt-1">
                  {summary.open_incidents}
                </div>
                <div className="text-xs text-red-600 mt-1">
                  {summary.critical_incidents} critical
                </div>
              </div>
              <div className="bg-white border border-slate-200 rounded-lg p-5">
                <div className="text-xs font-medium text-slate-500">Data Sources</div>
                <div className="text-3xl font-semibold text-slate-900 mt-1">
                  {summary.active_sources}/{summary.total_sources}
                </div>
                <div className="text-xs text-slate-500 mt-1">active connections</div>
              </div>
              <div className="bg-white border border-slate-200 rounded-lg p-5">
                <div className="text-xs font-medium text-slate-500">24h Activity</div>
                <div className="text-3xl font-semibold text-slate-900 mt-1">
                  {summary.recent_job_count}
                </div>
                <div className="text-xs text-amber-700 mt-1">
                  {summary.recent_anomaly_count} anomalies detected
                </div>
              </div>
            </div>
          )}

          {trends && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <div className="bg-white border border-slate-200 rounded-lg p-5">
                <h2 className="text-base font-semibold text-slate-900 mb-3">
                  Quality Check Pass / Fail History
                </h2>
                {trends.check_history.length === 0 ? (
                  <p className="text-sm text-slate-500">No quality check runs in selected period.</p>
                ) : (
                  <div className="h-60 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={trends.check_history}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                        <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                        <YAxis tick={{ fontSize: 11 }} />
                        <Tooltip />
                        <Bar dataKey="passed" fill="#10b981" name="Passed" />
                        <Bar dataKey="failed" fill="#ef4444" name="Failed" />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </div>

              <div className="bg-white border border-slate-200 rounded-lg p-5">
                <h2 className="text-base font-semibold text-slate-900 mb-3">
                  Incident Severity Distribution
                </h2>
                <div className="h-60 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={trends.incident_severity_distribution}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="severity" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Bar dataKey="count" fill="#2563eb" name="Incidents" />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>
          )}
        </div>
      </AppShell>
    </ProtectedRoute>
  );
}
