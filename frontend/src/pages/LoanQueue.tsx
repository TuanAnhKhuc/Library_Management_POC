import { useEffect, useState } from "react";
import { Ban, Check, ClipboardList, Plus } from "lucide-react";
import { useNavigate, useSearchParams } from "react-router-dom";
import ApprovalIndicator from "../components/ApprovalIndicator";
import AppShell from "../components/AppShell";
import Badge from "../components/Badge";
import ConfirmButton from "../components/ConfirmButton";
import Pagination from "../components/Pagination";
import Table from "../components/Table";
import {
  Loan,
  LoanStatus,
  approveLoan,
  listLoans,
  rejectLoan,
  returnLoan,
} from "../lib/api";

const statusLabel: Record<LoanStatus, string> = {
  requested: "Chờ duyệt",
  borrowed: "Đang mượn",
  returned: "Đã trả",
  rejected: "Bị từ chối",
  cancelled: "Đã huỷ",
};

const PAGE_SIZE = 15;

export default function LoanQueue() {
  const navigate = useNavigate();
  // Cho phép trang khác (vd Quản lý người dùng, nút "Xem lịch sử") điều
  // hướng thẳng tới đây kèm sẵn bộ lọc, thay vì bắt admin gõ tay lại.
  const [searchParams] = useSearchParams();
  const [status, setStatus] = useState<LoanStatus | "">("");
  const [overdueOnly, setOverdueOnly] = useState(false);
  const [memberQ, setMemberQ] = useState(searchParams.get("member_q") ?? "");
  const [itemQ, setItemQ] = useState("");
  const [page, setPage] = useState(1);

  const [loans, setLoans] = useState<Loan[]>([]);
  const [total, setTotal] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  function reload() {
    setLoading(true);
    setError(null);
    listLoans({
      status: status || undefined,
      overdue_only: overdueOnly,
      member_q: memberQ || undefined,
      item_q: itemQ || undefined,
      page,
      page_size: PAGE_SIZE,
    })
      .then((res) => {
        setLoans(res.items);
        setTotal(res.total);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Lỗi tải danh sách"))
      .finally(() => setLoading(false));
  }

  useEffect(reload, [status, overdueOnly, memberQ, itemQ, page]);

  // Poll định kỳ: vừa để đồng bộ số liệu mới, vừa tự tạo request đọc kích hoạt
  // lazy-check auto-approve ở backend ngay cả khi không ai thao tác gì.
  useEffect(() => {
    const interval = setInterval(reload, 20000);
    return () => clearInterval(interval);
  }, [status, overdueOnly, memberQ, itemQ, page]);

  async function handleApprove(loanId: number) {
    await approveLoan(loanId);
    reload();
  }

  async function handleReject(loanId: number) {
    const reason = window.prompt("Lý do từ chối (tuỳ chọn):") ?? undefined;
    await rejectLoan(loanId, reason || undefined);
    reload();
  }

  async function handleReturn(loanId: number) {
    await returnLoan(loanId);
    reload();
  }

  return (
    <AppShell>
      <div className="mb-6 flex items-center justify-between">
        <h1 className="flex items-center gap-2 text-xl font-semibold text-slate-900">
          <ClipboardList size={20} />
          Quản lý mượn/trả
        </h1>
        <button
          onClick={() => navigate("/admin/loans/new")}
          className="inline-flex items-center gap-1.5 rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800"
        >
          <Plus size={16} />
          Lập phiếu mượn hộ
        </button>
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
            setStatus(e.target.value as LoanStatus | "");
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
        <label className="flex items-center gap-2 text-sm text-slate-700">
          <input
            type="checkbox"
            checked={overdueOnly}
            onChange={(e) => {
              setPage(1);
              setOverdueOnly(e.target.checked);
            }}
          />
          Chỉ hiện quá hạn
        </label>
      </div>

      {error && <p className="mb-4 text-sm text-red-600">{error}</p>}

      <p className="mb-2 flex items-center gap-2 text-xs text-slate-500">
        <span className="inline-block h-3 w-3 rounded-sm border-l-4 border-amber-400 bg-amber-50" />
        Hàng tô vàng: nhiều người cùng hỏi mượn 1 đầu sách — không tự động duyệt, cần cán bộ xem xét.
      </p>

      <Table<Loan>
        rows={loans}
        emptyMessage={loading ? "Đang tải..." : "Không có phiếu mượn nào"}
        rowClassName={(l) =>
          l.status === "requested" && l.auto_approve_at === null
            ? "bg-amber-50 border-l-4 border-amber-400"
            : ""
        }
        columns={[
          { key: "member", header: "Thành viên", render: (l) => `${l.member.display_name} (${l.member.member_code})` },
          { key: "item", header: "Tài liệu", render: (l) => l.item.title },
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
            render: (l) => <ApprovalIndicator loan={l} />,
          },
          { key: "due_at", header: "Hạn trả", render: (l) => l.due_at ?? "—" },
          {
            key: "actions",
            header: "",
            render: (l) => (
              <div className="flex gap-3">
                {l.status === "requested" && (
                  <>
                    <button
                      onClick={() => handleApprove(l.id)}
                      className="inline-flex items-center gap-1 text-sm text-slate-900 hover:underline"
                    >
                      <Check size={14} />
                      Duyệt
                    </button>
                    <ConfirmButton
                      label="Từ chối"
                      icon={Ban}
                      confirmMessage="Từ chối yêu cầu mượn này?"
                      onConfirm={() => handleReject(l.id)}
                    />
                  </>
                )}
                {l.status === "borrowed" && (
                  <ConfirmButton
                    label="Xác nhận trả"
                    icon={Check}
                    confirmMessage="Xác nhận đã nhận lại sách?"
                    onConfirm={() => handleReturn(l.id)}
                    className="text-sm text-slate-900 hover:underline"
                  />
                )}
              </div>
            ),
          },
        ]}
      />

      <Pagination page={page} pageSize={PAGE_SIZE} total={total} onPageChange={setPage} />
    </AppShell>
  );
}
