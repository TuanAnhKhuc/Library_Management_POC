import { ChangeEvent, useState } from "react";
import { CheckCircle2, Download, FileSpreadsheet, Upload, XCircle } from "lucide-react";
import AppShell from "../components/AppShell";
import Table from "../components/Table";
import {
  BulkImportResult,
  BulkImportRowError,
  bulkImportItems,
  downloadBulkImportTemplate,
} from "../lib/api";

export default function BulkImportItems() {
  const [uploading, setUploading] = useState(false);
  const [result, setResult] = useState<BulkImportResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function handleDownloadTemplate() {
    try {
      await downloadBulkImportTemplate();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Tải file mẫu thất bại");
    }
  }

  async function handleUpload(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setError(null);
    setResult(null);
    setUploading(true);
    try {
      const res = await bulkImportItems(file);
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Nhập dữ liệu thất bại");
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  }

  return (
    <AppShell>
      <h1 className="mb-4 flex items-center gap-2 text-xl font-semibold text-slate-900">
        <FileSpreadsheet size={20} />
        Nhập hàng loạt qua Excel
      </h1>

      <div className="mb-6 space-y-4 rounded-xl bg-white p-6 shadow-sm">
        <p className="text-sm text-slate-600">
          Tải file mẫu, điền dữ liệu theo đúng cột, sau đó upload lại để tạo hàng loạt sách/tài
          liệu. Dòng nào hợp lệ sẽ được tạo ngay; dòng lỗi sẽ được báo cáo riêng, không ảnh hưởng
          các dòng khác.
        </p>
        <div className="flex flex-wrap items-center gap-3">
          <button
            onClick={handleDownloadTemplate}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            <Download size={16} />
            Tải file mẫu
          </button>
          <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800">
            <Upload size={16} />
            {uploading ? "Đang xử lý..." : "Chọn file & Nhập dữ liệu"}
            <input
              type="file"
              accept=".xlsx"
              className="hidden"
              onChange={handleUpload}
              disabled={uploading}
            />
          </label>
        </div>
      </div>

      {error && <p className="mb-4 text-sm text-red-600">{error}</p>}

      {result && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-4 rounded-xl bg-white p-4 text-sm shadow-sm">
            <span className="inline-flex items-center gap-1.5">
              <CheckCircle2 size={16} className="text-green-700" />
              Đã tạo <span className="font-semibold text-green-700">{result.created}</span> dòng
            </span>
            <span className="inline-flex items-center gap-1.5">
              <XCircle size={16} className="text-red-600" />
              lỗi <span className="font-semibold text-red-600">{result.failed}</span> dòng
            </span>
          </div>
          {result.errors.length > 0 && (
            <Table<BulkImportRowError>
              rows={result.errors}
              emptyMessage="Không có lỗi"
              columns={[
                { key: "row", header: "Dòng", render: (e) => e.row },
                { key: "message", header: "Lý do", render: (e) => e.message },
              ]}
            />
          )}
        </div>
      )}
    </AppShell>
  );
}
