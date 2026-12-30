import React from "react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import DashboardPage from "@/app/dashboard/page";
import NotificationsPage from "@/app/notifications/page";
import { AuthProvider } from "@/lib/auth-context";

describe("Stage 9 Frontend — Dashboard & Notifications", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    localStorage.setItem(
      "signalwatch_auth",
      JSON.stringify({ accessToken: "fake-jwt", refreshToken: "fake-ref" })
    );
  });

  it("renders real backend KPIs and quality score on Dashboard", async () => {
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
        new Response(
          JSON.stringify({
            total_datasets: 4,
            healthy_datasets: 3,
            warning_datasets: 1,
            critical_datasets: 0,
            open_incidents: 1,
            critical_incidents: 0,
            total_sources: 2,
            active_sources: 2,
            overall_quality_score: 91.5,
            recent_job_count: 12,
            recent_anomaly_count: 1,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        )
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            check_history: [{ date: "2026-12-29", passed: 10, failed: 1 }],
            incident_severity_distribution: [{ severity: "HIGH", count: 1 }],
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        )
      );

    render(
      <AuthProvider>
        <DashboardPage />
      </AuthProvider>
    );

    expect(await screen.findByText("91.5%")).toBeInTheDocument();
    expect(screen.getByText(/3\/4 datasets healthy/i)).toBeInTheDocument();
  });

  it("renders in-app notifications list", async () => {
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
                role: "VIEWER",
              },
            ],
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        )
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify([
            {
              id: "n1",
              incident_id: "inc1",
              severity: "CRITICAL",
              title: "Rule failed: Min Rows",
              message: "Row count dropped below threshold.",
              is_read: false,
              created_at: "2026-12-30T00:00:00Z",
            },
          ]),
          { status: 200, headers: { "Content-Type": "application/json" } }
        )
      );

    render(
      <AuthProvider>
        <NotificationsPage />
      </AuthProvider>
    );

    expect(await screen.findByText("Rule failed: Min Rows")).toBeInTheDocument();
    expect(screen.getByText("Mark read")).toBeInTheDocument();
  });
});
