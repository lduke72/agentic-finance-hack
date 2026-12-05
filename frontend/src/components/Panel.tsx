import type { PropsWithChildren, ReactNode } from "react";

export function Panel({
  title,
  action,
  children,
  className = "",
}: PropsWithChildren<{ title?: string; action?: ReactNode; className?: string }>) {
  return (
    <div
      className={`rounded-2xl bg-[var(--panel)] p-5 flex flex-col gap-3 shadow-[var(--shadow-card)] ${className}`}
    >
      {title && (
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-[var(--text)]">{title}</h2>
          {action}
        </div>
      )}
      {children}
    </div>
  );
}
