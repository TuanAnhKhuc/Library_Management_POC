import { Clock } from "lucide-react";
import { useEffect, useState } from "react";
import Badge from "./Badge";

function formatRemaining(ms: number): string {
  if (ms <= 0) return "00:00";
  const totalSeconds = Math.floor(ms / 1000);
  const h = Math.floor(totalSeconds / 3600);
  const m = Math.floor((totalSeconds % 3600) / 60);
  const s = totalSeconds % 60;
  const pad = (n: number) => String(n).padStart(2, "0");
  return h > 0 ? `${pad(h)}:${pad(m)}:${pad(s)}` : `${pad(m)}:${pad(s)}`;
}

export default function AutoApproveBadge({ autoApproveAt }: { autoApproveAt: string | null }) {
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    if (!autoApproveAt) return;
    const interval = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(interval);
  }, [autoApproveAt]);

  if (!autoApproveAt) {
    return <Badge label="Cán bộ đang xem xét" tone="requested" />;
  }

  const remaining = new Date(autoApproveAt).getTime() - now;
  return (
    <span className="inline-flex items-center gap-1 text-xs text-slate-600">
      <Clock size={12} />
      Tự động duyệt sau{" "}
      <span className="font-mono font-medium text-slate-900">{formatRemaining(remaining)}</span>
    </span>
  );
}
