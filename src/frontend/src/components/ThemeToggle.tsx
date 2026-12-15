import { MoonIcon, SunIcon } from "lucide-react"
import { Button } from "@/components/ui/button"
import { useTheme } from "@/lib/theme"

/** Alterna entre modo claro e noturno. O ícone mostra o modo para onde o clique leva. */
export function ThemeToggle() {
  const { setTheme } = useTheme()
  return (
    <Button
      variant="ghost"
      size="icon"
      aria-label="Alternar entre modo claro e noturno"
      title="Alternar modo noturno"
      onClick={() => setTheme(document.documentElement.classList.contains("dark") ? "light" : "dark")}
      className="relative overflow-hidden"
    >
      <SunIcon className="absolute scale-0 -rotate-90 transition-all duration-500 ease-out dark:scale-100 dark:rotate-0" />
      <MoonIcon className="absolute scale-100 rotate-0 transition-all duration-500 ease-out dark:scale-0 dark:rotate-90" />
    </Button>
  )
}
