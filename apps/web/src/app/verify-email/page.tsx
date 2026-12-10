"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import React, { Suspense, useCallback, useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiClientError, apiRequest, type MessageResponse } from "@/lib/api-client";

function VerifyEmailInner(): React.ReactElement {
  const searchParams = useSearchParams();
  const tokenFromUrl = searchParams.get("token") ?? "";
  const [tokenInput, setTokenInput] = useState(tokenFromUrl);
  const [statusState, setStatusState] = useState<
    "idle" | "verifying" | "verified" | "error"
  >(tokenFromUrl ? "verifying" : "idle");
  const [message, setMessage] = useState<string>("");
  const [resendEmail, setResendEmail] = useState("");
  const [resendStatus, setResendStatus] = useState<string | null>(null);

  const verify = useCallback(async (token: string) => {
    setStatusState("verifying");
    setMessage("");
    try {
      const res = await apiRequest<MessageResponse>("/api/v1/auth/verify-email", {
        method: "POST",
        skipAuth: true,
        body: JSON.stringify({ token }),
      });
      setStatusState("verified");
      setMessage(res.message);
    } catch (err) {
      setStatusState("error");
      setMessage(
        err instanceof ApiClientError ? err.message : "Verification failed. Token may be invalid."
      );
    }
  }, []);

  useEffect(() => {
    if (tokenFromUrl) {
      void verify(tokenFromUrl);
    }
  }, [tokenFromUrl, verify]);

  const handleResend = async (e: React.FormEvent): Promise<void> => {
    e.preventDefault();
    setResendStatus(null);
    try {
      const res = await apiRequest<MessageResponse>("/api/v1/auth/resend-verification", {
        method: "POST",
        skipAuth: true,
        body: JSON.stringify({ email: resendEmail }),
      });
      setResendStatus(res.message);
    } catch (err) {
      setResendStatus(err instanceof ApiClientError ? err.message : "Failed to resend.");
    }
  };

  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center px-4 py-12">
      <Card>
        <CardHeader>
          <CardTitle>Verify Email Address</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4 text-sm">
          {statusState === "verifying" ? (
            <div role="status">Verifying your email token...</div>
          ) : null}

          {statusState === "verified" ? (
            <div className="space-y-3 rounded-md border border-emerald-500/30 bg-emerald-500/10 p-4">
              <div className="font-medium">{message}</div>
              <Link href="/login" className="block">
                <Button className="w-full">Proceed to Sign in</Button>
              </Link>
            </div>
          ) : null}

          {statusState === "error" ? (
            <div
              role="alert"
              className="rounded-md border border-destructive/30 bg-destructive/10 p-3 text-xs text-destructive"
            >
              {message}
            </div>
          ) : null}

          {statusState !== "verified" ? (
            <div className="space-y-3">
              <div className="space-y-1">
                <Label htmlFor="verify_token">Verification token</Label>
                <Input
                  id="verify_token"
                  value={tokenInput}
                  onChange={(e) => setTokenInput(e.target.value)}
                  placeholder="Paste verification token"
                />
              </div>
              <Button
                className="w-full"
                disabled={!tokenInput.trim() || statusState === "verifying"}
                onClick={() => void verify(tokenInput.trim())}
              >
                Verify Email
              </Button>

              <form onSubmit={(e) => void handleResend(e)} className="space-y-2 border-t border-border pt-4">
                <Label htmlFor="resend_email">Resend verification link</Label>
                <div className="flex gap-2">
                  <Input
                    id="resend_email"
                    type="email"
                    value={resendEmail}
                    onChange={(e) => setResendEmail(e.target.value)}
                    placeholder="you@example.com"
                  />
                  <Button type="submit" variant="outline">
                    Resend
                  </Button>
                </div>
                {resendStatus ? <p className="text-xs text-muted-foreground">{resendStatus}</p> : null}
              </form>
            </div>
          ) : null}
        </CardContent>
      </Card>
    </main>
  );
}

export default function VerifyEmailPage(): React.ReactElement {
  return (
    <Suspense fallback={<main className="p-8 text-center text-sm">Loading verification...</main>}>
      <VerifyEmailInner />
    </Suspense>
  );
}
