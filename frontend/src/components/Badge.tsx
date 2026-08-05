import { TONE_ICONS } from "../lib/icons";

const COLORS: Record<string, string> = {
  available: "bg-green-100 text-green-800",
  borrowed: "bg-amber-100 text-amber-800",
  lost: "bg-red-100 text-red-800",
  damaged: "bg-red-100 text-red-800",
  reserved: "bg-blue-100 text-blue-800",
  on_hold: "bg-sky-100 text-sky-800",
  waiting: "bg-blue-100 text-blue-800",
  ready: "bg-green-100 text-green-800",
  fulfilled: "bg-green-100 text-green-800",
  expired: "bg-slate-200 text-slate-600",
  book: "bg-slate-100 text-slate-700",
  thesis: "bg-purple-100 text-purple-700",
  paper: "bg-indigo-100 text-indigo-700",
  requested: "bg-blue-100 text-blue-800",
  returned: "bg-green-100 text-green-800",
  rejected: "bg-red-100 text-red-800",
  cancelled: "bg-slate-200 text-slate-600",
  overdue: "bg-red-100 text-red-800",
  admin: "bg-violet-100 text-violet-800",
  librarian: "bg-indigo-100 text-indigo-700",
  student: "bg-slate-100 text-slate-700",
  staff: "bg-teal-100 text-teal-700",
  active: "bg-green-100 text-green-800",
  suspended: "bg-red-100 text-red-800",
  locked: "bg-red-100 text-red-800",
};

export default function Badge({ label, tone }: { label: string; tone: string }) {
  const cls = COLORS[tone] ?? "bg-slate-100 text-slate-700";
  const Icon = TONE_ICONS[tone];
  return (
    <span className={`inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ${cls}`}>
      {Icon && <Icon size={12} strokeWidth={2.5} />}
      {label}
    </span>
  );
}
