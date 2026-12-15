"use client";

import { X } from "lucide-react";
import React, { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

interface TagInputProps {
  id: string;
  label: string;
  values: string[];
  onChange: (next: string[]) => void;
  placeholder?: string;
  helperText?: string;
  maxItems?: number;
  error?: string;
  suggestions?: string[];
}

export function TagInput({
  id,
  label,
  values,
  onChange,
  placeholder = "Type and press Enter...",
  helperText,
  maxItems = 30,
  error,
  suggestions = [],
}: TagInputProps): React.ReactElement {
  const [draft, setDraft] = useState("");

  function addTag(raw: string): void {
    const trimmed = raw.trim();
    if (!trimmed) return;
    if (values.length >= maxItems) return;
    const exists = values.some((item) => item.toLowerCase() === trimmed.toLowerCase());
    if (!exists) {
      onChange([...values, trimmed]);
    }
    setDraft("");
  }

  function removeTag(index: number): void {
    onChange(values.filter((_, i) => i !== index));
  }

  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between gap-2">
        <label htmlFor={id} className="text-sm font-medium">
          {label}
        </label>
        <span className="text-xs text-muted-foreground">
          {values.length}/{maxItems}
        </span>
      </div>

      <div className="flex gap-2">
        <input
          id={id}
          type="text"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" || e.key === ",") {
              e.preventDefault();
              addTag(draft);
            }
          }}
          placeholder={placeholder}
          disabled={values.length >= maxItems}
          className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-50"
        />
        <Button
          type="button"
          variant="outline"
          disabled={!draft.trim() || values.length >= maxItems}
          onClick={() => addTag(draft)}
        >
          Add
        </Button>
      </div>

      {helperText && <p className="text-xs text-muted-foreground">{helperText}</p>}

      {suggestions.length > 0 && (
        <div className="flex flex-wrap gap-1.5 pt-1">
          {suggestions.map((item) => {
            const active = values.some((v) => v.toLowerCase() === item.toLowerCase());
            return (
              <button
                key={item}
                type="button"
                disabled={active || values.length >= maxItems}
                onClick={() => addTag(item)}
                className="rounded-md border border-border px-2 py-0.5 text-xs text-muted-foreground transition-colors hover:bg-muted disabled:opacity-40"
              >
                + {item}
              </button>
            );
          })}
        </div>
      )}

      {values.length > 0 && (
        <div className="flex flex-wrap gap-1.5 pt-1" role="list" aria-label={`${label} tags`}>
          {values.map((item, idx) => (
            <Badge key={`${item}-${idx}`} variant="default" className="gap-1.5 pr-1">
              <span>{item}</span>
              <button
                type="button"
                aria-label={`Remove ${item}`}
                onClick={() => removeTag(idx)}
                className="rounded-full p-0.5 hover:bg-black/10"
              >
                <X className="h-3 w-3" />
              </button>
            </Badge>
          ))}
        </div>
      )}

      {error && (
        <p role="alert" className="text-xs font-medium text-red-600">
          {error}
        </p>
      )}
    </div>
  );
}
