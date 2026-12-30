import { InputHTMLAttributes, forwardRef } from "react";
import { cn } from "@/lib/cn";

export interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  hint?: string;
  error?: string;
}

export const Input = forwardRef<HTMLInputElement, InputProps>(function Input(
  { label, hint, error, className, id, ...rest },
  ref,
) {
  const inputId = id ?? rest.name;
  return (
    <div className="flex flex-col gap-1.5">
      {label && (
        <label
          htmlFor={inputId}
          className="text-sm font-medium text-[var(--rz-fg)]"
        >
          {label}
        </label>
      )}
      <input
        id={inputId}
        ref={ref}
        className={cn(
          "h-10 px-3 rounded-md bg-[var(--rz-surface-2)]",
          "border border-[var(--rz-border)] text-[var(--rz-fg)]",
          "placeholder:text-[var(--rz-fg-subtle)]",
          "focus:border-[var(--rz-accent)]",
          error && "border-[var(--rz-bad)]",
          className,
        )}
        aria-invalid={error ? true : undefined}
        aria-describedby={hint || error ? `${inputId}-hint` : undefined}
        {...rest}
      />
      {(hint || error) && (
        <p
          id={`${inputId}-hint`}
          className={cn(
            "text-xs",
            error ? "text-[var(--rz-bad)]" : "text-[var(--rz-fg-muted)]",
          )}
        >
          {error ?? hint}
        </p>
      )}
    </div>
  );
});
