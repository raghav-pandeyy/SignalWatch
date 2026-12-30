import React from "react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import IncidentsPage from "@/app/incidents/page";
import { AuthProvider } from "@/lib/auth-context";

describe("Stage 7 Frontend — Incidents", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    localStorage.setItem(
      "signalwatch_auth",
      JSON.stringify({ accessToken: "fake-jwt", refreshToken: "fake-ref" })
    );
  });

  it("renders incidents list with severity and status", async () => {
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
          JSON.stringify([
            {
              id: "inc1",
              category: "SCHEMA_DRIFT",
              severity: "HIGH",
              status: "OPEN",
              title: "Breaking schema drift on Orders",
              affected_metric: "schema_version",
              observed_value: "v2",
              expected_value: "v1",
              occurrence_count: 1,
              last_seen_at: "2026-12-30T00:00:00Z",
            },
          ]),
          { status: 200, headers: { "Content-Type": "application/json" } }
        )
      );

    render(
      <AuthProvider>
        <IncidentsPage />
      </AuthProvider>
    );

    expect(await screen.findByText("Breaking schema drift on Orders")).toBeInTheDocument();
    expect(screen.getByText("SCHEMA_DRIFT")).toBeInTheDocument();
  });
});
