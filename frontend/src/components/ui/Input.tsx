import { InputHTMLAttributes, forwardRef } from "react";
import { cn } from "@/lib/cn";

export interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  hint?: string;
  error?: string;
  prefix?: string;
}

export const Input = forwardRef<HTMLInputElement, InputProps>(function Input(
  { label, hint, error, className, id, prefix, ...rest },
  ref,
) {
  const inputId = id ?? rest.name;
  return (
    <div className="flex flex-col gap-1.5">
      {label && (
        <label
          htmlFor={inputId}
          className="text-[11px] font-medium uppercase tracking-wider text-[var(--rz-fg-muted)]"
        >
          {label}
        </label>
      )}
      <div
        className={cn(
          "flex items-center h-10 rounded-md bg-[var(--rz-surface-2)]",
          "rz-hairline focus-within:shadow-[inset_0_0_0_1px_var(--rz-accent),0_0_0_3px_var(--rz-accent-weak)]",
          error && "shadow-[inset_0_0_0_1px_var(--rz-bad)]",
        )}
      >
        {prefix && (
          <span className="pl-3 text-[var(--rz-fg-subtle)] text-sm font-mono">
            {prefix}
          </span>
        )}
        <input
          id={inputId}
          ref={ref}
          className={cn(
            "flex-1 h-full px-3 bg-transparent outline-none",
            "text-[var(--rz-fg)] text-sm",
            "placeholder:text-[var(--rz-fg-subtle)]",
            className,
          )}
          aria-invalid={error ? true : undefined}
          aria-describedby={hint || error ? `${inputId}-hint` : undefined}
          {...rest}
        />
      </div>
      {(hint || error) && (
        <p
          id={`${inputId}-hint`}
          className={cn(
            "text-[11px]",
            error ? "text-[var(--rz-bad)]" : "text-[var(--rz-fg-muted)]",
          )}
        >
          {error ?? hint}
        </p>
      )}
    </div>
  );
});
