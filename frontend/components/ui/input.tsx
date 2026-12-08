import * as React from "react";
import { cn } from "@/lib/utils";

export const Input = React.forwardRef<HTMLInputElement, React.InputHTMLAttributes<HTMLInputElement>>(
  function Input({ className, type = "text", ...props }, ref) {
    return (
      <input
        ref={ref}
        type={type}
        className={cn(
          "h-11 w-full rounded-xl border border-line-strong bg-surface-2 px-3.5 text-sm text-fg placeholder:text-faint",
          "transition-[border-color,box-shadow] outline-none focus:border-pitch focus:ring-2 focus:ring-pitch/25",
          "disabled:cursor-not-allowed disabled:opacity-60 aria-[invalid=true]:border-danger",
          className,
        )}
        {...props}
      />
    );
  },
);

export const Textarea = React.forwardRef<HTMLTextAreaElement, React.TextareaHTMLAttributes<HTMLTextAreaElement>>(
  function Textarea({ className, ...props }, ref) {
    return (
      <textarea
        ref={ref}
        className={cn(
          "min-h-24 w-full rounded-xl border border-line-strong bg-surface-2 px-3.5 py-2.5 text-sm text-fg placeholder:text-faint",
          "outline-none focus:border-pitch focus:ring-2 focus:ring-pitch/25",
          className,
        )}
        {...props}
      />
    );
  },
);
