"use client";

import React, { useCallback, useEffect, useState } from "react";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { AppShell } from "@/components/AppShell";
import { useAuth } from "@/lib/auth-context";
import { apiRequest } from "@/lib/api";
import { Play, Power } from "lucide-react";

interface Dataset {
  id: string;
  display_name: string;
}

interface QualityRule {
  id: string;
  dataset_id: string;
  name: string;
  column_name: string | null;
  rule_type: string;
  config: Record<string, unknown>;
  severity: string;
  is_enabled: boolean;
}

interface QualityCheckRun {
  id: string;
  rule_id: string;
  status: string;
  measured_value: string | null;
  expected_value: string | null;
  executed_at: string;
}

export default function RulesPage() {
  const { accessToken, activeOrg } = useAuth();
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [rules, setRules] = useState<QualityRule[]>([]);
  const [lastRun, setLastRun] = useState<QualityCheckRun | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [datasetId, setDatasetId] = useState("");
  const [name, setName] = useState("");
  const [columnName, setColumnName] = useState("");
  const [ruleType, setRuleType] = useState("null_pct_max");
  const [threshold, setThreshold] = useState("5");
  const [severity, setSeverity] = useState("MEDIUM");

  const canWrite = activeOrg?.role === "ADMIN" || activeOrg?.role === "DATA_ENGINEER";

  const loadData = useCallback(async () => {
    if (!accessToken || !activeOrg) return;
    try {
      const [dsList, ruleList] = await Promise.all([
        apiRequest<Dataset[]>("/datasets", {
          token: accessToken,
          organizationId: activeOrg.organization_id,
        }),
        apiRequest<QualityRule[]>("/rules", {
          token: accessToken,
          organizationId: activeOrg.organization_id,
        }),
      ]);
      setDatasets(dsList);
      setRules(ruleList);
      if (dsList.length > 0 && !datasetId) {
        setDatasetId(dsList[0].id);
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load rules.");
    }
  }, [accessToken, activeOrg, datasetId]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const buildConfig = (): Record<string, unknown> => {
    const val = Number(threshold);
    if (ruleType === "null_pct_max") return { max_null_pct: val };
    if (ruleType === "null_count_max") return { max_null_count: val };
    if (ruleType === "row_count_min") return { min_rows: val };
    if (ruleType === "row_count_max") return { max_rows: val };
    return {};
  };

  const handleCreateRule = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!accessToken || !activeOrg || !datasetId) return;
    setError(null);
    try {
      await apiRequest<QualityRule>("/rules", {
        method: "POST",
        token: accessToken,
        organizationId: activeOrg.organization_id,
        body: JSON.stringify({
          dataset_id: datasetId,
          name,
          column_name: columnName || null,
          rule_type: ruleType,
          config: buildConfig(),
          severity,
        }),
      });
      setName("");
      setColumnName("");
      loadData();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to create rule.");
    }
  };

  const handleExecute = async (ruleId: string) => {
    if (!accessToken || !activeOrg) return;
    setError(null);
    try {
      const res = await apiRequest<QualityCheckRun>(`/rules/${ruleId}/execute`, {
        method: "POST",
        token: accessToken,
        organizationId: activeOrg.organization_id,
      });
      setLastRun(res);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Execution failed.");
    }
  };

  const handleToggle = async (rule: QualityRule) => {
    if (!accessToken || !activeOrg) return;
    try {
      await apiRequest(`/rules/${rule.id}`, {
        method: "PATCH",
        token: accessToken,
        organizationId: activeOrg.organization_id,
        body: JSON.stringify({ is_enabled: !rule.is_enabled }),
      });
      loadData();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Unable to update rule.");
    }
  };

  return (
    <ProtectedRoute>
      <AppShell>
        <div className="max-w-6xl space-y-6">
          <div>
            <h1 className="text-2xl font-semibold text-slate-900">Quality Rules</h1>
            <p className="text-sm text-slate-600 mt-1">
              Configure deterministic completeness, uniqueness, validity, volume, freshness, and schema checks.
            </p>
          </div>

          {error && (
            <div role="alert" className="p-3 rounded-md bg-red-50 border border-red-200 text-sm text-red-700">
              {error}
            </div>
          )}

          {lastRun && (
            <div
              className={`p-3 rounded-md border text-sm ${
                lastRun.status === "PASS"
                  ? "bg-emerald-50 border-emerald-200 text-emerald-800"
                  : "bg-red-50 border-red-200 text-red-800"
              }`}
            >
              Last Execution: <strong>{lastRun.status}</strong> (Measured:{" "}
              {lastRun.measured_value ?? "n/a"}, Expected: {lastRun.expected_value ?? "n/a"})
            </div>
          )}

          {canWrite && datasets.length > 0 && (
            <form
              onSubmit={handleCreateRule}
              className="bg-white border border-slate-200 rounded-lg p-5 grid grid-cols-1 md:grid-cols-6 gap-3 items-end"
            >
              <div className="md:col-span-2">
                <label className="block text-xs font-medium text-slate-600 mb-1">Rule Name</label>
                <input
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="e.g. Email Null Rate < 5%"
                  className="w-full px-3 py-2 border border-slate-300 rounded-md text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Dataset</label>
                <select
                  value={datasetId}
                  onChange={(e) => setDatasetId(e.target.value)}
                  className="w-full px-3 py-2 border border-slate-300 rounded-md text-sm"
                >
                  {datasets.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.display_name}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Rule Type</label>
                <select
                  value={ruleType}
                  onChange={(e) => setRuleType(e.target.value)}
                  className="w-full px-3 py-2 border border-slate-300 rounded-md text-sm"
                >
                  <option value="null_pct_max">Max Null %</option>
                  <option value="null_count_max">Max Null Count</option>
                  <option value="unique_column">Unique Column</option>
                  <option value="row_count_min">Min Row Count</option>
                  <option value="row_count_max">Max Row Count</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Column / Threshold</label>
                <div className="flex gap-1">
                  <input
                    value={columnName}
                    onChange={(e) => setColumnName(e.target.value)}
                    placeholder="col"
                    className="w-1/2 px-2 py-2 border border-slate-300 rounded-md text-sm"
                  />
                  <input
                    value={threshold}
                    onChange={(e) => setThreshold(e.target.value)}
                    placeholder="5"
                    className="w-1/2 px-2 py-2 border border-slate-300 rounded-md text-sm"
                  />
                </div>
              </div>
              <div className="flex gap-2">
                <select
                  value={severity}
                  onChange={(e) => setSeverity(e.target.value)}
                  className="px-2 py-2 border border-slate-300 rounded-md text-sm"
                >
                  <option value="LOW">LOW</option>
                  <option value="MEDIUM">MEDIUM</option>
                  <option value="HIGH">HIGH</option>
                  <option value="CRITICAL">CRITICAL</option>
                </select>
                <button
                  type="submit"
                  className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white text-sm font-medium rounded-md"
                >
                  Add
                </button>
              </div>
            </form>
          )}

          <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
            {rules.length === 0 ? (
              <div className="p-6 text-sm text-slate-500">No quality rules configured yet.</div>
            ) : (
              <table className="w-full text-sm text-left">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                  <tr>
                    <th className="py-3 px-4 font-medium">Rule</th>
                    <th className="py-3 px-4 font-medium">Type</th>
                    <th className="py-3 px-4 font-medium">Column</th>
                    <th className="py-3 px-4 font-medium">Severity</th>
                    <th className="py-3 px-4 font-medium">Status</th>
                    {canWrite && <th className="py-3 px-4 font-medium text-right">Actions</th>}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {rules.map((r) => (
                    <tr key={r.id}>
                      <td className="py-3 px-4 font-medium text-slate-900">{r.name}</td>
                      <td className="py-3 px-4 font-mono text-xs text-slate-600">{r.rule_type}</td>
                      <td className="py-3 px-4 font-mono text-xs text-slate-600">
                        {r.column_name ?? "—"}
                      </td>
                      <td className="py-3 px-4 text-xs font-medium">{r.severity}</td>
                      <td className="py-3 px-4 text-xs">
                        {r.is_enabled ? "Enabled" : "Disabled"}
                      </td>
                      {canWrite && (
                        <td className="py-3 px-4 text-right space-x-2">
                          <button
                            type="button"
                            disabled={!r.is_enabled}
                            onClick={() => handleExecute(r.id)}
                            className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium bg-blue-50 text-blue-700 hover:bg-blue-100 disabled:opacity-40 rounded-md"
                          >
                            <Play className="h-3 w-3" /> Run
                          </button>
                          <button
                            type="button"
                            onClick={() => handleToggle(r)}
                            className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium bg-slate-100 hover:bg-slate-200 rounded-md"
                          >
                            <Power className="h-3 w-3" /> {r.is_enabled ? "Disable" : "Enable"}
                          </button>
                        </td>
                      )}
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
