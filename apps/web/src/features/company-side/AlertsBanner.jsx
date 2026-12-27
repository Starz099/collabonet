import { Bell } from "lucide-react";
import { Button } from "../../components/ui.jsx";

// New creators who match a saved search with alerts on. Counted by the server since the owner last looked.
export default function AlertsBanner({ alerts, onSeen, onOpenCreator }) {
  const live = alerts.filter((a) => a.new_count > 0);
  if (!live.length) return null;
  return (
    <div className="mb-gutter-lg space-y-gutter-sm" role="status">
      {live.map((a) => (
        <div key={a.id} className="type-body-md flex flex-wrap items-center gap-gutter-md rounded-xl border border-card-border bg-periwinkle-container px-gutter-lg py-gutter-sm text-on-periwinkle-container">
          <span className="grid size-8 shrink-0 place-items-center rounded-full bg-surface-container-lowest text-on-surface"><Bell size={15} /></span>
          <span><strong>{a.new_count}</strong> new match{a.new_count === 1 ? "" : "es"} for "{a.name}":
            {a.creators.slice(0, 4).map((c) => <button key={c.id} className="ml-1 font-semibold underline-offset-2 hover:underline" onClick={() => onOpenCreator?.(c.id)}>{c.display_name}</button>)}
            {a.new_count > 4 ? ` and ${a.new_count - 4} more` : ""}</span>
          <Button size="sm" variant="secondary" className="ml-auto" onClick={() => onSeen(a.id)}>Mark seen</Button>
        </div>
      ))}
    </div>
  );
}
