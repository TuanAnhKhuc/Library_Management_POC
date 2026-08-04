import { useNavigate } from "react-router-dom";
import { ItemSearchResult, ItemType } from "../lib/api";
import { TONE_ICONS } from "../lib/icons";
import Badge from "./Badge";

const typeLabel: Record<ItemType, string> = { book: "Sách", thesis: "Luận án", paper: "Bài báo" };

const typeTileClass: Record<ItemType, string> = {
  book: "bg-slate-100 text-slate-700",
  thesis: "bg-purple-100 text-purple-700",
  paper: "bg-indigo-100 text-indigo-700",
};

export default function BookCard({ item }: { item: ItemSearchResult }) {
  const navigate = useNavigate();
  const TypeIcon = TONE_ICONS[item.type];

  return (
    <button
      onClick={() => navigate(`/catalog/items/${item.id}`)}
      className="flex h-full flex-col items-start gap-2 rounded-xl border border-slate-200 bg-white p-4 text-left shadow-sm transition hover:-translate-y-0.5 hover:shadow-md"
    >
      <div className="flex w-full items-start justify-between gap-2">
        <div
          className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-lg ${typeTileClass[item.type]}`}
          title={typeLabel[item.type]}
        >
          <TypeIcon size={20} />
        </div>
        {item.available_copies > 0 || item.has_digital_resource ? (
          <Badge label="Còn sẵn" tone="available" />
        ) : (
          <Badge label="Hết" tone="borrowed" />
        )}
      </div>
      <Badge label={typeLabel[item.type]} tone={item.type} />
      <h3 className="line-clamp-2 text-sm font-semibold text-slate-900">{item.title}</h3>
      <p className="line-clamp-1 text-xs text-slate-500">
        {item.authors.map((a) => a.full_name).join(", ") || "Chưa rõ tác giả"}
      </p>
    </button>
  );
}
