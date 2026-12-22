import { BrowserRouter, Navigate, Outlet, Route, Routes } from "react-router-dom"
import { AppLayout } from "@/components/AppLayout"
import { Spinner } from "@/components/ui/spinner"
import { Toaster } from "@/components/ui/toast"
import { TooltipProvider } from "@/components/ui/tooltip"
import { AuthProvider, useAuth } from "@/lib/auth"
import { ThemeProvider } from "@/lib/theme"
import { isProfileIncomplete } from "@/lib/types"
import CompleteProfile from "@/pages/CompleteProfile"
import AdminResumes from "@/pages/AdminResumes"
import AdminUsers from "@/pages/AdminUsers"
import Dashboard from "@/pages/Dashboard"
import Login from "@/pages/Login"
import MyResumes from "@/pages/MyResumes"
import Profile from "@/pages/Profile"
import Invitations from "@/pages/Invitations"
import SearchCandidates from "@/pages/SearchCandidates"
import SavedResumes from "@/pages/SavedResumes"
import Register from "@/pages/Register"
import Companies from "@/pages/Companies"
import Assistant from "@/pages/Assistant"
import Recommendations from "@/pages/Recommendations"
import CompanyDetail from "@/pages/CompanyDetail"
import Vacancies from "@/pages/Vacancies"

function Loading() {
  return (
    <div className="flex min-h-svh items-center justify-center">
      <Spinner className="size-6" />
    </div>
  )
}

function ProtectedRoute() {
  const { user, loading } = useAuth()
  if (loading) return <Loading />
  if (!user) return <Navigate to="/login" replace />
  // Conta criada com o Google: CPF, idade e gênero são obrigatórios, então ela passa primeiro pelo cadastro.
  if (isProfileIncomplete(user)) return <Navigate to="/completar-cadastro" replace />
  return <Outlet />
}

/** Rota do primeiro acesso: precisa de login, mas não do cadastro completo (é ela que o completa). */
function SessionRoute() {
  const { user, loading } = useAuth()
  if (loading) return <Loading />
  return user ? <Outlet /> : <Navigate to="/login" replace />
}

function AdminRoute() {
  const { user } = useAuth()
  return user?.role === "admin" ? <Outlet /> : <Navigate to="/" replace />
}

function PublicRoute() {
  const { user, loading } = useAuth()
  if (loading) return <Loading />
  return user ? <Navigate to="/" replace /> : <Outlet />
}

export default function App() {
  return (
    <ThemeProvider>
    <Toaster>
      <TooltipProvider>
        <AuthProvider>
          <BrowserRouter>
            <Routes>
              <Route element={<PublicRoute />}>
                <Route path="/login" element={<Login />} />
                <Route path="/cadastro" element={<Register />} />
                <Route path="/configurar" element={<Register admin />} />
              </Route>
              <Route element={<SessionRoute />}>
                <Route path="/completar-cadastro" element={<CompleteProfile />} />
              </Route>
              <Route element={<ProtectedRoute />}>
                <Route element={<AppLayout />}>
                  <Route path="/" element={<Dashboard />} />
                  <Route path="/vagas" element={<Vacancies />} />
                  <Route path="/recomendacoes" element={<Recommendations />} />
                  <Route path="/assistente" element={<Assistant />} />
                  <Route path="/empresas" element={<Companies />} />
                  <Route path="/empresas/:id" element={<CompanyDetail />} />
                  <Route path="/curriculos" element={<SavedResumes />} />
                  <Route path="/convites" element={<Invitations />} />
                  <Route path="/buscar-candidatos" element={<SearchCandidates />} />
                  <Route path="/candidaturas" element={<MyResumes />} />
                  <Route path="/perfil" element={<Profile />} />
                  <Route element={<AdminRoute />}>
                    <Route path="/admin/usuarios" element={<AdminUsers />} />
                  </Route>
                  <Route path="/admin/candidaturas" element={<AdminResumes />} />
                </Route>
              </Route>
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </BrowserRouter>
        </AuthProvider>
      </TooltipProvider>
    </Toaster>
    </ThemeProvider>
  )
}
