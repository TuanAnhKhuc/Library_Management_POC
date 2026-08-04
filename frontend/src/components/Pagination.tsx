import { ChevronLeft, ChevronRight } from "lucide-react";

export default function Pagination({
  page,
  pageSize,
  total,
  onPageChange,
}: {
  page: number;
  pageSize: number;
  total: number;
  onPageChange: (page: number) => void;
}) {
  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  return (
    <div className="flex items-center justify-between px-1 py-3 text-sm text-slate-600">
      <span>
        Trang {page}/{totalPages} — {total} kết quả
      </span>
      <div className="flex gap-2">
        <button
          disabled={page <= 1}
          onClick={() => onPageChange(page - 1)}
          className="inline-flex items-center gap-1 rounded-md border border-slate-300 px-3 py-1 disabled:opacity-40"
        >
          <ChevronLeft size={14} />
          Trước
        </button>
        <button
          disabled={page >= totalPages}
          onClick={() => onPageChange(page + 1)}
          className="inline-flex items-center gap-1 rounded-md border border-slate-300 px-3 py-1 disabled:opacity-40"
        >
          Sau
          <ChevronRight size={14} />
        </button>
      </div>
    </div>
  );
}
