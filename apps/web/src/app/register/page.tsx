"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Eye, EyeOff } from "lucide-react";
import Link from "next/link";
import React, { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiClientError, apiRequest, type RegisterResponse } from "@/lib/api-client";

const registerSchema = z
  .object({
    full_name: z.string().min(2, "Full name must be at least 2 characters."),
    email: z.string().email("Enter a valid email address."),
    organization_name: z.string().optional(),
    password: z
      .string()
      .min(12, "Password must be at least 12 characters.")
      .regex(/[A-Z]/, "Must include at least one uppercase letter.")
      .regex(/[a-z]/, "Must include at least one lowercase letter.")
      .regex(/[0-9]/, "Must include at least one digit.")
      .regex(/[^A-Za-z0-9\s]/, "Must include at least one special character."),
    confirm_password: z.string().min(1, "Confirm your password."),
    accept_terms: z.literal(true, {
      errorMap: () => ({ message: "You must accept the terms and privacy notice." }),
    }),
  })
  .refine((data) => data.password === data.confirm_password, {
    message: "Passwords do not match.",
    path: ["confirm_password"],
  });

type RegisterFormValues = z.infer<typeof registerSchema>;

function computePasswordStrength(password: string): { label: string; score: number } {
  let score = 0;
  if (password.length >= 12) score += 1;
  if (/[A-Z]/.test(password)) score += 1;
  if (/[a-z]/.test(password)) score += 1;
  if (/[0-9]/.test(password)) score += 1;
  if (/[^A-Za-z0-9\s]/.test(password)) score += 1;
  if (score <= 2) return { label: "Weak", score };
  if (score <= 4) return { label: "Moderate", score };
  return { label: "Strong", score };
}

export default function RegisterPage(): React.ReactElement {
  const [showPassword, setShowPassword] = useState(false);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);
  const [successData, setSuccessData] = useState<RegisterResponse | null>(null);

  const {
    register,
    handleSubmit,
    watch,
    formState: { errors, isSubmitting },
  } = useForm<RegisterFormValues>({
    resolver: zodResolver(registerSchema),
    defaultValues: {
      full_name: "",
      email: "",
      organization_name: "",
      password: "",
      confirm_password: "",
    },
  });

  const passwordVal = watch("password");
  const strength = computePasswordStrength(passwordVal || "");

  const onSubmit = async (values: RegisterFormValues): Promise<void> => {
    setErrorBanner(null);
    try {
      const res = await apiRequest<RegisterResponse>("/api/v1/auth/register", {
        method: "POST",
        skipAuth: true,
        body: JSON.stringify({
          full_name: values.full_name,
          email: values.email,
          password: values.password,
          organization_name: values.organization_name?.trim() || undefined,
        }),
      });
      setSuccessData(res);
    } catch (err) {
      setErrorBanner(
        err instanceof ApiClientError
          ? err.message
          : "Unable to complete registration. Please try again."
      );
    }
  };

  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center px-4 py-12">
      <Card>
        <CardHeader>
          <CardTitle>Create your ContentOS account</CardTitle>
          <p className="text-xs text-muted-foreground">
            Provisions your initial Organization and Main Workspace automatically.
          </p>
        </CardHeader>
        <CardContent className="space-y-4">
          {successData ? (
            <div className="space-y-3 rounded-md border border-emerald-500/30 bg-emerald-500/10 p-4 text-sm">
              <div className="font-medium">Account created</div>
              <p className="text-xs text-muted-foreground">{successData.message}</p>
              <Link href="/verify-email" className="block">
                <Button variant="primary" className="w-full">
                  Continue to Email Verification
                </Button>
              </Link>
              <Link href="/login" className="block text-center text-xs underline">
                Return to Sign in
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
                className="space-y-3.5"
                noValidate
              >
                <div className="space-y-1">
                  <Label htmlFor="full_name">Full name</Label>
                  <Input id="full_name" {...register("full_name")} />
                  {errors.full_name ? (
                    <p className="text-xs text-destructive">{errors.full_name.message}</p>
                  ) : null}
                </div>

                <div className="space-y-1">
                  <Label htmlFor="email">Email</Label>
                  <Input id="email" type="email" autoComplete="email" {...register("email")} />
                  {errors.email ? (
                    <p className="text-xs text-destructive">{errors.email.message}</p>
                  ) : null}
                </div>

                <div className="space-y-1">
                  <Label htmlFor="organization_name">Organization / Studio name (optional)</Label>
                  <Input id="organization_name" {...register("organization_name")} />
                </div>

                <div className="space-y-1">
                  <Label htmlFor="password">Password</Label>
                  <div className="relative">
                    <Input
                      id="password"
                      type={showPassword ? "text" : "password"}
                      autoComplete="new-password"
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
                  <p className="text-xs text-muted-foreground">
                    Strength: <span className="font-medium text-foreground">{strength.label}</span>{" "}
                    (12+ chars, upper, lower, number, symbol)
                  </p>
                  {errors.password ? (
                    <p className="text-xs text-destructive">{errors.password.message}</p>
                  ) : null}
                </div>

                <div className="space-y-1">
                  <Label htmlFor="confirm_password">Confirm password</Label>
                  <Input
                    id="confirm_password"
                    type={showPassword ? "text" : "password"}
                    autoComplete="new-password"
                    {...register("confirm_password")}
                  />
                  {errors.confirm_password ? (
                    <p className="text-xs text-destructive">{errors.confirm_password.message}</p>
                  ) : null}
                </div>

                <label className="flex items-start gap-2 text-xs text-muted-foreground">
                  <input type="checkbox" className="mt-0.5" {...register("accept_terms")} />
                  <span>I acknowledge the ContentOS Terms of Service and Privacy Policy.</span>
                </label>
                {errors.accept_terms ? (
                  <p className="text-xs text-destructive">{errors.accept_terms.message}</p>
                ) : null}

                <Button type="submit" className="w-full" disabled={isSubmitting}>
                  {isSubmitting ? "Creating account..." : "Create account"}
                </Button>
              </form>

              <p className="text-center text-xs text-muted-foreground">
                Already have an account?{" "}
                <Link href="/login" className="font-medium text-foreground underline">
                  Sign in
                </Link>
              </p>
            </>
          )}
        </CardContent>
      </Card>
    </main>
  );
}
