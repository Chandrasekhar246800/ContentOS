"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import React, { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiClientError, apiRequest, type MessageResponse } from "@/lib/api-client";

const forgotSchema = z.object({
  email: z.string().email("Enter a valid email address."),
});

type ForgotValues = z.infer<typeof forgotSchema>;

export default function ForgotPasswordPage(): React.ReactElement {
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<ForgotValues>({ resolver: zodResolver(forgotSchema) });

  const onSubmit = async (values: ForgotValues): Promise<void> => {
    setErrorMessage(null);
    setStatusMessage(null);
    try {
      const res = await apiRequest<MessageResponse>("/api/v1/auth/forgot-password", {
        method: "POST",
        skipAuth: true,
        body: JSON.stringify(values),
      });
      setStatusMessage(res.message);
    } catch (err) {
      setErrorMessage(
        err instanceof ApiClientError ? err.message : "Unable to process request right now."
      );
    }
  };

  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center px-4 py-12">
      <Card>
        <CardHeader>
          <CardTitle>Forgot Password</CardTitle>
          <p className="text-xs text-muted-foreground">
            Enter your email address to receive password reset instructions.
          </p>
        </CardHeader>
        <CardContent className="space-y-4">
          {statusMessage ? (
            <div className="rounded-md border border-emerald-500/30 bg-emerald-500/10 p-3 text-xs">
              {statusMessage}
            </div>
          ) : null}
          {errorMessage ? (
            <div
              role="alert"
              className="rounded-md border border-destructive/30 bg-destructive/10 p-3 text-xs text-destructive"
            >
              {errorMessage}
            </div>
          ) : null}

          <form onSubmit={(e) => void handleSubmit(onSubmit)(e)} className="space-y-3" noValidate>
            <div className="space-y-1">
              <Label htmlFor="email">Email</Label>
              <Input id="email" type="email" {...register("email")} />
              {errors.email ? (
                <p className="text-xs text-destructive">{errors.email.message}</p>
              ) : null}
            </div>
            <Button type="submit" className="w-full" disabled={isSubmitting}>
              {isSubmitting ? "Submitting..." : "Send reset instructions"}
            </Button>
          </form>

          <p className="text-center text-xs text-muted-foreground">
            <Link href="/login" className="underline">
              Back to Sign in
            </Link>
          </p>
        </CardContent>
      </Card>
    </main>
  );
}
