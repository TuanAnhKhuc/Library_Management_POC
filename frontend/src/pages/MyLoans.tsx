import { useEffect, useState } from "react";
import { BookMarked, XCircle } from "lucide-react";
import { useNavigate } from "react-router-dom";
import AppShell from "../components/AppShell";
import AutoApproveBadge from "../components/AutoApproveBadge";
import Badge from "../components/Badge";
import ConfirmButton from "../components/ConfirmButton";
import Table from "../components/Table";
import { Loan, LoanStatus, cancelLoan, listMyLoans } from "../lib/api";

const statusLabel: Record<LoanStatus, string> = {
  requested: "Chờ duyệt",
  borrowed: "Đang mượn",
  returned: "Đã trả",
  rejected: "Bị từ chối",
  cancelled: "Đã huỷ",
};

export default function MyLoans() {
  const navigate = useNavigate();
  const [loans, setLoans] = useState<Loan[]>([]);
  const [error, setError] = useState<string | null>(null);

  function reload() {
    listMyLoans()
      .then(setLoans)
      .catch((err) => setError(err instanceof Error ? err.message : "Không tải được danh sách"));
  }

  useEffect(reload, []);

  // Poll định kỳ để trạng thái tự chuyển "Đang mượn" ngay khi tới hạn duyệt tự
  // động — cơ chế duyệt thực tế nằm ở backend (lazy-check khi có request đọc),
  // polling ở đây chỉ để tạo request đọc đó ngay cả khi người dùng không thao
  // tác gì trên trang.
  useEffect(() => {
    const interval = setInterval(reload, 20000);
    return () => clearInterval(interval);
  }, []);

  async function handleCancel(loanId: number) {
    await cancelLoan(loanId);
    reload();
  }

  return (
    <AppShell>
      <h1 className="mb-4 flex items-center gap-2 text-xl font-semibold text-slate-900">
        <BookMarked size={20} />
        Sách của tôi
      </h1>
      {error && <p className="mb-4 text-sm text-red-600">{error}</p>}
      <Table<Loan>
        rows={loans}
        onRowClick={(loan) => navigate(`/catalog/items/${loan.item.id}`)}
        emptyMessage="Bạn chưa mượn tài liệu nào"
        columns={[
          { key: "title", header: "Tài liệu", render: (l) => l.item.title },
          { key: "barcode", header: "Mã vạch", render: (l) => l.book_copy.barcode },
          {
            key: "status",
            header: "Trạng thái",
            render: (l) => (
              <div className="flex gap-1">
                <Badge label={statusLabel[l.status]} tone={l.status} />
                {l.is_overdue && <Badge label="Quá hạn" tone="overdue" />}
              </div>
            ),
          },
          {
            key: "auto_approve",
            header: "Duyệt",
            render: (l) => (l.status === "requested" ? <AutoApproveBadge autoApproveAt={l.auto_approve_at} /> : "—"),
          },
          { key: "due_at", header: "Hạn trả", render: (l) => l.due_at ?? "—" },
          {
            key: "actions",
            header: "",
            render: (l) =>
              l.status === "requested" ? (
                <ConfirmButton
                  label="Huỷ yêu cầu"
                  icon={XCircle}
                  confirmMessage="Huỷ yêu cầu mượn này?"
                  onConfirm={() => handleCancel(l.id)}
                />
              ) : null,
          },
        ]}
      />
    </AppShell>
  );
}
