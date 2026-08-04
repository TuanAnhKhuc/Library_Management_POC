import { Navigate, Outlet } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { UserRole } from "../lib/api";
import AppShell from "../components/AppShell";

export default function RequireRole({ roles }: { roles: UserRole[] }) {
  const { user, loading } = useAuth();

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-100 text-slate-500">
        Đang tải...
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;

  if (!roles.includes(user.role)) {
    return (
      <AppShell>
        <div className="rounded-xl bg-white p-8 text-center shadow-sm">
          <h1 className="text-lg font-semibold text-slate-900">Không có quyền truy cập</h1>
          <p className="mt-2 text-sm text-slate-600">
            Tài khoản của bạn ({user.role}) không được phép vào trang này.
          </p>
        </div>
      </AppShell>
    );
  }

  return <Outlet />;
}
