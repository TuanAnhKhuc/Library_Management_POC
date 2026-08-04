import { FormEvent, useEffect, useState } from "react";
import { ClipboardList, Save } from "lucide-react";
import { useNavigate } from "react-router-dom";
import AppShell from "../components/AppShell";
import {
  Copy,
  ItemSearchResult,
  Member,
  createWalkinLoan,
  listCopies,
  searchItems,
  searchMembers,
} from "../lib/api";

const inputClass =
  "mt-1 block w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-slate-500 focus:outline-none focus:ring-1 focus:ring-slate-500";

export default function WalkinLoanForm() {
  const navigate = useNavigate();

  const [memberQuery, setMemberQuery] = useState("");
  const [memberResults, setMemberResults] = useState<Member[]>([]);
  const [selectedMember, setSelectedMember] = useState<Member | null>(null);

  const [itemQuery, setItemQuery] = useState("");
  const [itemResults, setItemResults] = useState<ItemSearchResult[]>([]);
  const [selectedItem, setSelectedItem] = useState<ItemSearchResult | null>(null);

  const [availableCopies, setAvailableCopies] = useState<Copy[]>([]);
  const [selectedCopyId, setSelectedCopyId] = useState<number | "">("");

  const [dueAt, setDueAt] = useState("");
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (selectedMember || !memberQuery) {
      setMemberResults([]);
      return;
    }
    searchMembers(memberQuery).then(setMemberResults).catch(() => {});
  }, [memberQuery, selectedMember]);

  useEffect(() => {
    if (selectedItem || !itemQuery) {
      setItemResults([]);
      return;
    }
    searchItems({ q: itemQuery, page: 1, page_size: 10 })
      .then((res) => setItemResults(res.items))
      .catch(() => {});
  }, [itemQuery, selectedItem]);

  useEffect(() => {
    if (!selectedItem) {
      setAvailableCopies([]);
      setSelectedCopyId("");
      return;
    }
    listCopies(selectedItem.id)
      .then((copies) => {
        const available = copies.filter((c) => c.status === "available");
        setAvailableCopies(available);
        setSelectedCopyId(available[0]?.id ?? "");
      })
      .catch(() => {});
  }, [selectedItem]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!selectedMember || !selectedCopyId) return;
    setError(null);
    setSubmitting(true);
    try {
      await createWalkinLoan({
        member_user_id: selectedMember.user_id,
        copy_id: Number(selectedCopyId),
        due_at: dueAt || null,
        note: note || null,
      });
      navigate("/admin/loans");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Lập phiếu mượn thất bại");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AppShell>
      <h1 className="mb-4 flex items-center gap-2 text-xl font-semibold text-slate-900">
        <ClipboardList size={20} />
        Lập phiếu mượn hộ
      </h1>
      <form onSubmit={handleSubmit} className="max-w-2xl space-y-4 rounded-xl bg-white p-6 shadow-sm">
        <div>
          <span className="block text-sm font-medium text-slate-700">Thành viên</span>
          {selectedMember ? (
            <div className="mt-1 flex items-center justify-between rounded-md border border-slate-300 px-3 py-2 text-sm">
              <span>
                {selectedMember.display_name} — {selectedMember.member_code} ({selectedMember.email})
              </span>
              <button
                type="button"
                onClick={() => {
                  setSelectedMember(null);
                  setMemberQuery("");
                }}
                className="text-xs text-slate-500 hover:underline"
              >
                Đổi
              </button>
            </div>
          ) : (
            <>
              <input
                value={memberQuery}
                onChange={(e) => setMemberQuery(e.target.value)}
                placeholder="Tìm theo tên, email, mã thành viên..."
                className={inputClass}
              />
              {memberResults.length > 0 && (
                <div className="mt-1 max-h-40 overflow-y-auto rounded-md border border-slate-300">
                  {memberResults.map((m) => (
                    <button
                      type="button"
                      key={m.user_id}
                      onClick={() => setSelectedMember(m)}
                      className="block w-full px-3 py-2 text-left text-sm hover:bg-slate-50"
                    >
                      {m.display_name} — {m.member_code} ({m.email})
                    </button>
                  ))}
                </div>
              )}
            </>
          )}
        </div>

        <div>
          <span className="block text-sm font-medium text-slate-700">Sách/tài liệu</span>
          {selectedItem ? (
            <div className="mt-1 flex items-center justify-between rounded-md border border-slate-300 px-3 py-2 text-sm">
              <span>{selectedItem.title}</span>
              <button
                type="button"
                onClick={() => {
                  setSelectedItem(null);
                  setItemQuery("");
                }}
                className="text-xs text-slate-500 hover:underline"
              >
                Đổi
              </button>
            </div>
          ) : (
            <>
              <input
                value={itemQuery}
                onChange={(e) => setItemQuery(e.target.value)}
                placeholder="Tìm theo tên sách..."
                className={inputClass}
              />
              {itemResults.length > 0 && (
                <div className="mt-1 max-h-40 overflow-y-auto rounded-md border border-slate-300">
                  {itemResults.map((it) => (
                    <button
                      type="button"
                      key={it.id}
                      onClick={() => setSelectedItem(it)}
                      className="block w-full px-3 py-2 text-left text-sm hover:bg-slate-50"
                    >
                      {it.title} — còn {it.available_copies}/{it.total_copies}
                    </button>
                  ))}
                </div>
              )}
            </>
          )}
        </div>

        {selectedItem && (
          <label className="block text-sm font-medium text-slate-700">
            Bản sao (mã vạch đang cầm trên tay)
            <select
              required
              value={selectedCopyId}
              onChange={(e) => setSelectedCopyId(Number(e.target.value))}
              className={inputClass}
            >
              <option value="" disabled>
                {availableCopies.length === 0 ? "Không còn bản sao trống" : "Chọn bản sao"}
              </option>
              {availableCopies.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.barcode} {c.shelf_location ? `(${c.shelf_location})` : ""}
                </option>
              ))}
            </select>
          </label>
        )}

        <label className="block text-sm font-medium text-slate-700">
          Hạn trả (bỏ trống để dùng mặc định theo cấu hình hệ thống)
          <input type="date" value={dueAt} onChange={(e) => setDueAt(e.target.value)} className={inputClass} />
        </label>

        <label className="block text-sm font-medium text-slate-700">
          Ghi chú
          <textarea value={note} onChange={(e) => setNote(e.target.value)} rows={3} className={inputClass} />
        </label>

        {error && <p className="text-sm text-red-600">{error}</p>}

        <button
          type="submit"
          disabled={submitting || !selectedMember || !selectedCopyId}
          className="inline-flex items-center gap-1.5 rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
        >
          <Save size={16} />
          {submitting ? "Đang lưu..." : "Lập phiếu mượn"}
        </button>
      </form>
    </AppShell>
  );
}
