"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Eye, EyeOff } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import React, { Suspense, useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiClientError, apiRequest } from "@/lib/api-client";
import { sanitizeRedirectPath, useAuth } from "@/lib/auth-context";

const loginSchema = z.object({
  email: z.string().email("Enter a valid email address."),
  password: z.string().min(1, "Password is required."),
});

type LoginFormValues = z.infer<typeof loginSchema>;

function LoginInner(): React.ReactElement {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { login } = useAuth();
  const [showPassword, setShowPassword] = useState(false);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);
  const [needsVerificationEmail, setNeedsVerificationEmail] = useState<string | null>(null);
  const [resendMessage, setResendMessage] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginFormValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: "", password: "" },
  });

  const onSubmit = async (values: LoginFormValues): Promise<void> => {
    setErrorBanner(null);
    setNeedsVerificationEmail(null);
    setResendMessage(null);
    try {
      await login({ email: values.email, password: values.password });
      const target = sanitizeRedirectPath(searchParams.get("next"));
      router.replace(target);
    } catch (err) {
      if (err instanceof ApiClientError) {
        if (err.status === 403 && err.message.toLowerCase().includes("verification")) {
          setNeedsVerificationEmail(values.email);
        }
        setErrorBanner(err.message);
      } else {
        setErrorBanner("Unable to reach server. Please try again.");
      }
    }
  };

  const handleResendVerification = async (): Promise<void> => {
    if (!needsVerificationEmail) return;
    try {
      const res = await apiRequest<{ message: string }>("/api/v1/auth/resend-verification", {
        method: "POST",
        body: JSON.stringify({ email: needsVerificationEmail }),
        skipAuth: true,
      });
      setResendMessage(res.message);
    } catch (err) {
      setResendMessage(
        err instanceof ApiClientError ? err.message : "Could not resend verification."
      );
    }
  };

  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center px-4 py-12">
      <Card>
        <CardHeader>
          <CardTitle>Sign in to ContentOS</CardTitle>
          <p className="text-xs text-muted-foreground">Nightclub Creator Intelligence &amp; Revenue OS</p>
        </CardHeader>
        <CardContent className="space-y-4">
          {errorBanner ? (
            <div
              role="alert"
              className="rounded-md border border-destructive/30 bg-destructive/10 p-3 text-xs text-destructive"
            >
              <div>{errorBanner}</div>
              {needsVerificationEmail ? (
                <button
                  type="button"
                  onClick={() => void handleResendVerification()}
                  className="mt-2 font-medium underline"
                >
                  Resend verification email
                </button>
              ) : null}
            </div>
          ) : null}

          {resendMessage ? (
            <div className="rounded-md border border-border bg-muted p-3 text-xs">{resendMessage}</div>
          ) : null}

          <form onSubmit={(e) => void handleSubmit(onSubmit)(e)} className="space-y-4" noValidate>
            <div className="space-y-1.5">
              <Label htmlFor="email">Email</Label>
              <Input id="email" type="email" autoComplete="email" {...register("email")} />
              {errors.email ? (
                <p className="text-xs text-destructive">{errors.email.message}</p>
              ) : null}
            </div>

            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <Label htmlFor="password">Password</Label>
                <Link href="/forgot-password" className="text-xs text-muted-foreground underline">
                  Forgot password?
                </Link>
              </div>
              <div className="relative">
                <Input
                  id="password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="current-password"
                  className="pr-10"
                  {...register("password")}
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((prev) => !prev)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  className="absolute right-2.5 top-2 text-muted-foreground"
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
              {errors.password ? (
                <p className="text-xs text-destructive">{errors.password.message}</p>
              ) : null}
            </div>

            <Button type="submit" className="w-full" disabled={isSubmitting}>
              {isSubmitting ? "Signing in..." : "Sign in"}
            </Button>
          </form>

          <p className="text-center text-xs text-muted-foreground">
            New to ContentOS?{" "}
            <Link href="/register" className="font-medium text-foreground underline">
              Create an account
            </Link>
          </p>
        </CardContent>
      </Card>
    </main>
  );
}

export default function LoginPage(): React.ReactElement {
  return (
    <Suspense fallback={<main className="p-8 text-center text-sm">Loading login...</main>}>
      <LoginInner />
    </Suspense>
  );
}
