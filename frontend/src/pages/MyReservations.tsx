import { useEffect, useState } from "react";
import { BookMarked, XCircle } from "lucide-react";
import { useNavigate } from "react-router-dom";
import AppShell from "../components/AppShell";
import Badge from "../components/Badge";
import ConfirmButton from "../components/ConfirmButton";
import Table from "../components/Table";
import { Reservation, ReservationStatus, cancelReservation, listMyReservations } from "../lib/api";

const statusLabel: Record<ReservationStatus, string> = {
  waiting: "Đang chờ",
  ready: "Sẵn sàng — đến lấy",
  fulfilled: "Đã lấy",
  cancelled: "Đã huỷ",
  expired: "Hết hạn lấy",
};

export default function MyReservations() {
  const navigate = useNavigate();
  const [reservations, setReservations] = useState<Reservation[]>([]);
  const [error, setError] = useState<string | null>(null);

  function reload() {
    listMyReservations()
      .then(setReservations)
      .catch((err) => setError(err instanceof Error ? err.message : "Không tải được danh sách"));
  }

  useEffect(reload, []);

  // Poll định kỳ: tự tạo request đọc để kích hoạt lazy-check hết hạn giữ chỗ
  // ở backend (maybe_expire_reservation), cùng cơ chế với MyLoans.tsx.
  useEffect(() => {
    const interval = setInterval(reload, 20000);
    return () => clearInterval(interval);
  }, []);

  async function handleCancel(reservationId: number) {
    await cancelReservation(reservationId);
    reload();
  }

  return (
    <AppShell>
      <h1 className="mb-4 flex items-center gap-2 text-xl font-semibold text-slate-900">
        <BookMarked size={20} />
        Đặt trước của tôi
      </h1>
      {error && <p className="mb-4 text-sm text-red-600">{error}</p>}
      <Table<Reservation>
        rows={reservations}
        onRowClick={(r) => navigate(`/catalog/items/${r.item.id}`)}
        emptyMessage="Bạn chưa đặt trước tài liệu nào"
        columns={[
          { key: "title", header: "Tài liệu", render: (r) => r.item.title },
          {
            key: "status",
            header: "Trạng thái",
            render: (r) => <Badge label={statusLabel[r.status]} tone={r.status} />,
          },
          {
            key: "position",
            header: "Vị trí hàng đợi",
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
              r.status === "waiting" || r.status === "ready" ? (
                <ConfirmButton
                  label="Huỷ"
                  icon={XCircle}
                  confirmMessage="Huỷ yêu cầu đặt trước này?"
                  onConfirm={() => handleCancel(r.id)}
                />
              ) : null,
          },
        ]}
      />
    </AppShell>
  );
}
