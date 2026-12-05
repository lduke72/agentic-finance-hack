import type { PropsWithChildren, ReactNode } from "react";

export function Panel({
  title,
  action,
  children,
  className = "",
}: PropsWithChildren<{ title?: string; action?: ReactNode; className?: string }>) {
  return (
    <div
      className={`rounded-xl border border-[#22304a] bg-[#121a2b] p-4 flex flex-col gap-3 ${className}`}
    >
      {title && (
        <div className="flex items-center justify-between">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-[#7f93b3]">{title}</h2>
          {action}
        </div>
      )}
      {children}
    </div>
  );
}
