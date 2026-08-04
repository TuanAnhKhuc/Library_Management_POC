import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import AppShell from "../components/AppShell";
import Badge from "../components/Badge";
import Pagination from "../components/Pagination";
import Table from "../components/Table";
import { useAuth } from "../context/AuthContext";
import { Category, ItemSearchResult, ItemType, listCategories, searchItems } from "../lib/api";

const typeLabel: Record<ItemType, string> = {
  book: "Sách",
  thesis: "Luận án",
  paper: "Bài báo",
};

const PAGE_SIZE = 10;

export default function CatalogSearch() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const isAdminLike = user?.role === "admin" || user?.role === "librarian";

  // Đọc q/category_id từ URL lúc vào trang (VD điều hướng từ trang chủ) — chỉ
  // đọc 1 lần lúc mount, sau đó filter hoàn toàn quản lý bằng state nội bộ.
  const [searchParams] = useSearchParams();
  const [q, setQ] = useState(searchParams.get("q") ?? "");
  const [type, setType] = useState<ItemType | "">("");
  const [categoryId, setCategoryId] = useState<number | "">(() => {
    const raw = searchParams.get("category_id");
    return raw ? Number(raw) : "";
  });
  const [availableOnly, setAvailableOnly] = useState(false);
  const [page, setPage] = useState(1);

  const [categories, setCategories] = useState<Category[]>([]);
  const [results, setResults] = useState<ItemSearchResult[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    listCategories()
      .then(setCategories)
      .catch(() => {});
  }, []);

  useEffect(() => {
    setLoading(true);
    setError(null);
    searchItems({
      q: q || undefined,
      type: type || undefined,
      category_id: categoryId === "" ? undefined : categoryId,
      available_only: availableOnly,
      page,
      page_size: PAGE_SIZE,
    })
      .then((res) => {
        setResults(res.items);
        setTotal(res.total);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Lỗi tra cứu"))
      .finally(() => setLoading(false));
  }, [q, type, categoryId, availableOnly, page]);

  return (
    <AppShell>
      <div className="mb-6 flex items-center justify-between">
        <h1 className="text-xl font-semibold text-slate-900">Tra cứu sách &amp; tài liệu</h1>
        {isAdminLike && (
          <div className="flex gap-2">
            <button
              onClick={() => navigate("/admin/items/bulk-import")}
              className="rounded-md border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              Nhập hàng loạt
            </button>
            <button
              onClick={() => navigate("/admin/items/new")}
              className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800"
            >
              + Thêm sách/tài liệu
            </button>
          </div>
        )}
      </div>

      <div className="mb-4 flex flex-wrap gap-3 rounded-xl bg-white p-4 shadow-sm">
        <input
          placeholder="Tìm theo tên sách, tác giả..."
          value={q}
          onChange={(e) => {
            setPage(1);
            setQ(e.target.value);
          }}
          className="min-w-[240px] flex-1 rounded-md border border-slate-300 px-3 py-2 text-sm"
        />
        <select
          value={type}
          onChange={(e) => {
            setPage(1);
            setType(e.target.value as ItemType | "");
          }}
          className="rounded-md border border-slate-300 px-3 py-2 text-sm"
        >
          <option value="">Tất cả loại</option>
          <option value="book">Sách</option>
          <option value="thesis">Luận án</option>
          <option value="paper">Bài báo</option>
        </select>
        <select
          value={categoryId}
          onChange={(e) => {
            setPage(1);
            setCategoryId(e.target.value ? Number(e.target.value) : "");
          }}
          className="rounded-md border border-slate-300 px-3 py-2 text-sm"
        >
          <option value="">Tất cả danh mục</option>
          {categories.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
        <label className="flex items-center gap-2 text-sm text-slate-700">
          <input
            type="checkbox"
            checked={availableOnly}
            onChange={(e) => {
              setPage(1);
              setAvailableOnly(e.target.checked);
            }}
          />
          Chỉ hiện còn sẵn
        </label>
      </div>

      {error && <p className="mb-4 text-sm text-red-600">{error}</p>}

      <Table<ItemSearchResult>
        rows={results}
        onRowClick={(row) => navigate(`/catalog/items/${row.id}`)}
        emptyMessage={loading ? "Đang tải..." : "Không tìm thấy kết quả"}
        columns={[
          {
            key: "title",
            header: "Tiêu đề",
            render: (r) => <span className="font-medium">{r.title}</span>,
          },
          {
            key: "type",
            header: "Loại",
            render: (r) => <Badge label={typeLabel[r.type]} tone={r.type} />,
          },
          {
            key: "authors",
            header: "Tác giả",
            render: (r) => r.authors.map((a) => a.full_name).join(", ") || "—",
          },
          {
            key: "availability",
            header: "Tình trạng",
            render: (r) =>
              r.available_copies > 0 || r.has_digital_resource ? (
                <Badge
                  label={r.type === "book" ? `Còn ${r.available_copies}/${r.total_copies}` : "Có sẵn"}
                  tone="available"
                />
              ) : (
                <Badge label="Hết" tone="borrowed" />
              ),
          },
        ]}
      />

      <Pagination page={page} pageSize={PAGE_SIZE} total={total} onPageChange={setPage} />
    </AppShell>
  );
}
