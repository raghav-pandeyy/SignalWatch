import React from "react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import AnomaliesPage from "@/app/anomalies/page";
import { AuthProvider } from "@/lib/auth-context";

describe("Stage 6 Frontend — Anomaly Detection", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    localStorage.setItem(
      "signalwatch_auth",
      JSON.stringify({ accessToken: "fake-jwt", refreshToken: "fake-ref" })
    );
  });

  it("renders detected anomalies and baseline status", async () => {
    vi.spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            id: "u1",
            email: "eng@acme.io",
            full_name: "Eng User",
            is_active: true,
            created_at: "2026-12-29T00:00:00Z",
            memberships: [
              {
                organization_id: "org1",
                organization_name: "Acme Data",
                organization_slug: "acme-data",
                role: "DATA_ENGINEER",
              },
            ],
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        )
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify([{ id: "ds1", display_name: "Orders Table" }]), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        })
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify([
            {
              id: "anom1",
              dataset_id: "ds1",
              metric_name: "row_count",
              column_name: "__dataset__",
              observed_value: 200,
              expected_baseline: 10000,
              deviation_score: 6.4,
              detection_method: "z_score_and_iqr",
              severity: "CRITICAL",
              detected_at: "2026-12-29T12:00:00Z",
            },
          ]),
          { status: 200, headers: { "Content-Type": "application/json" } }
        )
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            observations: [],
            baseline: { count: 7, established: true, mean: 10000, std: 150, median: 10000 },
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        )
      );

    render(
      <AuthProvider>
        <AnomaliesPage />
      </AuthProvider>
    );

    expect(await screen.findByText("z_score_and_iqr")).toBeInTheDocument();
    expect(await screen.findByText(/Baseline Established/i)).toBeInTheDocument();
    expect(screen.getByText("CRITICAL")).toBeInTheDocument();
  });
});
