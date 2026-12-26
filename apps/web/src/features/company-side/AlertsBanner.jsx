import { Bell } from "lucide-react";
import { Button } from "../../components/ui.jsx";

// New creators who match a saved search with alerts on. Counted by the server since the owner last looked.
export default function AlertsBanner({ alerts, onSeen, onOpenCreator }) {
  const live = alerts.filter((a) => a.new_count > 0);
  if (!live.length) return null;
  return (
    <div className="mb-4 space-y-2" role="status">
      {live.map((a) => (
        <div key={a.id} className="flex flex-wrap items-center gap-3 rounded-lg border border-line bg-soft px-3 py-2 text-xs">
          <Bell size={13} className="text-accent" />
          <span><strong>{a.new_count}</strong> new match{a.new_count === 1 ? "" : "es"} for "{a.name}":
            {a.creators.slice(0, 4).map((c) => <button key={c.id} className="ml-1 text-accent hover:underline" onClick={() => onOpenCreator?.(c.id)}>{c.display_name}</button>)}
            {a.new_count > 4 ? ` and ${a.new_count - 4} more` : ""}</span>
          <Button size="sm" variant="ghost" className="ml-auto" onClick={() => onSeen(a.id)}>Mark seen</Button>
        </div>
      ))}
    </div>
  );
}
