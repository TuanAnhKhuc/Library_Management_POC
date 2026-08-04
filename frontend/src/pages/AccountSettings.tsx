import { useEffect, useState } from "react";
import { CheckCircle2, KeyRound, UserCircle } from "lucide-react";
import AppShell from "../components/AppShell";
import { useAuth } from "../context/AuthContext";
import { UserRole, getOidcLinkUrl, getOidcStatus } from "../lib/api";

const roleLabel: Record<UserRole, string> = {
  admin: "Admin",
  librarian: "Cán bộ (Thủ thư)",
  student: "Sinh viên",
  staff: "Nhân viên",
};

export default function AccountSettings() {
  const { user } = useAuth();
  const [linked, setLinked] = useState<boolean | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [linking, setLinking] = useState(false);

  useEffect(() => {
    getOidcStatus()
      .then((s) => setLinked(s.linked))
      .catch((err) => setError(err instanceof Error ? err.message : "Không tải được trạng thái liên kết"));
  }, []);

  async function handleLink() {
    setError(null);
    setLinking(true);
    try {
      const url = await getOidcLinkUrl();
      window.location.href = url;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể bắt đầu liên kết Keycloak");
      setLinking(false);
    }
  }

  if (!user) return null;

  return (
    <AppShell>
      <h1 className="mb-4 flex items-center gap-2 text-xl font-semibold text-slate-900">
        <UserCircle size={20} />
        Tài khoản của tôi
      </h1>

      <div className="mb-6 grid grid-cols-2 gap-4 rounded-xl bg-white p-6 text-sm shadow-sm">
        <div>
          <dt className="font-medium text-slate-500">Họ tên</dt>
          <dd>{user.display_name}</dd>
        </div>
        <div>
          <dt className="font-medium text-slate-500">Email</dt>
          <dd>{user.email}</dd>
        </div>
        <div>
          <dt className="font-medium text-slate-500">Vai trò</dt>
          <dd>{roleLabel[user.role]}</dd>
        </div>
      </div>

      <div className="rounded-xl bg-white p-6 shadow-sm">
        <h2 className="mb-1 text-sm font-semibold text-slate-900">Đăng nhập qua Keycloak</h2>
        <p className="mb-4 text-sm text-slate-500">
          Liên kết tài khoản Keycloak để có thể đăng nhập bằng cả email/mật khẩu lẫn Keycloak vào
          cùng một tài khoản này.
        </p>

        {error && <p className="mb-3 text-sm text-red-600">{error}</p>}

        {linked === null ? (
          <p className="text-sm text-slate-400">Đang tải...</p>
        ) : linked ? (
          <span className="inline-flex items-center gap-1.5 rounded-full bg-green-100 px-3 py-1 text-sm font-medium text-green-800">
            <CheckCircle2 size={16} />
            Đã liên kết với Keycloak
          </span>
        ) : (
          <button
            onClick={handleLink}
            disabled={linking}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            <KeyRound size={16} />
            {linking ? "Đang chuyển hướng..." : "Liên kết tài khoản Keycloak"}
          </button>
        )}
      </div>
    </AppShell>
  );
}
