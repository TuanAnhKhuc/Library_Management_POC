import {
  BookMarked,
  CalendarClock,
  Clock,
  ClipboardList,
  FolderTree,
  History,
  Home,
  Library,
  LogOut,
  Plus,
  Search,
  UserCircle,
  UserCog,
  Users,
} from "lucide-react";
import { ReactNode, useEffect, useState } from "react";
import { Link, NavLink } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { UserRole, getLoanPendingSummary } from "../lib/api";

const navLinkClass = ({ isActive }: { isActive: boolean }) =>
  `rounded-md px-3 py-1.5 text-sm font-medium ${
    isActive ? "bg-slate-900 text-white" : "text-slate-600 hover:bg-slate-100"
  }`;

const roleLabel: Record<UserRole, string> = {
  admin: "Admin",
  librarian: "Cán bộ (Thủ thư)",
  student: "Sinh viên",
  staff: "Nhân viên",
};

const POLL_INTERVAL_MS = 25000;

export default function AppShell({ children }: { children: ReactNode }) {
  const { user, logout } = useAuth();
  const isAdminLike = user?.role === "admin" || user?.role === "librarian";
  const isBorrower = user?.role === "student" || user?.role === "staff";
  const isAdmin = user?.role === "admin";

  const [pendingCount, setPendingCount] = useState(0);
  const [needsAttentionCount, setNeedsAttentionCount] = useState(0);

  useEffect(() => {
    if (!isAdminLike) return;

    function poll() {
      getLoanPendingSummary()
        .then((summary) => {
          setPendingCount(summary.pending_count);
          setNeedsAttentionCount(summary.needs_attention_count);
        })
        .catch(() => {});
    }

    poll();
    const interval = setInterval(poll, POLL_INTERVAL_MS);
    return () => clearInterval(interval);
  }, [isAdminLike]);

  return (
    <div className="min-h-screen bg-slate-100">
      <header className="flex items-center justify-between border-b border-slate-200 bg-white px-6 py-4">
        <span className="flex items-center gap-2 text-lg font-semibold text-slate-900">
          <Library size={20} />
          Thư viện POC
        </span>
        {user && (
          <div className="flex items-center gap-4">
            <Link
              to="/account"
              className="inline-flex items-center gap-1.5 text-sm text-slate-600 hover:text-slate-900"
            >
              <UserCircle size={16} />
              {user.display_name}
            </Link>
            <button
              onClick={logout}
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50"
            >
              <LogOut size={14} />
              Đăng xuất
            </button>
          </div>
        )}
      </header>
      {user?.base_role && (
        <div className="flex items-center gap-2 border-b border-amber-200 bg-amber-50 px-6 py-2 text-sm text-amber-800">
          <Clock size={14} />
          Đang tạm giữ quyền <strong>{roleLabel[user.role]}</strong> (gốc: {roleLabel[user.base_role]})
          {user.temp_role_expires_at && (
            <> — hết hạn lúc {new Date(user.temp_role_expires_at).toLocaleTimeString("vi-VN")}</>
          )}
        </div>
      )}
      <nav className="flex gap-2 border-b border-slate-200 bg-white px-6 py-2">
        <NavLink to="/" end className={navLinkClass}>
          <span className="inline-flex items-center gap-1.5">
            <Home size={16} />
            Trang chủ
          </span>
        </NavLink>
        <NavLink to="/catalog" className={navLinkClass}>
          <span className="inline-flex items-center gap-1.5">
            <Search size={16} />
            Tra cứu
          </span>
        </NavLink>
        {isBorrower && (
          <>
            <NavLink to="/loans/me" className={navLinkClass}>
              <span className="inline-flex items-center gap-1.5">
                <BookMarked size={16} />
                Sách của tôi
              </span>
            </NavLink>
            <NavLink to="/reservations/me" className={navLinkClass}>
              <span className="inline-flex items-center gap-1.5">
                <CalendarClock size={16} />
                Đặt trước của tôi
              </span>
            </NavLink>
          </>
        )}
        {isAdminLike && (
          <>
            <NavLink to="/admin/items/new" className={navLinkClass}>
              <span className="inline-flex items-center gap-1.5">
                <Plus size={16} />
                Thêm sách/tài liệu
              </span>
            </NavLink>
            <NavLink to="/admin/authors" className={navLinkClass}>
              <span className="inline-flex items-center gap-1.5">
                <Users size={16} />
                Tác giả
              </span>
            </NavLink>
            <NavLink to="/admin/categories" className={navLinkClass}>
              <span className="inline-flex items-center gap-1.5">
                <FolderTree size={16} />
                Danh mục
              </span>
            </NavLink>
            <NavLink to="/admin/loans" className={navLinkClass}>
              <span className="inline-flex items-center gap-1.5">
                <ClipboardList size={16} />
                Quản lý mượn/trả
                {pendingCount > 0 && (
                  <span
                    title={
                      needsAttentionCount > 0
                        ? `${needsAttentionCount} phiếu cần xem xét (nhiều người cùng hỏi mượn)`
                        : "Phiếu đang chờ duyệt"
                    }
                    className={`inline-flex min-w-[1.25rem] items-center justify-center rounded-full px-1.5 py-0.5 text-xs font-semibold leading-none ${
                      needsAttentionCount > 0
                        ? "bg-amber-500 text-white"
                        : "bg-slate-300 text-slate-800"
                    }`}
                  >
                    {pendingCount}
                  </span>
                )}
              </span>
            </NavLink>
            <NavLink to="/admin/reservations" className={navLinkClass}>
              <span className="inline-flex items-center gap-1.5">
                <CalendarClock size={16} />
                Hàng đợi đặt trước
              </span>
            </NavLink>
          </>
        )}
        {isAdmin && (
          <>
            <NavLink to="/admin/users" className={navLinkClass}>
              <span className="inline-flex items-center gap-1.5">
                <UserCog size={16} />
                Quản lý người dùng
              </span>
            </NavLink>
            <NavLink to="/admin/audit-log" className={navLinkClass}>
              <span className="inline-flex items-center gap-1.5">
                <History size={16} />
                Nhật ký
              </span>
            </NavLink>
          </>
        )}
      </nav>
      <main className="mx-auto max-w-5xl px-4 py-8">{children}</main>
    </div>
  );
}
