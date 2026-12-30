import React from "react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";

import { LoginForm } from "@/components/auth/LoginForm";
import { RegisterForm } from "@/components/auth/RegisterForm";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { AppShell } from "@/components/AppShell";
import { AuthProvider } from "@/lib/auth-context";
import { mockReplace } from "./setup";

describe("Stage 1 Frontend — Auth, Protected Routes & Layout", () => {
  beforeEach(() => {
    localStorage.clear();
    mockReplace.mockReset();
    vi.restoreAllMocks();
  });

  it("validates login form inputs before submitting", async () => {
    render(
      <AuthProvider>
        <LoginForm />
      </AuthProvider>
    );

    fireEvent.submit(screen.getByRole("button", { name: /sign in/i }).closest("form")!);

    expect(await screen.findByText(/please enter a valid email address/i)).toBeInTheDocument();
    expect(await screen.findByText(/password is required/i)).toBeInTheDocument();
  });

  it("validates registration form inputs including organization and password length", async () => {
    render(
      <AuthProvider>
        <RegisterForm />
      </AuthProvider>
    );

    fireEvent.input(screen.getByLabelText(/full name/i), { target: { value: "A" } });
    fireEvent.input(screen.getByLabelText(/organization name/i), { target: { value: "X" } });
    fireEvent.input(screen.getByLabelText(/work email/i), { target: { value: "bad-email" } });
    fireEvent.input(screen.getByLabelText(/password/i), { target: { value: "123" } });
    fireEvent.submit(screen.getByRole("button", { name: /create account/i }).closest("form")!);

    expect(await screen.findByText(/full name must be at least 2 characters/i)).toBeInTheDocument();
    expect(await screen.findByText(/organization name must be at least 2 characters/i)).toBeInTheDocument();
    expect(await screen.findByText(/please enter a valid email address/i)).toBeInTheDocument();
    expect(await screen.findByText(/password must be at least 8 characters/i)).toBeInTheDocument();
  });

  it("redirects unauthenticated users away from ProtectedRoute", async () => {
    render(
      <AuthProvider>
        <ProtectedRoute>
          <div>Secret Dashboard</div>
        </ProtectedRoute>
      </AuthProvider>
    );

    await waitFor(() => {
      expect(mockReplace).toHaveBeenCalledWith("/login");
    });
    expect(screen.queryByText("Secret Dashboard")).not.toBeInTheDocument();
  });

  it("renders authenticated state and responsive navigation in AppShell", async () => {
    localStorage.setItem(
      "signalwatch_auth",
      JSON.stringify({ accessToken: "fake-jwt", refreshToken: "fake-ref" })
    );

    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          id: "u1",
          email: "alice@acme.io",
          full_name: "Alice Admin",
          is_active: true,
          created_at: "2026-12-29T00:00:00Z",
          memberships: [
            {
              organization_id: "org1",
              organization_name: "Acme Data",
              organization_slug: "acme-data",
              role: "ADMIN",
            },
          ],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } }
      )
    );

    render(
      <AuthProvider>
        <ProtectedRoute>
          <AppShell>
            <div>Dashboard Body</div>
          </AppShell>
        </ProtectedRoute>
      </AuthProvider>
    );

    expect(await screen.findByText("Dashboard Body")).toBeInTheDocument();
    expect(screen.getByText("Alice Admin")).toBeInTheDocument();
    expect(screen.getByLabelText("Active organization")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Overview" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Data Sources" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Incidents" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Open navigation" })).toBeInTheDocument();
  });
});
