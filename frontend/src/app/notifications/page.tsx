"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { AppShell } from "@/components/AppShell";
import { useAuth } from "@/lib/auth-context";
import { apiRequest } from "@/lib/api";
import { CheckCheck } from "lucide-react";

interface Notification {
  id: string;
  incident_id: string | null;
  severity: string;
  title: string;
  message: string;
  is_read: boolean;
  created_at: string;
}

export default function NotificationsPage() {
  const { accessToken, activeOrg } = useAuth();
  const [notifications, setNotifications] = useState<Notification[]>([]);
  const [error, setError] = useState<string | null>(null);

  const loadNotifications = useCallback(async () => {
    if (!accessToken || !activeOrg) return;
    try {
      const list = await apiRequest<Notification[]>("/notifications", {
        token: accessToken,
        organizationId: activeOrg.organization_id,
      });
      setNotifications(list);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load notifications.");
    }
  }, [accessToken, activeOrg]);

  useEffect(() => {
    loadNotifications();
  }, [loadNotifications]);

  const handleMarkRead = async (id: string) => {
    if (!accessToken || !activeOrg) return;
    await apiRequest(`/notifications/${id}/read`, {
      method: "PATCH",
      token: accessToken,
      organizationId: activeOrg.organization_id,
    });
    loadNotifications();
  };

  const handleMarkAllRead = async () => {
    if (!accessToken || !activeOrg) return;
    await apiRequest("/notifications/read-all", {
      method: "POST",
      token: accessToken,
      organizationId: activeOrg.organization_id,
    });
    loadNotifications();
  };

  return (
    <ProtectedRoute>
      <AppShell>
        <div className="max-w-4xl space-y-6">
          <div className="flex items-center justify-between gap-4">
            <div>
              <h1 className="text-2xl font-semibold text-slate-900">Notifications</h1>
              <p className="text-sm text-slate-600 mt-1">
                Deduplicated in-app alerts for new data quality, anomaly, and schema drift incidents.
              </p>
            </div>
            {notifications.some((n) => !n.is_read) && (
              <button
                type="button"
                onClick={handleMarkAllRead}
                className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-medium bg-slate-100 hover:bg-slate-200 rounded-md"
              >
                <CheckCheck className="h-4 w-4" /> Mark all read
              </button>
            )}
          </div>

          {error && (
            <div role="alert" className="p-3 rounded-md bg-red-50 border border-red-200 text-sm text-red-700">
              {error}
            </div>
          )}

          <div className="bg-white border border-slate-200 rounded-lg divide-y divide-slate-100">
            {notifications.length === 0 ? (
              <div className="p-6 text-sm text-slate-500">No notifications yet.</div>
            ) : (
              notifications.map((n) => (
                <div
                  key={n.id}
                  className={`p-4 flex items-start justify-between gap-4 ${
                    n.is_read ? "bg-white" : "bg-blue-50/40"
                  }`}
                >
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="text-xs font-medium px-2 py-0.5 rounded-full bg-amber-50 text-amber-800">
                        {n.severity}
                      </span>
                      <span className="font-medium text-sm text-slate-900">{n.title}</span>
                    </div>
                    <p className="text-xs text-slate-600 mt-1">{n.message}</p>
                    {n.incident_id && (
                      <Link
                        href={`/incidents/${n.incident_id}`}
                        className="inline-block text-xs text-blue-600 hover:underline mt-1"
                      >
                        View incident &rarr;
                      </Link>
                    )}
                  </div>
                  {!n.is_read && (
                    <button
                      type="button"
                      onClick={() => handleMarkRead(n.id)}
                      className="text-xs font-medium text-blue-600 hover:underline shrink-0"
                    >
                      Mark read
                    </button>
                  )}
                </div>
              ))
            )}
          </div>
        </div>
      </AppShell>
    </ProtectedRoute>
  );
}
