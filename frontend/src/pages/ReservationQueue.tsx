import { useEffect, useState } from "react";
import { Check, ClipboardList } from "lucide-react";
import AppShell from "../components/AppShell";
import Badge from "../components/Badge";
import ConfirmButton from "../components/ConfirmButton";
import Pagination from "../components/Pagination";
import Table from "../components/Table";
import { Reservation, ReservationStatus, fulfillReservation, listReservations } from "../lib/api";

const statusLabel: Record<ReservationStatus, string> = {
  waiting: "Đang chờ",
  ready: "Sẵn sàng — chờ lấy",
  fulfilled: "Đã lấy",
  cancelled: "Đã huỷ",
  expired: "Hết hạn lấy",
};

const PAGE_SIZE = 15;

export default function ReservationQueue() {
  const [status, setStatus] = useState<ReservationStatus | "">("");
  const [memberQ, setMemberQ] = useState("");
  const [itemQ, setItemQ] = useState("");
  const [page, setPage] = useState(1);

  const [reservations, setReservations] = useState<Reservation[]>([]);
  const [total, setTotal] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  function reload() {
    setLoading(true);
    setError(null);
    listReservations({
      status: status || undefined,
      member_q: memberQ || undefined,
      item_q: itemQ || undefined,
      page,
      page_size: PAGE_SIZE,
    })
      .then((res) => {
        setReservations(res.items);
        setTotal(res.total);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Lỗi tải danh sách"))
      .finally(() => setLoading(false));
  }

  useEffect(reload, [status, memberQ, itemQ, page]);

  // Poll định kỳ: vừa đồng bộ số liệu, vừa tự tạo request đọc kích hoạt
  // lazy-check hết hạn giữ chỗ ở backend, cùng cơ chế với LoanQueue.tsx.
  useEffect(() => {
    const interval = setInterval(reload, 20000);
    return () => clearInterval(interval);
  }, [status, memberQ, itemQ, page]);

  async function handleFulfill(reservationId: number) {
    await fulfillReservation(reservationId);
    reload();
  }

  return (
    <AppShell>
      <div className="mb-6 flex items-center justify-between">
        <h1 className="flex items-center gap-2 text-xl font-semibold text-slate-900">
          <ClipboardList size={20} />
          Hàng đợi đặt trước
        </h1>
      </div>

      <div className="mb-4 flex flex-wrap gap-3 rounded-xl bg-white p-4 shadow-sm">
        <input
          placeholder="Tìm theo tên/email/mã thành viên..."
          value={memberQ}
          onChange={(e) => {
            setPage(1);
            setMemberQ(e.target.value);
          }}
          className="min-w-[220px] flex-1 rounded-md border border-slate-300 px-3 py-2 text-sm"
        />
        <input
          placeholder="Tìm theo tên tài liệu..."
          value={itemQ}
          onChange={(e) => {
            setPage(1);
            setItemQ(e.target.value);
          }}
          className="min-w-[220px] flex-1 rounded-md border border-slate-300 px-3 py-2 text-sm"
        />
        <select
          value={status}
          onChange={(e) => {
            setPage(1);
            setStatus(e.target.value as ReservationStatus | "");
          }}
          className="rounded-md border border-slate-300 px-3 py-2 text-sm"
        >
          <option value="">Tất cả trạng thái</option>
          {Object.entries(statusLabel).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </div>

      {error && <p className="mb-4 text-sm text-red-600">{error}</p>}

      <Table<Reservation>
        rows={reservations}
        emptyMessage={loading ? "Đang tải..." : "Không có yêu cầu đặt trước nào"}
        columns={[
          { key: "member", header: "Thành viên", render: (r) => `${r.member.display_name} (${r.member.member_code})` },
          { key: "item", header: "Tài liệu", render: (r) => r.item.title },
          {
            key: "status",
            header: "Trạng thái",
            render: (r) => <Badge label={statusLabel[r.status]} tone={r.status} />,
          },
          {
            key: "position",
            header: "Vị trí",
            render: (r) => (r.status === "waiting" ? r.queue_position : "—"),
          },
          {
            key: "pickup",
            header: "Hạn lấy",
            render: (r) =>
              r.status === "ready" && r.pickup_expires_at
                ? new Date(r.pickup_expires_at).toLocaleString("vi-VN")
                : "—",
          },
          {
            key: "actions",
            header: "",
            render: (r) =>
              r.status === "ready" ? (
                <ConfirmButton
                  label="Xác nhận đã lấy"
                  icon={Check}
                  confirmMessage="Xác nhận thành viên đã nhận bản sao đang giữ?"
                  onConfirm={() => handleFulfill(r.id)}
                  className="text-sm text-slate-900 hover:underline"
                />
              ) : null,
          },
        ]}
      />

      <Pagination page={page} pageSize={PAGE_SIZE} total={total} onPageChange={setPage} />
    </AppShell>
  );
}
