import React from "react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import SourcesPage from "@/app/sources/page";
import DatasetsPage from "@/app/datasets/page";
import { AuthProvider } from "@/lib/auth-context";

describe("Stage 2 Frontend — Sources & Datasets", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    localStorage.setItem(
      "signalwatch_auth",
      JSON.stringify({ accessToken: "fake-jwt", refreshToken: "fake-ref" })
    );
  });

  it("renders Data Sources page with PG and CSV forms for DATA_ENGINEER/ADMIN", async () => {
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
        new Response(JSON.stringify([]), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        })
      );

    render(
      <AuthProvider>
        <SourcesPage />
      </AuthProvider>
    );

    expect(await screen.findByText(/Connect PostgreSQL \(Read-Only\)/i)).toBeInTheDocument();
    expect(screen.getByText(/^Upload CSV Dataset$/)).toBeInTheDocument();
  });

  it("renders Monitored Datasets list from API", async () => {
    vi.spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            id: "u1",
            email: "viewer@acme.io",
            full_name: "Viewer User",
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
              id: "ds1",
              schema_name: "public",
              table_name: "orders",
              display_name: "Orders Table",
              monitoring_enabled: true,
              health_status: "UNKNOWN",
              last_profiled_at: null,
            },
          ]),
          { status: 200, headers: { "Content-Type": "application/json" } }
        )
      );

    render(
      <AuthProvider>
        <DatasetsPage />
      </AuthProvider>
    );

    expect(await screen.findByText("Orders Table")).toBeInTheDocument();
    expect(screen.getByText("public.orders")).toBeInTheDocument();
  });
});
