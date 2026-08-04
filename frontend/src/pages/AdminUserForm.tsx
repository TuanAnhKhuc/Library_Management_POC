import { FormEvent, useState } from "react";
import { UserPlus } from "lucide-react";
import { useNavigate } from "react-router-dom";
import AppShell from "../components/AppShell";
import { UserRole, createAdminUser } from "../lib/api";

const inputClass =
  "mt-1 block w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-slate-500 focus:outline-none focus:ring-1 focus:ring-slate-500";

const roleLabel: Record<UserRole, string> = {
  admin: "Admin",
  librarian: "Cán bộ (Thủ thư)",
  student: "Sinh viên",
  staff: "Nhân viên",
};

export default function AdminUserForm() {
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [role, setRole] = useState<UserRole>("student");
  const [memberType, setMemberType] = useState("student");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const isBorrower = role === "student" || role === "staff";

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await createAdminUser({
        email,
        password,
        display_name: displayName,
        role,
        member_type: isBorrower ? memberType : null,
      });
      navigate("/admin/users");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Tạo tài khoản thất bại");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AppShell>
      <h1 className="mb-4 flex items-center gap-2 text-xl font-semibold text-slate-900">
        <UserPlus size={20} />
        Tạo tài khoản
      </h1>
      <form onSubmit={handleSubmit} className="max-w-md space-y-4 rounded-xl bg-white p-6 shadow-sm">
        <label className="block text-sm font-medium text-slate-700">
          Họ tên
          <input required value={displayName} onChange={(e) => setDisplayName(e.target.value)} className={inputClass} />
        </label>

        <label className="block text-sm font-medium text-slate-700">
          Email
          <input
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className={inputClass}
          />
        </label>

        <label className="block text-sm font-medium text-slate-700">
          Mật khẩu (tối thiểu 8 ký tự)
          <input
            type="password"
            required
            minLength={8}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className={inputClass}
          />
        </label>

        <label className="block text-sm font-medium text-slate-700">
          Vai trò
          <select value={role} onChange={(e) => setRole(e.target.value as UserRole)} className={inputClass}>
            {Object.entries(roleLabel).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>

        {isBorrower && (
          <label className="block text-sm font-medium text-slate-700">
            Loại thành viên
            <select value={memberType} onChange={(e) => setMemberType(e.target.value)} className={inputClass}>
              <option value="student">Sinh viên</option>
              <option value="staff">Nhân viên</option>
              <option value="faculty">Giảng viên</option>
            </select>
          </label>
        )}

        {error && <p className="text-sm text-red-600">{error}</p>}

        <button
          type="submit"
          disabled={submitting}
          className="inline-flex items-center gap-1.5 rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
        >
          <UserPlus size={16} />
          {submitting ? "Đang tạo..." : "Tạo tài khoản"}
        </button>
      </form>
    </AppShell>
  );
}
