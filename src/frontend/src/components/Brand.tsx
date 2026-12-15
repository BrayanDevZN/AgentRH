import { Logo } from "@/components/Logo"
import { cn } from "cn"

/** A marca: o símbolo e o nome "RhHub". */
export function Brand({ className }: { className?: string }) {
  return (
    <span className={cn("group/brand flex items-center gap-2.5", className)}>
      <Logo className="size-9 group-data-[collapsible=icon]:size-6 drop-shadow-[0_6px_14px_var(--glow)] transition-transform duration-500 group-hover/brand:-rotate-6 group-hover/brand:scale-110" />
      <span className="text-xl leading-none font-bold tracking-tight group-data-[collapsible=icon]:hidden">
        Rh<span className="text-gradient">Hub</span>
      </span>
    </span>
  )
}
