"use client";

import React, { useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { AppShell } from "@/components/AppShell";
import { useAuth } from "@/lib/auth-context";
import { apiRequest } from "@/lib/api";
import { Sparkles } from "lucide-react";

interface IncidentDetail {
  id: string;
  title: string;
  description: string;
  category: string;
  severity: string;
  status: string;
  affected_metric: string | null;
  observed_value: string | null;
  expected_value: string | null;
  evidence: Record<string, unknown>;
  resolution_notes: string | null;
  comments: { id: string; body: string; created_at: string }[];
}

interface Investigation {
  id: string;
  provider: string;
  model_name: string;
  status: "COMPLETED" | "FAILED";
  error_message: string | null;
  created_at: string;
  structured_report: {
    summary: string;
    confirmed_findings: string[];
    hypotheses: { statement: string; confidence: string; is_hypothesis: boolean }[];
    supporting_evidence: string[];
    recommended_steps: { step_order: number; action: string; rationale: string }[];
    impact_assessment: string | null;
    insufficient_evidence_notes: string[];
  } | null;
}

export default function IncidentDetailPage() {
  const params = useParams<{ id: string }>();
  const { accessToken, activeOrg } = useAuth();
  const [incident, setIncident] = useState<IncidentDetail | null>(null);
  const [investigations, setInvestigations] = useState<Investigation[]>([]);
  const [investigating, setInvestigating] = useState(false);
  const [commentBody, setCommentBody] = useState("");
  const [resolutionNotes, setResolutionNotes] = useState("");
  const [error, setError] = useState<string | null>(null);

  const canWrite = activeOrg?.role === "ADMIN" || activeOrg?.role === "DATA_ENGINEER";

  const loadIncident = useCallback(async () => {
    if (!accessToken || !activeOrg || !params?.id) return;
    try {
      const [data, invs] = await Promise.all([
        apiRequest<IncidentDetail>(`/incidents/${params.id}`, {
          token: accessToken,
          organizationId: activeOrg.organization_id,
        }),
        apiRequest<Investigation[]>(`/incidents/${params.id}/investigations`, {
          token: accessToken,
          organizationId: activeOrg.organization_id,
        }),
      ]);
      setIncident(data);
      setInvestigations(invs);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load incident.");
    }
  }, [accessToken, activeOrg, params?.id]);

  useEffect(() => {
    loadIncident();
  }, [loadIncident]);

  const handleInvestigate = async () => {
    if (!accessToken || !activeOrg || !params?.id) return;
    setInvestigating(true);
    setError(null);
    try {
      const inv = await apiRequest<Investigation>(`/incidents/${params.id}/investigate`, {
        method: "POST",
        token: accessToken,
        organizationId: activeOrg.organization_id,
      });
      setInvestigations((prev) => [inv, ...prev]);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "AI investigation failed.");
    } finally {
      setInvestigating(false);
    }
  };

  const handleStatusChange = async (newStatus: string) => {
    if (!accessToken || !activeOrg || !params?.id) return;
    setError(null);
    try {
      const updated = await apiRequest<IncidentDetail>(`/incidents/${params.id}/status`, {
        method: "PATCH",
        token: accessToken,
        organizationId: activeOrg.organization_id,
        body: JSON.stringify({
          status: newStatus,
          resolution_notes: resolutionNotes || undefined,
        }),
      });
      setIncident(updated);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to update status.");
    }
  };

  const handleAddComment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!accessToken || !activeOrg || !params?.id || !commentBody.trim()) return;
    try {
      await apiRequest(`/incidents/${params.id}/comments`, {
        method: "POST",
        token: accessToken,
        organizationId: activeOrg.organization_id,
        body: JSON.stringify({ body: commentBody }),
      });
      setCommentBody("");
      loadIncident();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to add comment.");
    }
  };

  const latestInv = investigations[0] ?? null;

  return (
    <ProtectedRoute>
      <AppShell>
        <div className="max-w-5xl space-y-6">
          {error && (
            <div role="alert" className="p-3 rounded-md bg-red-50 border border-red-200 text-sm text-red-700">
              {error}
            </div>
          )}

          {incident && (
            <>
              <div className="bg-white border border-slate-200 rounded-lg p-6 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h1 className="text-xl font-semibold text-slate-900">{incident.title}</h1>
                  <div className="flex gap-2">
                    <span className="text-xs font-medium px-2.5 py-1 rounded-full bg-red-50 text-red-700">
                      {incident.severity}
                    </span>
                    <span className="text-xs font-medium px-2.5 py-1 rounded-full bg-slate-100 text-slate-800">
                      {incident.status}
                    </span>
                  </div>
                </div>
                <p className="text-sm text-slate-600">{incident.description}</p>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-2 text-xs">
                  <div className="p-3 bg-slate-50 rounded-md">
                    <div className="text-slate-500">Affected Metric</div>
                    <div className="font-mono font-medium mt-0.5">{incident.affected_metric ?? "—"}</div>
                  </div>
                  <div className="p-3 bg-slate-50 rounded-md">
                    <div className="text-slate-500">Observed</div>
                    <div className="font-mono font-medium mt-0.5">{incident.observed_value ?? "—"}</div>
                  </div>
                  <div className="p-3 bg-slate-50 rounded-md">
                    <div className="text-slate-500">Expected</div>
                    <div className="font-mono font-medium mt-0.5">{incident.expected_value ?? "—"}</div>
                  </div>
                </div>

                {canWrite && (
                  <div className="pt-4 border-t border-slate-100 flex flex-wrap gap-2 items-center">
                    <input
                      value={resolutionNotes}
                      onChange={(e) => setResolutionNotes(e.target.value)}
                      placeholder="Resolution notes (optional)"
                      className="flex-1 min-w-[200px] px-3 py-1.5 border border-slate-300 rounded-md text-sm"
                    />
                    {incident.status === "OPEN" && (
                      <button
                        type="button"
                        onClick={() => handleStatusChange("INVESTIGATING")}
                        className="px-3 py-1.5 text-xs font-medium bg-amber-100 text-amber-900 rounded-md"
                      >
                        Start Investigating
                      </button>
                    )}
                    {(incident.status === "OPEN" || incident.status === "INVESTIGATING") && (
                      <button
                        type="button"
                        onClick={() => handleStatusChange("RESOLVED")}
                        className="px-3 py-1.5 text-xs font-medium bg-emerald-600 text-white rounded-md"
                      >
                        Resolve
                      </button>
                    )}
                  </div>
                )}
              </div>

              {/* AI Investigation Panel */}
              <div className="bg-white border border-slate-200 rounded-lg p-6 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <h2 className="text-base font-semibold text-slate-900 flex items-center gap-2">
                      <Sparkles className="h-4 w-4 text-blue-600" />
                      AI Incident Investigation (Advisory)
                    </h2>
                    <p className="text-xs text-slate-500">
                      Grounded in deterministic metrics and schema diffs. Hypotheses are advisory only.
                    </p>
                  </div>
                  {canWrite && (
                    <button
                      type="button"
                      disabled={investigating}
                      onClick={handleInvestigate}
                      className="px-4 py-2 bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white text-xs font-medium rounded-md"
                    >
                      {investigating
                        ? "Investigating..."
                        : latestInv
                        ? "Retry Investigation"
                        : "Investigate with AI"}
                    </button>
                  )}
                </div>

                {latestInv?.status === "FAILED" && (
                  <div className="p-3 bg-red-50 border border-red-200 rounded-md text-xs text-red-700">
                    Investigation failed ({latestInv.provider}): {latestInv.error_message}
                  </div>
                )}

                {latestInv?.status === "COMPLETED" && latestInv.structured_report && (
                  <div className="space-y-4 text-sm">
                    <div className="p-3 bg-blue-50/60 border border-blue-100 rounded-md text-slate-800">
                      {latestInv.structured_report.summary}
                    </div>
                    <div>
                      <h3 className="text-xs font-semibold uppercase text-slate-500 mb-1">
                        Confirmed Findings
                      </h3>
                      <ul className="list-disc pl-5 space-y-1 text-slate-700">
                        {latestInv.structured_report.confirmed_findings.map((f, i) => (
                          <li key={i}>{f}</li>
                        ))}
                      </ul>
                    </div>
                    <div>
                      <h3 className="text-xs font-semibold uppercase text-slate-500 mb-1">
                        Hypotheses (Unconfirmed)
                      </h3>
                      <ul className="list-disc pl-5 space-y-1 text-slate-700">
                        {latestInv.structured_report.hypotheses.map((h, i) => (
                          <li key={i}>
                            <span className="font-medium text-amber-800">[HYPOTHESIS - {h.confidence}]</span>{" "}
                            {h.statement}
                          </li>
                        ))}
                      </ul>
                    </div>
                    <div>
                      <h3 className="text-xs font-semibold uppercase text-slate-500 mb-1">
                        Recommended Next Steps
                      </h3>
                      <ol className="list-decimal pl-5 space-y-1 text-slate-700">
                        {latestInv.structured_report.recommended_steps.map((s) => (
                          <li key={s.step_order}>
                            <strong>{s.action}</strong> — {s.rationale}
                          </li>
                        ))}
                      </ol>
                    </div>
                  </div>
                )}
              </div>

              <div className="bg-white border border-slate-200 rounded-lg p-6 space-y-4">
                <h2 className="text-base font-semibold text-slate-900">Comments</h2>
                {incident.comments.length === 0 ? (
                  <p className="text-sm text-slate-500">No comments yet.</p>
                ) : (
                  <div className="space-y-2">
                    {incident.comments.map((c) => (
                      <div key={c.id} className="p-3 bg-slate-50 rounded-md text-sm text-slate-800">
                        {c.body}
                      </div>
                    ))}
                  </div>
                )}
                {canWrite && (
                  <form onSubmit={handleAddComment} className="flex gap-2">
                    <input
                      value={commentBody}
                      onChange={(e) => setCommentBody(e.target.value)}
                      placeholder="Add investigation note..."
                      className="flex-1 px-3 py-2 border border-slate-300 rounded-md text-sm"
                    />
                    <button
                      type="submit"
                      className="px-4 py-2 bg-blue-600 text-white text-sm font-medium rounded-md"
                    >
                      Post
                    </button>
                  </form>
                )}
              </div>
            </>
          )}
        </div>
      </AppShell>
    </ProtectedRoute>
  );
}
