"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import React, { Suspense, useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiClientError, apiRequest, type MessageResponse } from "@/lib/api-client";

const resetSchema = z
  .object({
    token: z.string().min(16, "Valid reset token is required."),
    new_password: z
      .string()
      .min(12, "Password must be at least 12 characters.")
      .regex(/[A-Z]/, "Must include uppercase letter.")
      .regex(/[a-z]/, "Must include lowercase letter.")
      .regex(/[0-9]/, "Must include digit.")
      .regex(/[^A-Za-z0-9\s]/, "Must include special character."),
    confirm_password: z.string().min(1, "Confirm your password."),
  })
  .refine((d) => d.new_password === d.confirm_password, {
    message: "Passwords do not match.",
    path: ["confirm_password"],
  });

type ResetValues = z.infer<typeof resetSchema>;

function ResetPasswordInner(): React.ReactElement {
  const searchParams = useSearchParams();
  const initialToken = searchParams.get("token") ?? "";
  const [doneMessage, setDoneMessage] = useState<string | null>(null);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<ResetValues>({
    resolver: zodResolver(resetSchema),
    defaultValues: { token: initialToken, new_password: "", confirm_password: "" },
  });

  const onSubmit = async (values: ResetValues): Promise<void> => {
    setErrorBanner(null);
    try {
      const res = await apiRequest<MessageResponse>("/api/v1/auth/reset-password", {
        method: "POST",
        skipAuth: true,
        body: JSON.stringify({
          token: values.token,
          new_password: values.new_password,
        }),
      });
      setDoneMessage(res.message);
    } catch (err) {
      setErrorBanner(
        err instanceof ApiClientError ? err.message : "Password reset failed. Token may be expired."
      );
    }
  };

  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center px-4 py-12">
      <Card>
        <CardHeader>
          <CardTitle>Reset Password</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          {doneMessage ? (
            <div className="space-y-3 rounded-md border border-emerald-500/30 bg-emerald-500/10 p-4 text-sm">
              <div>{doneMessage}</div>
              <Link href="/login" className="block">
                <Button className="w-full">Sign in with new password</Button>
              </Link>
            </div>
          ) : (
            <>
              {errorBanner ? (
                <div
                  role="alert"
                  className="rounded-md border border-destructive/30 bg-destructive/10 p-3 text-xs text-destructive"
                >
                  {errorBanner}
                </div>
              ) : null}
              <form
                onSubmit={(e) => void handleSubmit(onSubmit)(e)}
                className="space-y-3"
                noValidate
              >
                <div className="space-y-1">
                  <Label htmlFor="token">Reset token</Label>
                  <Input id="token" {...register("token")} />
                  {errors.token ? (
                    <p className="text-xs text-destructive">{errors.token.message}</p>
                  ) : null}
                </div>
                <div className="space-y-1">
                  <Label htmlFor="new_password">New password</Label>
                  <Input id="new_password" type="password" {...register("new_password")} />
                  {errors.new_password ? (
                    <p className="text-xs text-destructive">{errors.new_password.message}</p>
                  ) : null}
                </div>
                <div className="space-y-1">
                  <Label htmlFor="confirm_password">Confirm new password</Label>
                  <Input id="confirm_password" type="password" {...register("confirm_password")} />
                  {errors.confirm_password ? (
                    <p className="text-xs text-destructive">{errors.confirm_password.message}</p>
                  ) : null}
                </div>
                <Button type="submit" className="w-full" disabled={isSubmitting}>
                  {isSubmitting ? "Resetting..." : "Reset password"}
                </Button>
              </form>
            </>
          )}
        </CardContent>
      </Card>
    </main>
  );
}

export default function ResetPasswordPage(): React.ReactElement {
  return (
    <Suspense fallback={<main className="p-8 text-center text-sm">Loading reset form...</main>}>
      <ResetPasswordInner />
    </Suspense>
  );
}
