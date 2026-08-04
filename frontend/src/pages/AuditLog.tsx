import { useEffect, useState } from "react";
import { History } from "lucide-react";
import AppShell from "../components/AppShell";
import Pagination from "../components/Pagination";
import Table from "../components/Table";
import { AuditLogEntry, listAuditLog } from "../lib/api";

const PAGE_SIZE = 20;

export default function AuditLog() {
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);

  const [entries, setEntries] = useState<AuditLogEntry[]>([]);
  const [total, setTotal] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  function reload() {
    setLoading(true);
    setError(null);
    listAuditLog({ q: q || undefined, page, page_size: PAGE_SIZE })
      .then((res) => {
        setEntries(res.items);
        setTotal(res.total);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Lỗi tải nhật ký"))
      .finally(() => setLoading(false));
  }

  useEffect(reload, [q, page]);

  return (
    <AppShell>
      <h1 className="mb-4 flex items-center gap-2 text-xl font-semibold text-slate-900">
        <History size={20} />
        Nhật ký hành động admin
      </h1>

      <div className="mb-4 flex flex-wrap gap-3 rounded-xl bg-white p-4 shadow-sm">
        <input
          placeholder="Tìm theo người thực hiện, hành động, chi tiết..."
          value={q}
          onChange={(e) => {
            setPage(1);
            setQ(e.target.value);
          }}
          className="min-w-[280px] flex-1 rounded-md border border-slate-300 px-3 py-2 text-sm"
        />
      </div>

      {error && <p className="mb-4 text-sm text-red-600">{error}</p>}

      <Table<AuditLogEntry>
        rows={entries}
        emptyMessage={loading ? "Đang tải..." : "Chưa có hành động nào được ghi nhận"}
        columns={[
          {
            key: "created_at",
            header: "Thời gian",
            render: (e) => new Date(e.created_at).toLocaleString("vi-VN"),
          },
          {
            key: "actor",
            header: "Người thực hiện",
            render: (e) => (
              <div>
                <div>{e.actor_display_name}</div>
                <div className="text-xs text-slate-400">{e.actor_email}</div>
              </div>
            ),
          },
          {
            key: "action",
            header: "Hành động",
            render: (e) => (
              <code className="rounded bg-slate-100 px-1.5 py-0.5 text-xs">{e.action}</code>
            ),
          },
          {
            key: "target",
            header: "Đối tượng",
            render: (e) => (e.target_type ? `${e.target_type} #${e.target_id}` : "—"),
          },
          { key: "detail", header: "Chi tiết", render: (e) => e.detail ?? "—" },
        ]}
      />

      <Pagination page={page} pageSize={PAGE_SIZE} total={total} onPageChange={setPage} />
    </AppShell>
  );
}
