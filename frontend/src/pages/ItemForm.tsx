import { FormEvent, useEffect, useState } from "react";
import { BookPlus, CheckCircle2, Info, Loader2, Save, Wand2 } from "lucide-react";
import { useNavigate, useParams } from "react-router-dom";
import AppShell from "../components/AppShell";
import {
  Author,
  Category,
  ExtractedMetadata,
  ItemType,
  createItem,
  extractMetadata,
  getItem,
  listAuthors,
  listCategories,
  updateItem,
  uploadDigitalResource,
} from "../lib/api";

const extractionSourceLabel: Record<ExtractedMetadata["source"], string> = {
  doi_lookup: "Trích xuất từ DOI",
  isbn_lookup: "Trích xuất từ ISBN",
  pdf_metadata: "Chỉ đọc được metadata PDF — kiểm tra kỹ",
  ocr_fallback: "Trích xuất qua OCR (bản scan) — kiểm tra kỹ",
};

const inputClass =
  "mt-1 block w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-slate-500 focus:outline-none focus:ring-1 focus:ring-slate-500";

export default function ItemForm() {
  const { id } = useParams();
  const isEdit = Boolean(id);
  const navigate = useNavigate();

  const [type, setType] = useState<ItemType>("book");
  const [title, setTitle] = useState("");
  const [subtitle, setSubtitle] = useState("");
  const [isbn, setIsbn] = useState("");
  const [doi, setDoi] = useState("");
  const [publisher, setPublisher] = useState("");
  const [publishedYear, setPublishedYear] = useState("");
  const [language, setLanguage] = useState("");
  const [abstract, setAbstract] = useState("");
  const [authorIds, setAuthorIds] = useState<number[]>([]);
  const [categoryIds, setCategoryIds] = useState<number[]>([]);
  const [file, setFile] = useState<File | null>(null);

  const [authors, setAuthors] = useState<Author[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const [extracting, setExtracting] = useState(false);
  const [extractSource, setExtractSource] = useState<ExtractedMetadata["source"] | null>(null);
  const [suggestedAuthorNames, setSuggestedAuthorNames] = useState<string[]>([]);
  const [createdAuthorNames, setCreatedAuthorNames] = useState<string[]>([]);

  useEffect(() => {
    listAuthors().then(setAuthors).catch(() => {});
    listCategories().then(setCategories).catch(() => {});
  }, []);

  useEffect(() => {
    if (!id) return;
    getItem(Number(id)).then((item) => {
      setType(item.type);
      setTitle(item.title);
      setSubtitle(item.subtitle ?? "");
      setIsbn(item.isbn ?? "");
      setDoi(item.doi ?? "");
      setPublisher(item.publisher ?? "");
      setPublishedYear(item.published_year ? String(item.published_year) : "");
      setLanguage(item.language ?? "");
      setAbstract(item.abstract ?? "");
      setAuthorIds(item.authors.map((a) => a.id));
      setCategoryIds(item.categories.map((c) => c.id));
    });
  }, [id]);

  function toggle(list: number[], setList: (v: number[]) => void, value: number) {
    setList(list.includes(value) ? list.filter((v) => v !== value) : [...list, value]);
  }

  async function handleFileSelect(selected: File | null) {
    setFile(selected);
    setExtractSource(null);
    setSuggestedAuthorNames([]);
    setCreatedAuthorNames([]);
    if (!selected || selected.type !== "application/pdf") return;

    setExtracting(true);
    try {
      const result = await extractMetadata(selected);
      // Chỉ điền vào field đang trống — không bao giờ ghi đè nội dung đã gõ tay.
      if (result.title) setTitle((prev) => prev || result.title!);
      if (result.publisher) setPublisher((prev) => prev || result.publisher!);
      if (result.published_year) setPublishedYear((prev) => prev || String(result.published_year));
      if (result.abstract) setAbstract((prev) => prev || result.abstract!);
      if (result.isbn) setIsbn((prev) => prev || result.isbn!);
      if (result.doi) setDoi((prev) => prev || result.doi!);
      if (result.matched_author_ids.length > 0) {
        setAuthorIds((prev) => Array.from(new Set([...prev, ...result.matched_author_ids])));
      }
      if (result.created_author_names.length > 0) {
        // DOI đã xác minh qua CrossRef có thể vừa tự tạo Author mới ở
        // backend — nạp lại danh sách để checkbox tương ứng hiện ra.
        listAuthors().then(setAuthors).catch(() => {});
      }
      setSuggestedAuthorNames(result.suggested_author_names);
      setCreatedAuthorNames(result.created_author_names);
      setExtractSource(result.source);
    } catch {
      // Trích xuất chỉ là hỗ trợ — thất bại thì thôi, nhập tay bình thường.
    } finally {
      setExtracting(false);
    }
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    const payload = {
      type,
      title,
      subtitle: subtitle || null,
      isbn: type === "book" ? isbn || null : null,
      doi: type !== "book" ? doi || null : null,
      publisher: publisher || null,
      published_year: publishedYear ? Number(publishedYear) : null,
      language: language || null,
      abstract: abstract || null,
      author_ids: authorIds,
      category_ids: categoryIds,
    };
    try {
      const item = isEdit ? await updateItem(Number(id), payload) : await createItem(payload);
      if (!isEdit && file) {
        try {
          await uploadDigitalResource(item.id, file);
        } catch (uploadErr) {
          window.alert(
            `Đã lưu "${item.title}" nhưng upload file thất bại: ${
              uploadErr instanceof Error ? uploadErr.message : "lỗi không xác định"
            }. Bạn có thể thử upload lại ở trang chi tiết.`
          );
        }
      }
      navigate(`/catalog/items/${item.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Lưu thất bại");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AppShell>
      <h1 className="mb-4 flex items-center gap-2 text-xl font-semibold text-slate-900">
        <BookPlus size={20} />
        {isEdit ? "Sửa sách/tài liệu" : "Thêm sách/tài liệu"}
      </h1>
      <form onSubmit={handleSubmit} className="max-w-2xl space-y-4 rounded-xl bg-white p-6 shadow-sm">
        <label className="block text-sm font-medium text-slate-700">
          Loại
          <select value={type} onChange={(e) => setType(e.target.value as ItemType)} className={inputClass}>
            <option value="book">Sách</option>
            <option value="thesis">Luận án</option>
            <option value="paper">Bài báo</option>
          </select>
        </label>

        <label className="block text-sm font-medium text-slate-700">
          Tiêu đề
          <input required value={title} onChange={(e) => setTitle(e.target.value)} className={inputClass} />
        </label>

        <label className="block text-sm font-medium text-slate-700">
          Phụ đề
          <input value={subtitle} onChange={(e) => setSubtitle(e.target.value)} className={inputClass} />
        </label>

        {type === "book" ? (
          <label className="block text-sm font-medium text-slate-700">
            ISBN
            <input value={isbn} onChange={(e) => setIsbn(e.target.value)} className={inputClass} />
          </label>
        ) : (
          <label className="block text-sm font-medium text-slate-700">
            DOI
            <input value={doi} onChange={(e) => setDoi(e.target.value)} className={inputClass} />
          </label>
        )}

        <div className="grid grid-cols-2 gap-4">
          <label className="block text-sm font-medium text-slate-700">
            Nhà xuất bản
            <input value={publisher} onChange={(e) => setPublisher(e.target.value)} className={inputClass} />
          </label>
          <label className="block text-sm font-medium text-slate-700">
            Năm xuất bản
            <input
              type="number"
              value={publishedYear}
              onChange={(e) => setPublishedYear(e.target.value)}
              className={inputClass}
            />
          </label>
        </div>

        <label className="block text-sm font-medium text-slate-700">
          Ngôn ngữ
          <input value={language} onChange={(e) => setLanguage(e.target.value)} className={inputClass} />
        </label>

        <label className="block text-sm font-medium text-slate-700">
          Tóm tắt
          <textarea
            value={abstract}
            onChange={(e) => setAbstract(e.target.value)}
            rows={4}
            className={inputClass}
          />
        </label>

        {!isEdit && (
          <label className="block text-sm font-medium text-slate-700">
            File đính kèm (tuỳ chọn — PDF luận án/bài báo, hoặc file scan sách)
            <input
              type="file"
              accept="application/pdf"
              onChange={(e) => handleFileSelect(e.target.files?.[0] ?? null)}
              className="mt-1 block w-full text-sm text-slate-600 file:mr-3 file:rounded-md file:border-0 file:bg-slate-100 file:px-3 file:py-1.5 file:text-sm file:font-medium file:text-slate-700 hover:file:bg-slate-200"
            />
            {file && <span className="mt-1 block text-xs text-slate-500">Đã chọn: {file.name}</span>}

            {extracting && (
              <span className="mt-2 flex items-center gap-1.5 text-xs text-slate-500">
                <Loader2 size={14} className="animate-spin" />
                Đang tự động phân tích file để điền sẵn thông tin...
              </span>
            )}
            {!extracting && extractSource && (
              <span className="mt-2 flex items-center gap-1.5 text-xs text-indigo-700">
                <Wand2 size={14} />
                {extractionSourceLabel[extractSource]}
              </span>
            )}
            {!extracting && createdAuthorNames.length > 0 && (
              <span className="mt-1 flex items-start gap-1.5 text-xs text-emerald-700">
                <CheckCircle2 size={14} className="mt-0.5 shrink-0" />
                Đã tự động thêm tác giả mới (từ DOI đã xác minh): {createdAuthorNames.join(", ")}.
              </span>
            )}
            {!extracting && suggestedAuthorNames.length > 0 && (
              <span className="mt-1 flex items-start gap-1.5 text-xs text-amber-700">
                <Info size={14} className="mt-0.5 shrink-0" />
                Tác giả gợi ý chưa có trong hệ thống: {suggestedAuthorNames.join(", ")} — vào trang Tác
                giả để thêm.
              </span>
            )}
          </label>
        )}

        <div>
          <span className="block text-sm font-medium text-slate-700">Tác giả</span>
          <div className="mt-1 max-h-40 space-y-1 overflow-y-auto rounded-md border border-slate-300 p-2">
            {authors.map((a) => (
              <label key={a.id} className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={authorIds.includes(a.id)}
                  onChange={() => toggle(authorIds, setAuthorIds, a.id)}
                />
                {a.full_name}
              </label>
            ))}
            {authors.length === 0 && <p className="text-sm text-slate-400">Chưa có tác giả nào</p>}
          </div>
        </div>

        <div>
          <span className="block text-sm font-medium text-slate-700">Danh mục</span>
          <div className="mt-1 max-h-40 space-y-1 overflow-y-auto rounded-md border border-slate-300 p-2">
            {categories.map((c) => (
              <label key={c.id} className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={categoryIds.includes(c.id)}
                  onChange={() => toggle(categoryIds, setCategoryIds, c.id)}
                />
                {c.name}
              </label>
            ))}
            {categories.length === 0 && <p className="text-sm text-slate-400">Chưa có danh mục nào</p>}
          </div>
        </div>

        {error && <p className="text-sm text-red-600">{error}</p>}

        <button
          type="submit"
          disabled={submitting}
          className="inline-flex items-center gap-1.5 rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
        >
          <Save size={16} />
          {submitting ? "Đang lưu..." : "Lưu"}
        </button>
      </form>
    </AppShell>
  );
}
