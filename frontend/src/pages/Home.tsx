import { FormEvent, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import AppShell from "../components/AppShell";
import BookCard from "../components/BookCard";
import { useAuth } from "../context/AuthContext";
import {
  CatalogStats,
  Category,
  ItemSearchResult,
  getCatalogStats,
  getLoanPendingSummary,
  listCategories,
  listMyLoans,
  searchItems,
} from "../lib/api";

export default function Home() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const isBorrower = user?.role === "student" || user?.role === "staff";
  const isStaff = user?.role === "admin" || user?.role === "librarian";

  const [q, setQ] = useState("");
  const [stats, setStats] = useState<CatalogStats | null>(null);
  const [categories, setCategories] = useState<Category[]>([]);
  const [newest, setNewest] = useState<ItemSearchResult[]>([]);
  const [popular, setPopular] = useState<ItemSearchResult[]>([]);
  const [myActiveLoans, setMyActiveLoans] = useState<number | null>(null);
  const [pendingCount, setPendingCount] = useState<number | null>(null);

  useEffect(() => {
    getCatalogStats().then(setStats).catch(() => {});
    listCategories().then(setCategories).catch(() => {});
    searchItems({ sort: "newest", page_size: 6 })
      .then((res) => setNewest(res.items))
      .catch(() => {});
    searchItems({ sort: "popular", page_size: 6 })
      .then((res) => setPopular(res.items))
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (isBorrower) {
      listMyLoans()
        .then((loans) => setMyActiveLoans(loans.filter((l) => l.status === "requested" || l.status === "borrowed").length))
        .catch(() => {});
    }
    if (isStaff) {
      getLoanPendingSummary()
        .then((summary) => setPendingCount(summary.pending_count))
        .catch(() => {});
    }
  }, [isBorrower, isStaff]);

  function handleSearch(e: FormEvent) {
    e.preventDefault();
    navigate(`/catalog${q ? `?q=${encodeURIComponent(q)}` : ""}`);
  }

  const topLevelCategories = categories.filter((c) => c.parent_id === null);

  return (
    <AppShell>
      {/* Hero */}
      <div className="mb-8 rounded-2xl bg-slate-900 px-8 py-12 text-white">
        <h1 className="text-2xl font-semibold sm:text-3xl">Thư viện POC</h1>
        <p className="mt-2 max-w-xl text-sm text-slate-300">
          Tra cứu sách, luận án, bài báo — mượn tài liệu vật lý hoặc tải tài liệu số ngay tại đây.
        </p>
        <form onSubmit={handleSearch} className="mt-6 flex max-w-xl gap-2">
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Tìm theo tên sách, tác giả..."
            className="flex-1 rounded-md border-0 px-4 py-2.5 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-slate-400"
          />
          <button
            type="submit"
            className="rounded-md bg-white px-5 py-2.5 text-sm font-medium text-slate-900 hover:bg-slate-100"
          >
            Tìm kiếm
          </button>
        </form>
      </div>

      {/* Lối vào nhanh theo vai trò */}
      {(isBorrower || isStaff) && (
        <div className="mb-8 flex flex-wrap gap-3">
          {isBorrower && myActiveLoans !== null && (
            <button
              onClick={() => navigate("/loans/me")}
              className="flex items-center gap-3 rounded-xl border border-slate-200 bg-white px-5 py-3 text-left shadow-sm hover:bg-slate-50"
            >
              <span className="text-2xl font-semibold text-slate-900">{myActiveLoans}</span>
              <span className="text-sm text-slate-600">
                sách đang mượn/chờ duyệt
                <br />
                <span className="text-xs text-slate-400">Xem "Sách của tôi" →</span>
              </span>
            </button>
          )}
          {isStaff && pendingCount !== null && (
            <button
              onClick={() => navigate("/admin/loans")}
              className="flex items-center gap-3 rounded-xl border border-slate-200 bg-white px-5 py-3 text-left shadow-sm hover:bg-slate-50"
            >
              <span className="text-2xl font-semibold text-slate-900">{pendingCount}</span>
              <span className="text-sm text-slate-600">
                phiếu chờ duyệt
                <br />
                <span className="text-xs text-slate-400">Xử lý ngay →</span>
              </span>
            </button>
          )}
        </div>
      )}

      {/* Dải số liệu */}
      {stats && (
        <div className="mb-10 grid grid-cols-2 gap-3 sm:grid-cols-4">
          {[
            { label: "Đầu sách/tài liệu", value: stats.total_items },
            { label: "Tổng bản sao", value: stats.total_copies },
            { label: "Còn sẵn để mượn", value: stats.available_copies },
            { label: "Tài liệu số", value: stats.total_digital_resources },
          ].map((s) => (
            <div key={s.label} className="rounded-xl border border-slate-200 bg-white p-4 text-center shadow-sm">
              <div className="text-2xl font-semibold text-slate-900">{s.value}</div>
              <div className="mt-1 text-xs text-slate-500">{s.label}</div>
            </div>
          ))}
        </div>
      )}

      {/* Danh mục nổi bật */}
      {topLevelCategories.length > 0 && (
        <div className="mb-10">
          <h2 className="mb-3 text-lg font-semibold text-slate-900">Duyệt theo danh mục</h2>
          <div className="flex flex-wrap gap-2">
            {topLevelCategories.map((c, i) => (
              <button
                key={c.id}
                onClick={() => navigate(`/catalog?category_id=${c.id}`)}
                className={`rounded-full px-4 py-1.5 text-sm font-medium ${
                  ["bg-slate-100 text-slate-700", "bg-purple-100 text-purple-700", "bg-indigo-100 text-indigo-700", "bg-teal-100 text-teal-700", "bg-amber-100 text-amber-800"][i % 5]
                } hover:opacity-80`}
              >
                {c.name}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Sách mới thêm */}
      {newest.length > 0 && (
        <div className="mb-10">
          <h2 className="mb-3 text-lg font-semibold text-slate-900">Mới thêm gần đây</h2>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
            {newest.map((item) => (
              <BookCard key={item.id} item={item} />
            ))}
          </div>
        </div>
      )}

      {/* Sách được mượn nhiều */}
      {popular.length > 0 && (
        <div className="mb-10">
          <h2 className="mb-3 text-lg font-semibold text-slate-900">Được mượn nhiều</h2>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
            {popular.map((item) => (
              <BookCard key={item.id} item={item} />
            ))}
          </div>
        </div>
      )}

      <div className="text-center">
        <button
          onClick={() => navigate("/catalog")}
          className="rounded-md border border-slate-300 px-5 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          Xem toàn bộ catalog →
        </button>
      </div>
    </AppShell>
  );
}
