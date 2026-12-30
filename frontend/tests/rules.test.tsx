import React from "react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import RulesPage from "@/app/rules/page";
import { AuthProvider } from "@/lib/auth-context";

describe("Stage 4 Frontend — Quality Rules", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    localStorage.setItem(
      "signalwatch_auth",
      JSON.stringify({ accessToken: "fake-jwt", refreshToken: "fake-ref" })
    );
  });

  it("renders configured quality rules and rule creation form", async () => {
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
              id: "r1",
              dataset_id: "ds1",
              name: "Amount Null Check",
              column_name: "amount",
              rule_type: "null_pct_max",
              config: { max_null_pct: 5 },
              severity: "HIGH",
              is_enabled: true,
            },
          ]),
          { status: 200, headers: { "Content-Type": "application/json" } }
        )
      );

    render(
      <AuthProvider>
        <RulesPage />
      </AuthProvider>
    );

    expect(await screen.findByText("Amount Null Check")).toBeInTheDocument();
    expect(screen.getByText("null_pct_max")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /run/i })).toBeInTheDocument();
  });
});
