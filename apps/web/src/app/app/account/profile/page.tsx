"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import React, { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiClientError, apiRequest, type SafeUserInfo } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";

const profileSchema = z.object({
  full_name: z.string().min(2, "Full name must be at least 2 characters."),
  email: z.string().email("Enter a valid email address."),
  timezone: z.string().min(2, "Timezone is required."),
  avatar_url: z.string().optional(),
});

type ProfileFormValues = z.infer<typeof profileSchema>;

export default function ProfilePage(): React.ReactElement {
  const { user, reloadMe } = useAuth();
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<ProfileFormValues>({
    resolver: zodResolver(profileSchema),
    defaultValues: {
      full_name: user?.full_name ?? "",
      email: user?.email ?? "",
      timezone: user?.timezone ?? "UTC",
      avatar_url: user?.avatar_url ?? "",
    },
  });

  useEffect(() => {
    if (user) {
      reset({
        full_name: user.full_name,
        email: user.email,
        timezone: user.timezone,
        avatar_url: user.avatar_url ?? "",
      });
    }
  }, [user, reset]);

  const onSubmit = async (values: ProfileFormValues): Promise<void> => {
    setErrorBanner(null);
    setStatusMessage(null);
    try {
      const updated = await apiRequest<SafeUserInfo>("/api/v1/users/me", {
        method: "PATCH",
        body: JSON.stringify({
          full_name: values.full_name,
          email: values.email,
          timezone: values.timezone,
          avatar_url: values.avatar_url?.trim() ?? "",
        }),
      });
      await reloadMe();
      setStatusMessage(
        updated.is_verified
          ? "Profile updated successfully."
          : "Profile updated. Please verify your new email address."
      );
    } catch (err) {
      setErrorBanner(err instanceof ApiClientError ? err.message : "Failed to update profile.");
    }
  };

  return (
    <div className="max-w-2xl space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold tracking-tight">Account Profile</h1>
          <p className="text-sm text-muted-foreground">Manage your identity and email settings.</p>
        </div>
        <Badge variant={user?.is_verified ? "ok" : "warn"}>
          {user?.is_verified ? "Email Verified" : "Verification Pending"}
        </Badge>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Profile Details</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          {statusMessage ? (
            <div className="rounded-md border border-emerald-500/30 bg-emerald-500/10 p-3 text-xs">
              {statusMessage}
            </div>
          ) : null}
          {errorBanner ? (
            <div
              role="alert"
              className="rounded-md border border-destructive/30 bg-destructive/10 p-3 text-xs text-destructive"
            >
              {errorBanner}
            </div>
          ) : null}

          <form onSubmit={(e) => void handleSubmit(onSubmit)(e)} className="space-y-4" noValidate>
            <div className="space-y-1">
              <Label htmlFor="full_name">Full name</Label>
              <Input id="full_name" {...register("full_name")} />
              {errors.full_name ? (
                <p className="text-xs text-destructive">{errors.full_name.message}</p>
              ) : null}
            </div>

            <div className="space-y-1">
              <Label htmlFor="email">Email (changes require re-verification)</Label>
              <Input id="email" type="email" {...register("email")} />
              {errors.email ? (
                <p className="text-xs text-destructive">{errors.email.message}</p>
              ) : null}
            </div>

            <div className="space-y-1">
              <Label htmlFor="timezone">Timezone</Label>
              <Input id="timezone" {...register("timezone")} />
              {errors.timezone ? (
                <p className="text-xs text-destructive">{errors.timezone.message}</p>
              ) : null}
            </div>

            <div className="space-y-1">
              <Label htmlFor="avatar_url">Avatar URL (optional)</Label>
              <Input id="avatar_url" placeholder="https://..." {...register("avatar_url")} />
            </div>

            <Button type="submit" disabled={isSubmitting}>
              {isSubmitting ? "Saving..." : "Save Profile"}
            </Button>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
