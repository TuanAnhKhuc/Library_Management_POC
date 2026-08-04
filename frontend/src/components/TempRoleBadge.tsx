import { Clock } from "lucide-react";
import { useEffect, useState } from "react";
import { UserRole } from "../lib/api";

const roleLabel: Record<UserRole, string> = {
  admin: "Admin",
  librarian: "Cán bộ (Thủ thư)",
  student: "Sinh viên",
  staff: "Nhân viên",
};

function formatRemaining(ms: number): string {
  if (ms <= 0) return "00:00";
  const totalSeconds = Math.floor(ms / 1000);
  const h = Math.floor(totalSeconds / 3600);
  const m = Math.floor((totalSeconds % 3600) / 60);
  const s = totalSeconds % 60;
  const pad = (n: number) => String(n).padStart(2, "0");
  return h > 0 ? `${pad(h)}:${pad(m)}:${pad(s)}` : `${pad(m)}:${pad(s)}`;
}

export default function TempRoleBadge({
  tempRole,
  expiresAt,
}: {
  tempRole: UserRole | null;
  expiresAt: string | null;
}) {
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    if (!expiresAt) return;
    const interval = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(interval);
  }, [expiresAt]);

  if (!tempRole || !expiresAt) return null;
  const remaining = new Date(expiresAt).getTime() - now;
  if (remaining <= 0) return null;

  return (
    <span className="inline-flex items-center gap-1 whitespace-nowrap rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-medium text-amber-800">
      <Clock size={12} />
      Tạm: {roleLabel[tempRole]} còn{" "}
      <span className="font-mono">{formatRemaining(remaining)}</span>
    </span>
  );
}
