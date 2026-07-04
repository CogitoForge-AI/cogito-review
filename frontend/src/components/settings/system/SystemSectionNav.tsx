import type { LucideIcon } from "lucide-react"

import { cn } from "@/lib/utils"

export type SystemSectionId =
  | "general"
  | "review"
  | "analytics"
  | "runtime"
  | "github"
  | "infrastructure"

export type SystemSectionNavItem = {
  id: SystemSectionId
  label: string
  icon: LucideIcon
  description: string
}

type SystemSectionNavProps = {
  items: SystemSectionNavItem[]
  active: SystemSectionId
  onChange: (id: SystemSectionId) => void
}

export function SystemSectionNav({
  items,
  active,
  onChange,
}: SystemSectionNavProps) {
  return (
    <nav className="flex flex-col gap-1" aria-label="System settings sections">
      {items.map((item) => {
        const Icon = item.icon
        const isActive = item.id === active
        return (
          <button
            key={item.id}
            type="button"
            onClick={() => onChange(item.id)}
            className={cn(
              "flex items-start gap-3 rounded-lg px-3 py-2.5 text-left transition-colors",
              isActive
                ? "bg-accent text-accent-foreground"
                : "text-muted-foreground hover:bg-muted/60 hover:text-foreground",
            )}
          >
            <Icon
              className={cn(
                "mt-0.5 size-4 shrink-0",
                isActive ? "opacity-100" : "opacity-70",
              )}
            />
            <span className="min-w-0">
              <span className="block text-sm font-medium">{item.label}</span>
              <span className="mt-0.5 block text-xs leading-snug opacity-80">
                {item.description}
              </span>
            </span>
          </button>
        )
      })}
    </nav>
  )
}
