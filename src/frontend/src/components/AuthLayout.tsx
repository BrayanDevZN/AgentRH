import { Safe3D } from "@/components/Safe3D"
import { lazy, Suspense, type ReactNode } from "react"
import { CheckCircle2Icon, FileSearchIcon, MailCheckIcon } from "lucide-react"
import { Brand } from "@/components/Brand"
import { StreamingText } from "@/components/StreamingText"
import { ThemeToggle } from "@/components/ThemeToggle"
import { usePointerFx } from "@/lib/pointer-fx"

const Scene3D = lazy(() => import("@/components/Scene3D"))

const HIGHLIGHTS = [
  { icon: FileSearchIcon, text: "Triagem de currículos por IA, com o motivo de cada decisão" },
  { icon: MailCheckIcon, text: "Resultado e andamento das etapas direto no seu e-mail" },
  { icon: CheckCircle2Icon, text: "Candidatura e vagas em um só lugar, sem planilhas" },
]

/** Telas de entrada, com a cena 3D ao fundo. Seguem o tema escolhido e têm o botão de modo noturno no canto. */
export function AuthLayout({ children }: { children: ReactNode }) {
  usePointerFx()
  return (
    <div className="relative isolate min-h-svh overflow-hidden bg-background text-foreground">
      <div className="aurora" aria-hidden="true">
        <i />
        <div className="aurora-grid" />
      </div>
      <Safe3D>
        <Suspense fallback={null}>
          <Scene3D className="pointer-events-none absolute inset-0 z-[-1] motion-reduce:hidden" />
        </Suspense>
      </Safe3D>
      <div className="pointer-events-none absolute inset-0 z-[-1] bg-gradient-to-r from-background/80 via-transparent to-background/40" />

      <div className="absolute top-4 right-4 z-10">
        <ThemeToggle />
      </div>

      <div className="relative mx-auto grid min-h-svh w-full max-w-6xl items-center gap-10 px-6 py-10 lg:grid-cols-2">
        <div className="pointer-events-none hidden flex-col gap-6 lg:flex [&>*]:animate-[rise-in_0.8s_cubic-bezier(0.22,1,0.36,1)_both] [&>*:nth-child(2)]:[animation-delay:0.1s] [&>*:nth-child(3)]:[animation-delay:0.2s] [&>*:nth-child(4)]:[animation-delay:0.3s]">
          <Brand className="text-2xl" />
          <h1 className="max-w-lg text-5xl leading-[1.05] font-semibold tracking-tight text-balance">
            Contrate com <span className="text-gradient">menos planilha</span> e mais critério.
          </h1>
          <p className="min-h-12 max-w-md text-muted-foreground">
            <StreamingText
              texts={[
                "Publique vagas e receba candidaturas em um só lugar.",
                "A IA lê cada currículo e compara com os requisitos da vaga.",
                "Você acompanha o resultado e cada etapa por e-mail.",
              ]}
            />
          </p>
          <ul className="flex flex-col gap-3">
            {HIGHLIGHTS.map(({ icon: Icon, text }) => (
              <li key={text} className="flex items-center gap-3 text-sm">
                <span className="flex size-9 shrink-0 items-center justify-center rounded-xl bg-primary/15 text-primary ring-1 ring-primary/30">
                  <Icon className="size-4" />
                </span>
                {text}
              </li>
            ))}
          </ul>
        </div>

        <div className="flex justify-center lg:justify-end [&>[data-slot=card]]:glow-border [&>[data-slot=card]]:animate-[rise-in_0.8s_0.2s_cubic-bezier(0.22,1,0.36,1)_both] [&>[data-slot=card]]:bg-card/70 [&>[data-slot=card]]:backdrop-blur-2xl">
          {children}
        </div>
      </div>
    </div>
  )
}
