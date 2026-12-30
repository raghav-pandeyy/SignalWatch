import React from "react";
import Link from "next/link";
import { Radio } from "lucide-react";
import { LoginForm } from "@/components/auth/LoginForm";

export default function LoginPage() {
  return (
    <div className="min-h-screen flex items-center justify-center bg-slate-50 px-4">
      <div className="w-full max-w-md bg-white border border-slate-200 rounded-xl shadow-sm p-8">
        <div className="flex items-center gap-2.5 mb-6">
          <div className="h-9 w-9 rounded-lg bg-blue-600 flex items-center justify-center text-white">
            <Radio className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-xl font-semibold text-slate-900">Sign in to SignalWatch</h1>
            <p className="text-xs text-slate-500">Data Observability &amp; Quality Monitoring</p>
          </div>
        </div>

        <LoginForm />

        <p className="mt-6 text-center text-sm text-slate-600">
          Need an organization workspace?{" "}
          <Link href="/register" className="text-blue-600 hover:underline font-medium">
            Create an account
          </Link>
        </p>
      </div>
    </div>
  );
}
