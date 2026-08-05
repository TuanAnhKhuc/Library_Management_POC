import { ChangeEvent, FormEvent, useEffect, useState } from "react";
import { Copy as CopyIcon, Download, MonitorSmartphone, Pencil, Plus, Trash2, Upload, XCircle } from "lucide-react";
import { useNavigate, useParams } from "react-router-dom";
import AppShell from "../components/AppShell";
import Badge from "../components/Badge";
import ConfirmButton from "../components/ConfirmButton";
import Table from "../components/Table";
import { useAuth } from "../context/AuthContext";
import {
  Copy,
  CopyStatus,
  DigitalResource,
  ItemDetail as ItemDetailType,
  ItemType,
  Loan,
  Reservation,
  cancelLoan,
  cancelReservation,
  createCopy,
  createReservation,
  deleteCopy,
  deleteDigitalResource,
  deleteItem,
  downloadDigitalResource,
  getItem,
  listCopies,
  listDigitalResources,
  listMyLoans,
  listMyReservations,
  requestLoan,
  updateCopy,
  uploadDigitalResource,
} from "../lib/api";

const typeLabel: Record<ItemType, string> = { book: "Sách", thesis: "Luận án", paper: "Bài báo" };
const statusLabel: Record<CopyStatus, string> = {
  available: "Còn sẵn",
  borrowed: "Đang mượn",
  lost: "Mất",
  damaged: "Hư hỏng",
  reserved: "Đã đặt trước",
  on_hold: "Đang giữ chỗ",
};
// on_hold bị loại khỏi dropdown admin tự sửa tay — trạng thái này chỉ nên
// đổi qua luồng hệ thống (reservations), staff set tay sẽ làm lệch dữ liệu
// với bản ghi Reservation đang giữ copy đó.
const manualStatusOptions = Object.entries(statusLabel).filter(([value]) => value !== "on_hold");

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export default function ItemDetail() {
  const { id } = useParams();
  const itemId = Number(id);
  const navigate = useNavigate();
  const { user } = useAuth();
  const isAdminLike = user?.role === "admin" || user?.role === "librarian";
  const isBorrower = user?.role === "student" || user?.role === "staff";

  const [item, setItem] = useState<ItemDetailType | null>(null);
  const [copies, setCopies] = useState<Copy[]>([]);
  const [resources, setResources] = useState<DigitalResource[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [newBarcode, setNewBarcode] = useState("");
  const [newLocation, setNewLocation] = useState("");
  const [uploading, setUploading] = useState(false);
  const [myLoan, setMyLoan] = useState<Loan | null>(null);
  const [requestNote, setRequestNote] = useState("");
  const [requesting, setRequesting] = useState(false);
  const [myReservation, setMyReservation] = useState<Reservation | null>(null);
  const [reserving, setReserving] = useState(false);

  function reload() {
    getItem(itemId).then(setItem).catch((err) => setError(err.message));
    listCopies(itemId).then(setCopies).catch(() => {});
    listDigitalResources(itemId).then(setResources).catch(() => {});
  }

  function refreshMyLoan() {
    if (!isBorrower) return;
    listMyLoans()
      .then((loans) => {
        const active = loans.find(
          (l) => l.item.id === itemId && (l.status === "requested" || l.status === "borrowed")
        );
        setMyLoan(active ?? null);
      })
      .catch(() => {});
  }

  function refreshMyReservation() {
    if (!isBorrower) return;
    listMyReservations()
      .then((reservations) => {
        const active = reservations.find(
          (r) => r.item.id === itemId && (r.status === "waiting" || r.status === "ready")
        );
        setMyReservation(active ?? null);
      })
      .catch(() => {});
  }

  useEffect(reload, [itemId]);
  useEffect(refreshMyLoan, [itemId, isBorrower]);
  useEffect(refreshMyReservation, [itemId, isBorrower]);

  async function handleRequestLoan(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setRequesting(true);
    try {
      await requestLoan(itemId, requestNote);
      setRequestNote("");
      refreshMyLoan();
      reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gửi yêu cầu mượn thất bại");
    } finally {
      setRequesting(false);
    }
  }

  async function handleCancelMyLoan() {
    if (!myLoan) return;
    await cancelLoan(myLoan.id);
    refreshMyLoan();
    reload();
  }

  async function handleReserve() {
    setError(null);
    setReserving(true);
    try {
      await createReservation(itemId);
      refreshMyReservation();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Đặt trước thất bại");
    } finally {
      setReserving(false);
    }
  }

  async function handleCancelMyReservation() {
    if (!myReservation) return;
    await cancelReservation(myReservation.id);
    refreshMyReservation();
    reload();
  }

  async function handleAddCopy(e: FormEvent) {
    e.preventDefault();
    try {
      await createCopy(itemId, { barcode: newBarcode, shelf_location: newLocation || null });
      setNewBarcode("");
      setNewLocation("");
      reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Thêm bản sao thất bại");
    }
  }

  async function handleCopyStatusChange(copy: Copy, status: CopyStatus) {
    await updateCopy(copy.id, { status });
    reload();
  }

  async function handleDeleteCopy(copyId: number) {
    await deleteCopy(copyId);
    reload();
  }

  async function handleUpload(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    try {
      await uploadDigitalResource(itemId, file);
      reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload thất bại");
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  }

  async function handleDownload(resourceId: number, fileName: string) {
    try {
      const blob = await downloadDigitalResource(resourceId);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = fileName;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Tải xuống thất bại");
    }
  }

  async function handleDeleteResource(resourceId: number) {
    await deleteDigitalResource(resourceId);
    reload();
  }

  async function handleDeleteItem() {
    await deleteItem(itemId);
    navigate("/catalog");
  }

  if (error && !item) {
    return (
      <AppShell>
        <p className="text-sm text-red-600">{error}</p>
      </AppShell>
    );
  }
  if (!item) {
    return (
      <AppShell>
        <p className="text-slate-500">Đang tải...</p>
      </AppShell>
    );
  }

  return (
    <AppShell>
      <div className="mb-4 flex items-start justify-between">
        <div>
          <div className="mb-1 flex items-center gap-2">
            <Badge label={typeLabel[item.type]} tone={item.type} />
            {item.availability.available_copies > 0 || item.availability.has_digital_resource ? (
              <Badge label="Còn sẵn" tone="available" />
            ) : (
              <Badge label="Hết" tone="borrowed" />
            )}
          </div>
          <h1 className="text-xl font-semibold text-slate-900">{item.title}</h1>
          {item.subtitle && <p className="text-slate-600">{item.subtitle}</p>}
        </div>
        {isAdminLike && (
          <div className="flex gap-3">
            <button
              onClick={() => navigate(`/admin/items/${item.id}/edit`)}
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50"
            >
              <Pencil size={14} />
              Sửa
            </button>
            <ConfirmButton
              label="Xoá"
              icon={Trash2}
              confirmMessage="Xoá sách/tài liệu này? Toàn bộ bản sao và file đính kèm sẽ bị xoá."
              onConfirm={handleDeleteItem}
              className="rounded-md border border-red-300 px-3 py-1.5 text-sm text-red-600 hover:bg-red-50"
            />
          </div>
        )}
      </div>

      {error && <p className="mb-4 text-sm text-red-600">{error}</p>}

      {isBorrower && (
        <div className="mb-6 rounded-xl bg-white p-4 shadow-sm">
          {myLoan ? (
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-sm text-slate-700">
                {myLoan.status === "requested"
                  ? "Bạn đã gửi yêu cầu mượn, đang chờ cán bộ duyệt."
                  : `Bạn đang mượn tài liệu này${myLoan.due_at ? ` — hạn trả ${myLoan.due_at}` : ""}.`}
              </p>
              {myLoan.status === "requested" && (
                <ConfirmButton
                  label="Huỷ yêu cầu"
                  icon={XCircle}
                  confirmMessage="Huỷ yêu cầu mượn này?"
                  onConfirm={handleCancelMyLoan}
                  className="text-sm text-red-600 hover:underline"
                />
              )}
            </div>
          ) : item.availability.available_copies > 0 ? (
            <form onSubmit={handleRequestLoan} className="flex flex-wrap items-end gap-3">
              <label className="min-w-[240px] flex-1 text-sm font-medium text-slate-700">
                Ghi chú (tuỳ chọn)
                <input
                  value={requestNote}
                  onChange={(e) => setRequestNote(e.target.value)}
                  placeholder="VD: cần gấp cho đồ án"
                  className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-slate-500 focus:outline-none focus:ring-1 focus:ring-slate-500"
                />
              </label>
              <button
                type="submit"
                disabled={requesting}
                className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
              >
                {requesting ? "Đang gửi..." : "Gửi yêu cầu mượn"}
              </button>
            </form>
          ) : myReservation ? (
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-sm text-slate-700">
                {myReservation.status === "waiting"
                  ? `Bạn đang chờ trong hàng đợi đặt trước — vị trí ${myReservation.queue_position}.`
                  : `Đã có bản sao giữ riêng cho bạn — hãy đến lấy trước ${
                      myReservation.pickup_expires_at
                        ? new Date(myReservation.pickup_expires_at).toLocaleString("vi-VN")
                        : ""
                    }.`}
              </p>
              <ConfirmButton
                label="Huỷ đặt trước"
                icon={XCircle}
                confirmMessage="Huỷ yêu cầu đặt trước này?"
                onConfirm={handleCancelMyReservation}
                className="text-sm text-red-600 hover:underline"
              />
            </div>
          ) : (
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-sm text-slate-500">Hiện không còn bản sao trống để mượn.</p>
              <button
                onClick={handleReserve}
                disabled={reserving}
                className="rounded-md border border-slate-300 px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
              >
                {reserving ? "Đang gửi..." : "Đặt trước"}
              </button>
            </div>
          )}
        </div>
      )}

      <div className="mb-6 grid grid-cols-2 gap-4 rounded-xl bg-white p-6 text-sm shadow-sm">
        {item.authors.length > 0 && (
          <div>
            <dt className="font-medium text-slate-500">Tác giả</dt>
            <dd>{item.authors.map((a) => a.full_name).join(", ")}</dd>
          </div>
        )}
        {item.categories.length > 0 && (
          <div>
            <dt className="font-medium text-slate-500">Danh mục</dt>
            <dd>{item.categories.map((c) => c.name).join(", ")}</dd>
          </div>
        )}
        {item.isbn && (
          <div>
            <dt className="font-medium text-slate-500">ISBN</dt>
            <dd>{item.isbn}</dd>
          </div>
        )}
        {item.doi && (
          <div>
            <dt className="font-medium text-slate-500">DOI</dt>
            <dd>{item.doi}</dd>
          </div>
        )}
        {item.publisher && (
          <div>
            <dt className="font-medium text-slate-500">Nhà xuất bản</dt>
            <dd>{item.publisher}</dd>
          </div>
        )}
        {item.published_year && (
          <div>
            <dt className="font-medium text-slate-500">Năm xuất bản</dt>
            <dd>{item.published_year}</dd>
          </div>
        )}
        {item.abstract && (
          <div className="col-span-2">
            <dt className="font-medium text-slate-500">Tóm tắt</dt>
            <dd className="whitespace-pre-wrap">{item.abstract}</dd>
          </div>
        )}
      </div>

      <h2 className="mb-2 flex items-center gap-2 text-lg font-semibold text-slate-900">
        <CopyIcon size={18} />
        Bản sao vật lý
      </h2>
      <Table<Copy>
        rows={copies}
        emptyMessage="Chưa có bản sao nào"
        columns={[
          { key: "barcode", header: "Mã vạch", render: (c) => c.barcode },
          { key: "location", header: "Vị trí", render: (c) => c.shelf_location ?? "—" },
          {
            key: "status",
            header: "Trạng thái",
            render: (c) =>
              isAdminLike ? (
                <select
                  value={c.status}
                  onChange={(e) => handleCopyStatusChange(c, e.target.value as CopyStatus)}
                  className="rounded-md border border-slate-300 px-2 py-1 text-xs"
                >
                  {manualStatusOptions.map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
              ) : (
                <Badge label={statusLabel[c.status]} tone={c.status} />
              ),
          },
          {
            key: "current_loan",
            header: "Người mượn / Hạn trả",
            render: (c) =>
              c.current_loan ? (
                <span className="text-slate-600">
                  {c.current_loan.member_code}
                  {c.current_loan.due_at
                    ? ` — hạn trả ${c.current_loan.due_at}`
                    : " — chưa duyệt"}
                </span>
              ) : (
                "—"
              ),
          },
          ...(isAdminLike
            ? [
                {
                  key: "actions",
                  header: "",
                  render: (c: Copy) => (
                    <ConfirmButton label="Xoá" icon={Trash2} onConfirm={() => handleDeleteCopy(c.id)} />
                  ),
                },
              ]
            : []),
        ]}
      />
      {isAdminLike && (
        <form onSubmit={handleAddCopy} className="mt-3 flex flex-wrap gap-2">
          <input
            required
            placeholder="Mã vạch"
            value={newBarcode}
            onChange={(e) => setNewBarcode(e.target.value)}
            className="rounded-md border border-slate-300 px-3 py-1.5 text-sm"
          />
          <input
            placeholder="Vị trí kệ (tuỳ chọn)"
            value={newLocation}
            onChange={(e) => setNewLocation(e.target.value)}
            className="rounded-md border border-slate-300 px-3 py-1.5 text-sm"
          />
          <button
            type="submit"
            className="inline-flex items-center gap-1.5 rounded-md bg-slate-900 px-3 py-1.5 text-sm font-medium text-white hover:bg-slate-800"
          >
            <Plus size={16} />
            Thêm bản sao
          </button>
        </form>
      )}

      <h2 className="mb-2 mt-8 flex items-center gap-2 text-lg font-semibold text-slate-900">
        <MonitorSmartphone size={18} />
        Tài liệu số
      </h2>
      <Table<DigitalResource>
        rows={resources}
        emptyMessage="Chưa có file nào"
        columns={[
          { key: "file_name", header: "Tên file", render: (r) => r.file_name },
          { key: "size", header: "Dung lượng", render: (r) => formatSize(r.size_bytes) },
          {
            key: "actions",
            header: "",
            render: (r) => (
              <div className="flex gap-3">
                <button
                  onClick={() => handleDownload(r.id, r.file_name)}
                  className="inline-flex items-center gap-1 text-sm text-slate-900 hover:underline"
                >
                  <Download size={14} />
                  Tải xuống
                </button>
                {isAdminLike && (
                  <ConfirmButton label="Xoá" icon={Trash2} onConfirm={() => handleDeleteResource(r.id)} />
                )}
              </div>
            ),
          },
        ]}
      />
      {isAdminLike && (
        <div className="mt-3">
          <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-slate-300 px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50">
            <Upload size={14} />
            {uploading ? "Đang tải lên..." : "Upload file"}
            <input type="file" className="hidden" onChange={handleUpload} disabled={uploading} />
          </label>
        </div>
      )}
    </AppShell>
  );
}
