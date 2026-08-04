import { useNavigate } from "react-router-dom";
import { ItemSearchResult, ItemType } from "../lib/api";
import Badge from "./Badge";

const typeLabel: Record<ItemType, string> = { book: "Sách", thesis: "Luận án", paper: "Bài báo" };

export default function BookCard({ item }: { item: ItemSearchResult }) {
  const navigate = useNavigate();

  return (
    <button
      onClick={() => navigate(`/catalog/items/${item.id}`)}
      className="flex h-full flex-col items-start gap-2 rounded-xl border border-slate-200 bg-white p-4 text-left shadow-sm transition hover:-translate-y-0.5 hover:shadow-md"
    >
      <div className="flex w-full items-center justify-between gap-2">
        <Badge label={typeLabel[item.type]} tone={item.type} />
        {item.available_copies > 0 || item.has_digital_resource ? (
          <Badge label="Còn sẵn" tone="available" />
        ) : (
          <Badge label="Hết" tone="borrowed" />
        )}
      </div>
      <h3 className="line-clamp-2 text-sm font-semibold text-slate-900">{item.title}</h3>
      <p className="line-clamp-1 text-xs text-slate-500">
        {item.authors.map((a) => a.full_name).join(", ") || "Chưa rõ tác giả"}
      </p>
    </button>
  );
}
