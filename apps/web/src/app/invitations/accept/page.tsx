"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import React, { Suspense, useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { type AcceptInvitationResponse, ApiClientError, apiRequest } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";

function AcceptInvitationInner(): React.ReactElement {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { loading, authenticated, reloadMe } = useAuth();
  const tokenFromUrl = searchParams.get("token") ?? "";
  const [token, setToken] = useState(tokenFromUrl);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [accepted, setAccepted] = useState<AcceptInvitationResponse | null>(null);

  const handleAccept = async (e: React.FormEvent): Promise<void> => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const res = await apiRequest<AcceptInvitationResponse>("/api/v1/invitations/accept", {
        method: "POST",
        body: JSON.stringify({ token: token.trim() }),
      });
      await reloadMe();
      setAccepted(res);
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Could not accept invitation."
      );
    } finally {
      setSubmitting(false);
    }
  };

  if (loading) {
    return <main className="p-8 text-center text-sm">Checking session...</main>;
  }

  if (!authenticated) {
    const nextPath = token
      ? `/invitations/accept?token=${encodeURIComponent(token)}`
      : "/invitations/accept";
    return (
      <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center px-4 py-12">
        <Card>
          <CardHeader>
            <CardTitle>Sign in to Accept Invitation</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            <p className="text-muted-foreground">
              You must sign in with the invited email address to accept this organization invitation.
            </p>
            <Link href={`/login?next=${encodeURIComponent(nextPath)}`} className="block">
              <Button className="w-full">Sign in to Continue</Button>
            </Link>
            <Link href="/register" className="block text-center text-xs underline">
              Create an account first
            </Link>
          </CardContent>
        </Card>
      </main>
    );
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center px-4 py-12">
      <Card>
        <CardHeader>
          <CardTitle>Accept Team Invitation</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4 text-sm">
          {accepted ? (
            <div className="space-y-3 rounded-md border border-emerald-500/30 bg-emerald-500/10 p-4">
              <div className="font-medium">Invitation accepted</div>
              <p className="text-xs text-muted-foreground">
                Joined with organization role: {accepted.organization_role}
              </p>
              <Button className="w-full" onClick={() => router.push("/app")}>
                Go to Workspace
              </Button>
            </div>
          ) : (
            <>
              {error ? (
                <div
                  role="alert"
                  className="rounded-md border border-destructive/30 bg-destructive/10 p-3 text-xs text-destructive"
                >
                  {error}
                </div>
              ) : null}
              <form onSubmit={(e) => void handleAccept(e)} className="space-y-3">
                <div className="space-y-1">
                  <Label htmlFor="invite_token">Invitation token</Label>
                  <Input
                    id="invite_token"
                    value={token}
                    onChange={(e) => setToken(e.target.value)}
                    placeholder="Paste invitation token"
                  />
                </div>
                <Button type="submit" className="w-full" disabled={submitting || !token.trim()}>
                  {submitting ? "Accepting..." : "Accept Invitation"}
                </Button>
              </form>
            </>
          )}
        </CardContent>
      </Card>
    </main>
  );
}

export default function AcceptInvitationPage(): React.ReactElement {
  return (
    <Suspense fallback={<main className="p-8 text-center text-sm">Loading invitation...</main>}>
      <AcceptInvitationInner />
    </Suspense>
  );
}
