import React from "react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import DatasetDetailPage from "@/app/datasets/[id]/page";
import { AuthProvider } from "@/lib/auth-context";

vi.mock("next/navigation", async () => {
  const actual = await vi.importActual<typeof import("next/navigation")>("next/navigation");
  return {
    ...actual,
    useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
    usePathname: () => "/datasets/ds1",
    useParams: () => ({ id: "ds1" }),
  };
});

describe("Stage 3 Frontend — Dataset Profiling View", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    localStorage.setItem(
      "signalwatch_auth",
      JSON.stringify({ accessToken: "fake-jwt", refreshToken: "fake-ref" })
    );
  });

  it("renders profiling summary and column statistics", async () => {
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
            id: "ds1",
            schema_name: "public",
            table_name: "orders",
            display_name: "Orders Table",
            monitoring_enabled: true,
            health_status: "HEALTHY",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        )
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            id: "sv1",
            version_number: 1,
            columns_snapshot: [{ name: "amount", data_type: "numeric", is_nullable: false }],
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        )
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify([
            {
              id: "run1",
              status: "COMPLETED",
              row_count: 1500,
              column_count: 1,
              size_bytes: 4096,
              started_at: "2026-12-29T00:00:00Z",
              completed_at: "2026-12-29T00:00:01Z",
            },
          ]),
          { status: 200, headers: { "Content-Type": "application/json" } }
        )
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            id: "run1",
            status: "COMPLETED",
            row_count: 1500,
            column_count: 1,
            size_bytes: 4096,
            started_at: "2026-12-29T00:00:00Z",
            completed_at: "2026-12-29T00:00:01Z",
            column_profiles: [
              {
                id: "cp1",
                column_name: "amount",
                inferred_type: "numeric",
                native_type: "numeric",
                null_count: 0,
                null_percentage: 0,
                distinct_count: 250,
                duplicate_percentage: 83.33,
                numeric_stats: { min: 5, max: 500, mean: 92.5 },
                top_values: null,
              },
            ],
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        )
      );

    render(
      <AuthProvider>
        <DatasetDetailPage />
      </AuthProvider>
    );

    expect(await screen.findByText("Column Statistics")).toBeInTheDocument();
    expect(screen.getByText("1,500")).toBeInTheDocument();
    expect(screen.getByText(/mean=92.5/)).toBeInTheDocument();
  });
});
