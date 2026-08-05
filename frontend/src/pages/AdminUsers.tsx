import { useEffect, useState } from "react";
import {
  History,
  Lock,
  PauseCircle,
  PlayCircle,
  Plus,
  Settings2,
  ShieldPlus,
  Trash2,
  Undo2,
  Unlock,
  UserCog,
} from "lucide-react";
import { useNavigate } from "react-router-dom";
import AppShell from "../components/AppShell";
import Badge from "../components/Badge";
import ConfirmButton from "../components/ConfirmButton";
import Pagination from "../components/Pagination";
import Table from "../components/Table";
import TempRoleBadge from "../components/TempRoleBadge";
import {
  AdminUser,
  UserRole,
  deleteAdminUser,
  grantTempRole,
  listAdminUsers,
  revokeTempRole,
  updateAdminUser,
} from "../lib/api";

const roleLabel: Record<UserRole, string> = {
  admin: "Admin",
  librarian: "Cán bộ (Thủ thư)",
  student: "Sinh viên",
  staff: "Nhân viên",
};

const PAGE_SIZE = 15;

export default function AdminUsers() {
  const navigate = useNavigate();
  const [q, setQ] = useState("");
  const [role, setRole] = useState<UserRole | "">("");
  const [page, setPage] = useState(1);

  const [users, setUsers] = useState<AdminUser[]>([]);
  const [total, setTotal] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  function reload() {
    setLoading(true);
    setError(null);
    listAdminUsers({ q: q || undefined, role: role || undefined, page, page_size: PAGE_SIZE })
      .then((res) => {
        setUsers(res.items);
        setTotal(res.total);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Lỗi tải danh sách"))
      .finally(() => setLoading(false));
  }

  useEffect(reload, [q, role, page]);

  async function handleToggleActive(user: AdminUser) {
    try {
      await updateAdminUser(user.id, { is_active: !user.is_active });
      reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Cập nhật thất bại");
    }
  }

  async function handleToggleMemberStatus(user: AdminUser) {
    if (!user.member_profile) return;
    const next = user.member_profile.status === "active" ? "suspended" : "active";
    await updateAdminUser(user.id, { member_status: next });
    reload();
  }

  async function handleEditBorrowLimit(user: AdminUser) {
    if (!user.member_profile) return;
    const value = window.prompt("Hạn mức mượn mới:", String(user.member_profile.borrow_limit));
    if (!value) return;
    const parsed = Number(value);
    if (!Number.isInteger(parsed) || parsed < 1) return;
    await updateAdminUser(user.id, { borrow_limit: parsed });
    reload();
  }

  async function handleDelete(user: AdminUser) {
    try {
      await deleteAdminUser(user.id);
      reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Xoá tài khoản thất bại");
    }
  }

  async function handleGrantTempRole(user: AdminUser) {
    const roleInput = window.prompt(
      `Cấp tạm vai trò nào cho ${user.display_name}? (${Object.keys(roleLabel).join("/")})`,
      "admin"
    );
    if (!roleInput) return;
    const role = roleInput.trim().toLowerCase() as UserRole;
    if (!(role in roleLabel)) {
      setError(`Vai trò không hợp lệ: ${roleInput}`);
      return;
    }
    const durationInput = window.prompt("Có hiệu lực trong bao nhiêu phút?", "60");
    if (!durationInput) return;
    const durationMinutes = Number(durationInput);
    if (!Number.isInteger(durationMinutes) || durationMinutes < 1 || durationMinutes > 1440) {
      setError("Số phút phải từ 1 đến 1440 (24 giờ)");
      return;
    }
    try {
      await grantTempRole(user.id, role, durationMinutes);
      reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Cấp quyền tạm thất bại");
    }
  }

  async function handleRevokeTempRole(user: AdminUser) {
    try {
      await revokeTempRole(user.id);
      reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Thu hồi quyền tạm thất bại");
    }
  }

  return (
    <AppShell>
      <div className="mb-6 flex items-center justify-between">
        <h1 className="flex items-center gap-2 text-xl font-semibold text-slate-900">
          <UserCog size={20} />
          Quản lý người dùng
        </h1>
        <button
          onClick={() => navigate("/admin/users/new")}
          className="inline-flex items-center gap-1.5 rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800"
        >
          <Plus size={16} />
          Tạo tài khoản
        </button>
      </div>

      <div className="mb-4 flex flex-wrap gap-3 rounded-xl bg-white p-4 shadow-sm">
        <input
          placeholder="Tìm theo tên hoặc email..."
          value={q}
          onChange={(e) => {
            setPage(1);
            setQ(e.target.value);
          }}
          className="min-w-[240px] flex-1 rounded-md border border-slate-300 px-3 py-2 text-sm"
        />
        <select
          value={role}
          onChange={(e) => {
            setPage(1);
            setRole(e.target.value as UserRole | "");
          }}
          className="rounded-md border border-slate-300 px-3 py-2 text-sm"
        >
          <option value="">Tất cả vai trò</option>
          {Object.entries(roleLabel).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </div>

      {error && <p className="mb-4 text-sm text-red-600">{error}</p>}

      <Table<AdminUser>
        rows={users}
        emptyMessage={loading ? "Đang tải..." : "Không có người dùng nào"}
        columns={[
          { key: "display_name", header: "Tên", render: (u) => u.display_name },
          { key: "email", header: "Email", render: (u) => u.email },
          {
            key: "role",
            header: "Vai trò",
            render: (u) => (
              <div className="flex flex-wrap items-center gap-1.5">
                <Badge label={roleLabel[u.role]} tone={u.role} />
                <TempRoleBadge tempRole={u.temp_role} expiresAt={u.temp_role_expires_at} />
              </div>
            ),
          },
          {
            key: "account_status",
            header: "Tài khoản",
            render: (u) => <Badge label={u.is_active ? "Hoạt động" : "Đã khoá"} tone={u.is_active ? "active" : "locked"} />,
          },
          {
            key: "member_status",
            header: "Tư cách thành viên",
            render: (u) =>
              u.member_profile ? (
                <div className="flex items-center gap-2 whitespace-nowrap">
                  <Badge
                    label={u.member_profile.status === "active" ? "Bình thường" : "Đang treo"}
                    tone={u.member_profile.status}
                  />
                  <span className="text-xs text-slate-500">
                    giới hạn {u.member_profile.borrow_limit}
                  </span>
                </div>
              ) : (
                "—"
              ),
          },
          {
            key: "actions",
            header: "",
            render: (u) => {
              const isElevated =
                u.temp_role !== null &&
                u.temp_role_expires_at !== null &&
                new Date(u.temp_role_expires_at) > new Date();
              return (
              <div className="flex flex-wrap gap-3">
                {isElevated ? (
                  <ConfirmButton
                    label="Thu hồi quyền tạm"
                    icon={Undo2}
                    confirmMessage="Thu hồi quyền tạm ngay bây giờ?"
                    onConfirm={() => handleRevokeTempRole(u)}
                  />
                ) : (
                  <button
                    onClick={() => handleGrantTempRole(u)}
                    className="inline-flex items-center gap-1 whitespace-nowrap text-sm text-slate-700 hover:underline"
                  >
                    <ShieldPlus size={14} />
                    Tạm nâng quyền
                  </button>
                )}
                <button
                  onClick={() => navigate(`/admin/loans?member_q=${encodeURIComponent(u.email)}`)}
                  className="inline-flex items-center gap-1 whitespace-nowrap text-sm text-slate-700 hover:underline"
                >
                  <History size={14} />
                  Xem lịch sử
                </button>
                <ConfirmButton
                  label={u.is_active ? "Khoá" : "Mở khoá"}
                  icon={u.is_active ? Lock : Unlock}
                  confirmMessage={u.is_active ? "Khoá tài khoản này?" : "Mở khoá tài khoản này?"}
                  onConfirm={() => handleToggleActive(u)}
                  className={u.is_active ? "text-sm text-red-600 hover:underline" : "text-sm text-slate-900 hover:underline"}
                />
                {u.member_profile && (
                  <>
                    <ConfirmButton
                      label={u.member_profile.status === "active" ? "Treo" : "Mở treo"}
                      icon={u.member_profile.status === "active" ? PauseCircle : PlayCircle}
                      confirmMessage={
                        u.member_profile.status === "active"
                          ? "Treo tư cách thành viên? Người này sẽ không đăng ký mượn sách được nữa."
                          : "Mở lại tư cách thành viên?"
                      }
                      onConfirm={() => handleToggleMemberStatus(u)}
                    />
                    <button
                      onClick={() => handleEditBorrowLimit(u)}
                      className="inline-flex items-center gap-1 whitespace-nowrap text-sm text-slate-700 hover:underline"
                    >
                      <Settings2 size={14} />
                      Sửa giới hạn
                    </button>
                  </>
                )}
                <ConfirmButton
                  label="Xoá"
                  icon={Trash2}
                  confirmMessage="Xoá vĩnh viễn tài khoản này? Chỉ xoá được nếu không còn phiếu mượn/đặt trước đang xử lý."
                  onConfirm={() => handleDelete(u)}
                  className="text-sm text-red-600 hover:underline"
                />
              </div>
              );
            },
          },
        ]}
      />

      <Pagination page={page} pageSize={PAGE_SIZE} total={total} onPageChange={setPage} />
    </AppShell>
  );
}
