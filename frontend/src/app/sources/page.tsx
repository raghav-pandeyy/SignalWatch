"use client";

import React, { useCallback, useEffect, useState } from "react";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { AppShell } from "@/components/AppShell";
import { useAuth } from "@/lib/auth-context";
import { apiRequest, API_BASE_URL } from "@/lib/api";
import { Database, FileSpreadsheet, Play, Plus, Search } from "lucide-react";

interface DataSource {
  id: string;
  name: string;
  source_type: "POSTGRES" | "CSV";
  connection_config: Record<string, unknown>;
  status: string;
  last_tested_at: string | null;
}

interface DiscoveredTable {
  schema_name: string;
  table_name: string;
  columns: { name: string; data_type: string; is_nullable: boolean }[];
}

export default function SourcesPage() {
  const { accessToken, activeOrg } = useAuth();
  const [sources, setSources] = useState<DataSource[]>([]);
  const [discovered, setDiscovered] = useState<{ sourceId: string; tables: DiscoveredTable[] } | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // PG form
  const [pgName, setPgName] = useState("");
  const [host, setHost] = useState("");
  const [port, setPort] = useState("5432");
  const [database, setDatabase] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");

  // CSV form
  const [csvName, setCsvName] = useState("");
  const [csvFile, setCsvFile] = useState<File | null>(null);

  const canWrite = activeOrg?.role === "ADMIN" || activeOrg?.role === "DATA_ENGINEER";

  const loadSources = useCallback(() => {
    if (!accessToken || !activeOrg) return;
    apiRequest<DataSource[]>("/sources", {
      token: accessToken,
      organizationId: activeOrg.organization_id,
    })
      .then(setSources)
      .catch((err) => setError(err.message));
  }, [accessToken, activeOrg]);

  useEffect(() => {
    loadSources();
  }, [loadSources]);

  const handleRegisterPg = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!accessToken || !activeOrg) return;
    setError(null);
    setMessage(null);
    try {
      await apiRequest<DataSource>("/sources/postgres", {
        method: "POST",
        token: accessToken,
        organizationId: activeOrg.organization_id,
        body: JSON.stringify({
          name: pgName,
          host,
          port: Number(port),
          database,
          username,
          password,
        }),
      });
      setPgName("");
      setHost("");
      setDatabase("");
      setUsername("");
      setPassword("");
      setMessage("PostgreSQL source registered.");
      loadSources();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to register PostgreSQL source.");
    }
  };

  const handleUploadCsv = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!accessToken || !activeOrg || !csvFile) return;
    setError(null);
    setMessage(null);
    const formData = new FormData();
    formData.append("name", csvName);
    formData.append("file", csvFile);
    try {
      const res = await fetch(`${API_BASE_URL}/sources/csv`, {
        method: "POST",
        headers: {
          Authorization: `Bearer ${accessToken}`,
          "X-Organization-ID": activeOrg.organization_id,
        },
        body: formData,
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body?.detail ?? "CSV upload failed.");
      }
      setCsvName("");
      setCsvFile(null);
      setMessage("CSV uploaded and dataset registered.");
      loadSources();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "CSV upload failed.");
    }
  };

  const handleTest = async (sourceId: string) => {
    if (!accessToken || !activeOrg) return;
    setError(null);
    try {
      const res = await apiRequest<{ ok: boolean; message: string }>(`/sources/${sourceId}/test`, {
        method: "POST",
        token: accessToken,
        organizationId: activeOrg.organization_id,
      });
      setMessage(res.message);
      loadSources();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Connection test failed.");
    }
  };

  const handleDiscover = async (sourceId: string) => {
    if (!accessToken || !activeOrg) return;
    setError(null);
    try {
      const tables = await apiRequest<DiscoveredTable[]>(`/sources/${sourceId}/discover`, {
        method: "POST",
        token: accessToken,
        organizationId: activeOrg.organization_id,
      });
      setDiscovered({ sourceId, tables });
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Discovery failed.");
    }
  };

  const handleSelectTable = async (sourceId: string, tbl: DiscoveredTable) => {
    if (!accessToken || !activeOrg) return;
    setError(null);
    try {
      await apiRequest("/datasets", {
        method: "POST",
        token: accessToken,
        organizationId: activeOrg.organization_id,
        body: JSON.stringify({
          data_source_id: sourceId,
          schema_name: tbl.schema_name,
          table_name: tbl.table_name,
          columns_snapshot: tbl.columns,
        }),
      });
      setMessage(`Dataset ${tbl.schema_name}.${tbl.table_name} added to monitoring.`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Unable to select dataset.");
    }
  };

  return (
    <ProtectedRoute>
      <AppShell>
        <div className="max-w-6xl space-y-6">
          <div>
            <h1 className="text-2xl font-semibold text-slate-900">Data Sources</h1>
            <p className="text-sm text-slate-600 mt-1">
              Connect read-only PostgreSQL databases or upload CSV datasets.
            </p>
          </div>

          {message && (
            <div className="p-3 rounded-md bg-emerald-50 border border-emerald-200 text-sm text-emerald-800">
              {message}
            </div>
          )}
          {error && (
            <div role="alert" className="p-3 rounded-md bg-red-50 border border-red-200 text-sm text-red-700">
              {error}
            </div>
          )}

          {canWrite && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <form
                onSubmit={handleRegisterPg}
                className="bg-white border border-slate-200 rounded-lg p-5 space-y-3"
              >
                <div className="flex items-center gap-2 font-semibold text-slate-900">
                  <Database className="h-4 w-4 text-blue-600" />
                  <span>Connect PostgreSQL (Read-Only)</span>
                </div>
                <input
                  required
                  value={pgName}
                  onChange={(e) => setPgName(e.target.value)}
                  placeholder="Source Name (e.g. Prod Replica)"
                  className="w-full px-3 py-2 border border-slate-300 rounded-md text-sm"
                />
                <div className="grid grid-cols-3 gap-2">
                  <input
                    required
                    value={host}
                    onChange={(e) => setHost(e.target.value)}
                    placeholder="Host"
                    className="col-span-2 px-3 py-2 border border-slate-300 rounded-md text-sm"
                  />
                  <input
                    required
                    value={port}
                    onChange={(e) => setPort(e.target.value)}
                    placeholder="5432"
                    className="px-3 py-2 border border-slate-300 rounded-md text-sm"
                  />
                </div>
                <input
                  required
                  value={database}
                  onChange={(e) => setDatabase(e.target.value)}
                  placeholder="Database Name"
                  className="w-full px-3 py-2 border border-slate-300 rounded-md text-sm"
                />
                <div className="grid grid-cols-2 gap-2">
                  <input
                    required
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    placeholder="Read-only Username"
                    className="px-3 py-2 border border-slate-300 rounded-md text-sm"
                  />
                  <input
                    required
                    type="password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="Password"
                    className="px-3 py-2 border border-slate-300 rounded-md text-sm"
                  />
                </div>
                <button
                  type="submit"
                  className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white text-sm font-medium rounded-md"
                >
                  Save PostgreSQL Source
                </button>
              </form>

              <form
                onSubmit={handleUploadCsv}
                className="bg-white border border-slate-200 rounded-lg p-5 space-y-3"
              >
                <div className="flex items-center gap-2 font-semibold text-slate-900">
                  <FileSpreadsheet className="h-4 w-4 text-blue-600" />
                  <span>Upload CSV Dataset</span>
                </div>
                <input
                  required
                  value={csvName}
                  onChange={(e) => setCsvName(e.target.value)}
                  placeholder="Dataset Name (e.g. Daily Orders)"
                  className="w-full px-3 py-2 border border-slate-300 rounded-md text-sm"
                />
                <input
                  required
                  type="file"
                  accept=".csv,text/csv"
                  onChange={(e) => setCsvFile(e.target.files?.[0] ?? null)}
                  className="w-full text-sm text-slate-600"
                />
                <button
                  type="submit"
                  className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white text-sm font-medium rounded-md"
                >
                  Upload &amp; Infer Schema
                </button>
              </form>
            </div>
          )}

          <div className="bg-white border border-slate-200 rounded-lg p-5">
            <h2 className="text-base font-semibold text-slate-900 mb-3">Connected Sources</h2>
            {sources.length === 0 ? (
              <p className="text-sm text-slate-500">No data sources registered yet.</p>
            ) : (
              <div className="divide-y divide-slate-100">
                {sources.map((src) => (
                  <div key={src.id} className="py-3 flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <div className="font-medium text-slate-900">{src.name}</div>
                      <div className="text-xs text-slate-500">
                        {src.source_type} &middot; Status: {src.status}
                      </div>
                    </div>
                    {canWrite && (
                      <div className="flex items-center gap-2">
                        {src.source_type === "POSTGRES" && (
                          <button
                            type="button"
                            onClick={() => handleTest(src.id)}
                            className="inline-flex items-center gap-1 px-3 py-1.5 text-xs font-medium bg-slate-100 hover:bg-slate-200 rounded-md"
                          >
                            <Play className="h-3.5 w-3.5" /> Test
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => handleDiscover(src.id)}
                          className="inline-flex items-center gap-1 px-3 py-1.5 text-xs font-medium bg-blue-50 text-blue-700 hover:bg-blue-100 rounded-md"
                        >
                          <Search className="h-3.5 w-3.5" /> Discover Tables
                        </button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>

          {discovered && (
            <div className="bg-white border border-slate-200 rounded-lg p-5 space-y-3">
              <h2 className="text-base font-semibold text-slate-900">Discovered Tables</h2>
              {discovered.tables.length === 0 ? (
                <p className="text-sm text-slate-500">No user tables discovered.</p>
              ) : (
                <div className="divide-y divide-slate-100">
                  {discovered.tables.map((tbl) => (
                    <div
                      key={`${tbl.schema_name}.${tbl.table_name}`}
                      className="py-2.5 flex items-center justify-between"
                    >
                      <div>
                        <div className="text-sm font-medium text-slate-900">
                          {tbl.schema_name}.{tbl.table_name}
                        </div>
                        <div className="text-xs text-slate-500">{tbl.columns.length} columns</div>
                      </div>
                      <button
                        type="button"
                        onClick={() => handleSelectTable(discovered.sourceId, tbl)}
                        className="inline-flex items-center gap-1 px-3 py-1.5 text-xs font-medium bg-blue-600 text-white hover:bg-blue-700 rounded-md"
                      >
                        <Plus className="h-3.5 w-3.5" /> Monitor Dataset
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      </AppShell>
    </ProtectedRoute>
  );
}
