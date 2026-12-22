import { Safe3D } from "@/components/Safe3D"
import { lazy, Suspense, useEffect, useState } from "react"
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom"
import {
  Building2Icon, BriefcaseBusinessIcon, ChevronsUpDownIcon, FilesIcon, FileTextIcon, LayoutDashboardIcon,
  LogOutIcon, MailIcon, MonitorIcon, MoonIcon, SearchIcon, ShieldCheckIcon, SparkleIcon, SparklesIcon, SunIcon, UserRoundIcon,
  UserSearchIcon, UsersIcon, type LucideIcon,
} from "lucide-react"
import { Brand } from "@/components/Brand"
import { ThemeToggle } from "@/components/ThemeToggle"
import { NotificationBell } from "@/components/NotificationBell"
import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar"
import { Breadcrumb, BreadcrumbItem, BreadcrumbLink, BreadcrumbList, BreadcrumbPage, BreadcrumbSeparator } from "@/components/ui/breadcrumb"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuGroup, DropdownMenuItem, DropdownMenuLabel,
  DropdownMenuRadioGroup, DropdownMenuRadioItem, DropdownMenuSeparator, DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Separator } from "@/components/ui/separator"
import {
  Sidebar, SidebarContent, SidebarFooter, SidebarGroup, SidebarGroupContent, SidebarGroupLabel, SidebarHeader,
  SidebarInset, SidebarMenu, SidebarMenuBadge, SidebarMenuButton, SidebarMenuItem, SidebarProvider, SidebarRail, SidebarTrigger,
  useSidebar,
} from "@/components/ui/sidebar"
import { api } from "@/lib/api"
import { useAuth, useCurrentUser } from "@/lib/auth"
import { useInbox } from "@/lib/inbox"
import { initials } from "@/lib/format"
import { usePointerFx } from "@/lib/pointer-fx"
import { useTheme, type Theme } from "@/lib/theme"

const Ambient3D = lazy(() => import("@/components/Ambient3D"))

type NavItem = { to: string; label: string; icon: LucideIcon }

const NAV: NavItem[] = [
  { to: "/", label: "Visão geral", icon: LayoutDashboardIcon },
  { to: "/assistente", label: "Assistente", icon: SparkleIcon },
  { to: "/vagas", label: "Explorar vagas", icon: BriefcaseBusinessIcon },
  { to: "/recomendacoes", label: "Vagas para você", icon: SparklesIcon },
  { to: "/empresas", label: "Empresas", icon: Building2Icon },
  { to: "/curriculos", label: "Meus currículos", icon: FilesIcon },
  { to: "/convites", label: "Convites", icon: MailIcon },
  { to: "/candidaturas", label: "Minhas candidaturas", icon: FileTextIcon },
  { to: "/perfil", label: "Meu perfil", icon: UserRoundIcon },
]

const ADMIN_NAV: NavItem[] = [{ to: "/admin/usuarios", label: "Gerenciar usuários", icon: UsersIcon }]
const REVIEW_NAV: NavItem = { to: "/admin/candidaturas", label: "Candidaturas recebidas", icon: ShieldCheckIcon }
const SEARCH_NAV: NavItem = { to: "/buscar-candidatos", label: "Buscar candidatos", icon: UserSearchIcon }

const TITLES: Record<string, string> = Object.fromEntries(
  [...NAV, ...ADMIN_NAV, REVIEW_NAV, SEARCH_NAV].map((item) => [item.to, item.label]),
)

const THEMES: { value: Theme; label: string; icon: LucideIcon }[] = [
  { value: "light", label: "Claro", icon: SunIcon },
  { value: "dark", label: "Escuro", icon: MoonIcon },
  { value: "system", label: "Sistema", icon: MonitorIcon },
]

function isActive(pathname: string, to: string) {
  return pathname === to || (to !== "/" && pathname.startsWith(`${to}/`))
}

function NavGroup({ label, items, counts }: { label: string; items: NavItem[]; counts: Record<string, number> }) {
  const { pathname } = useLocation()
  const { setOpenMobile } = useSidebar()
  return (
    <SidebarGroup>
      <SidebarGroupLabel>{label}</SidebarGroupLabel>
      <SidebarGroupContent>
        <SidebarMenu>
          {items.map(({ to, label: name, icon: Icon }) => (
            <SidebarMenuItem key={to}>
              <SidebarMenuButton
                isActive={isActive(pathname, to)}
                tooltip={name}
                render={<NavLink to={to} onClick={() => setOpenMobile(false)} />}
              >
                <Icon />
                <span>{name}</span>
              </SidebarMenuButton>
              {counts[to] > 0 && (
                <SidebarMenuBadge className="bg-primary text-primary-foreground" aria-label={`${counts[to]} novos`}>
                  {counts[to] > 9 ? "9+" : counts[to]}
                </SidebarMenuBadge>
              )}
            </SidebarMenuItem>
          ))}
        </SidebarMenu>
      </SidebarGroupContent>
    </SidebarGroup>
  )
}

function UserMenu({ onLogout }: { onLogout: () => void }) {
  const user = useCurrentUser()
  const { photoVersion } = useAuth()
  const { theme, setTheme } = useTheme()
  const navigate = useNavigate()
  const { isMobile } = useSidebar()
  const photo = user.has_photo ? api.users.photoUrl(photoVersion) : undefined
  const role = user.role === "admin" ? "Administrador" : "Candidato"

  const identity = (
    <>
      <Avatar className="size-8">
        <AvatarImage src={photo} alt="" />
        <AvatarFallback>{initials(user.name)}</AvatarFallback>
      </Avatar>
      <div className="grid min-w-0 flex-1 text-left text-sm leading-tight">
        <span className="truncate font-medium">{user.name}</span>
        <span className="truncate text-xs text-muted-foreground">{role}</span>
      </div>
    </>
  )

  return (
    <SidebarMenu>
      <SidebarMenuItem>
        <DropdownMenu>
          <DropdownMenuTrigger render={<SidebarMenuButton size="lg" aria-label="Opções da conta" />}>
            {identity}
            <ChevronsUpDownIcon className="ml-auto" />
          </DropdownMenuTrigger>
          <DropdownMenuContent className="min-w-60" side={isMobile ? "bottom" : "right"} align="end" sideOffset={8}>
            <DropdownMenuGroup>
              <DropdownMenuLabel className="flex items-center gap-2 py-1.5 text-foreground">{identity}</DropdownMenuLabel>
            </DropdownMenuGroup>
            <DropdownMenuSeparator />
            <DropdownMenuGroup>
              <DropdownMenuItem onClick={() => navigate("/perfil")}>
                <UserRoundIcon /> Meu perfil
              </DropdownMenuItem>
            </DropdownMenuGroup>
            <DropdownMenuSeparator />
            <DropdownMenuGroup>
              <DropdownMenuLabel>Aparência</DropdownMenuLabel>
              <DropdownMenuRadioGroup value={theme} onValueChange={(value) => setTheme(value as Theme)}>
                {THEMES.map(({ value, label, icon: Icon }) => (
                  <DropdownMenuRadioItem key={value} value={value}>
                    <Icon /> {label}
                  </DropdownMenuRadioItem>
                ))}
              </DropdownMenuRadioGroup>
            </DropdownMenuGroup>
            <DropdownMenuSeparator />
            <DropdownMenuGroup>
              <DropdownMenuItem variant="destructive" onClick={onLogout}>
                <LogOutIcon /> Sair
              </DropdownMenuItem>
            </DropdownMenuGroup>
          </DropdownMenuContent>
        </DropdownMenu>
      </SidebarMenuItem>
    </SidebarMenu>
  )
}

function PageBreadcrumb() {
  const { pathname } = useLocation()
  const company = pathname.startsWith("/empresas/")
  const title = TITLES[pathname] ?? (company ? "Empresa" : "RhHub")
  return (
    <Breadcrumb className="min-w-0">
      <BreadcrumbList>
        <BreadcrumbItem className="hidden sm:inline-flex">
          <BreadcrumbLink render={<Link to="/" />}>Workspace</BreadcrumbLink>
        </BreadcrumbItem>
        <BreadcrumbSeparator className="hidden sm:block" />
        {company && (
          <>
            <BreadcrumbItem className="hidden sm:inline-flex">
              <BreadcrumbLink render={<Link to="/empresas" />}>Empresas</BreadcrumbLink>
            </BreadcrumbItem>
            <BreadcrumbSeparator className="hidden sm:block" />
          </>
        )}
        <BreadcrumbItem className="min-w-0">
          <BreadcrumbPage className="truncate">{title}</BreadcrumbPage>
        </BreadcrumbItem>
      </BreadcrumbList>
    </Breadcrumb>
  )
}

export function AppLayout() {
  const user = useCurrentUser()
  const { logout } = useAuth()
  const { pathname } = useLocation()
  const navigate = useNavigate()
  usePointerFx()
  const notifications = useInbox()
  const { inbox, markRead } = notifications
  // Novos por seção: os avisos não lidos que apontam para ela. Abrir a seção os marca como lidos.
  const counts: Record<string, number> = {}
  for (const n of inbox.items) {
    if (!n.read && n.link) counts[n.link] = (counts[n.link] ?? 0) + 1
  }
  useEffect(() => {
    markRead(inbox.items.filter((n) => !n.read && n.link === pathname).map((n) => n.id))
  }, [pathname, inbox.items, markRead])
  // Quem tem a permissão de candidaturas em alguma empresa também recebe e analisa currículos.
  const [reviewer, setReviewer] = useState(false)
  useEffect(() => {
    api.companies
      .mine()
      .then((mine) => setReviewer(mine.some((c) => c.my_permissions?.includes("resumes"))))
      .catch(() => setReviewer(false))
  }, [pathname])
  // "Buscar candidatos" fica logo abaixo de "Vagas para você", para o admin e para quem pode ver candidaturas.
  const workspace =
    user.role === "admin" || reviewer
      ? NAV.flatMap((item) => (item.to === "/recomendacoes" ? [item, SEARCH_NAV] : [item]))
      : NAV

  async function handleLogout() {
    await logout()
    navigate("/login")
  }

  return (
    <SidebarProvider>
      <div className="aurora" aria-hidden="true">
        <i />
        <div className="aurora-grid" />
      </div>
      <Safe3D>
        <Suspense fallback={null}>
          <Ambient3D />
        </Suspense>
      </Safe3D>
      <a href="#conteudo" className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-md focus:bg-background focus:px-3 focus:py-2">
        Pular para o conteúdo
      </a>
      <Sidebar collapsible="icon">
        <SidebarHeader>
          <SidebarMenu>
            <SidebarMenuItem>
              <SidebarMenuButton size="lg" render={<Link to="/" />}>
                <Brand />
              </SidebarMenuButton>
            </SidebarMenuItem>
          </SidebarMenu>
        </SidebarHeader>
        <SidebarContent>
          <NavGroup label="Espaço de trabalho" items={workspace} counts={counts} />
          {user.role === "admin" && <NavGroup label="Administração" items={[...ADMIN_NAV, REVIEW_NAV]} counts={counts} />}
          {user.role !== "admin" && reviewer && <NavGroup label="Minhas empresas" items={[REVIEW_NAV]} counts={counts} />}
        </SidebarContent>
        <SidebarFooter>
          <UserMenu onLogout={handleLogout} />
        </SidebarFooter>
        <SidebarRail />
      </Sidebar>

      <SidebarInset>
        <header className="sticky top-0 z-20 flex h-14 shrink-0 items-center gap-2 border-b bg-background/80 px-4 backdrop-blur supports-[backdrop-filter]:bg-background/60">
          <SidebarTrigger aria-label="Abrir ou fechar o menu" />
          <Separator orientation="vertical" className="mr-1 h-4" />
          <PageBreadcrumb />
          <div className="ml-auto flex items-center gap-2">
            <Button variant="outline" size="sm" className="text-muted-foreground" render={<Link to="/vagas" />}>
              <SearchIcon data-icon="inline-start" />
              <span className="hidden sm:inline">Buscar oportunidades</span>
              <span className="sr-only sm:hidden">Buscar oportunidades</span>
            </Button>
            <ThemeToggle />
            <NotificationBell {...notifications} />
          </div>
        </header>
        <main key={pathname} id="conteudo" className="page-enter mx-auto flex w-full max-w-7xl flex-1 flex-col gap-6 p-4 sm:p-6 lg:p-8">
          <Outlet />
        </main>
        <footer className="flex flex-wrap justify-between gap-2 border-t px-6 py-4 text-xs text-muted-foreground">
          <span>RhHub · Plataforma de recrutamento</span>
          <span>Seus dados ficam protegidos</span>
        </footer>
      </SidebarInset>
    </SidebarProvider>
  )
}
