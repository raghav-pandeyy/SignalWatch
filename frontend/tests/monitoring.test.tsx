import React from "react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import MonitoringPage from "@/app/monitoring/page";
import { AuthProvider } from "@/lib/auth-context";

describe("Stage 5 Frontend — Background Monitoring", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    localStorage.setItem(
      "signalwatch_auth",
      JSON.stringify({ accessToken: "fake-jwt", refreshToken: "fake-ref" })
    );
  });

  it("renders monitoring execution history", async () => {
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
              id: "job1",
              dataset_id: "ds1",
              job_type: "SCHEDULED_MONITORING",
              status: "COMPLETED",
              attempt_count: 1,
              started_at: "2026-12-29T12:00:00Z",
              finished_at: "2026-12-29T12:00:03Z",
              error_message: null,
            },
          ]),
          { status: 200, headers: { "Content-Type": "application/json" } }
        )
      );

    render(
      <AuthProvider>
        <MonitoringPage />
      </AuthProvider>
    );

    expect(await screen.findByText("SCHEDULED_MONITORING")).toBeInTheDocument();
    expect(screen.getByText("COMPLETED")).toBeInTheDocument();
  });
});
