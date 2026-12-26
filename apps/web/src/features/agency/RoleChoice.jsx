import { Link } from "react-router-dom";
import { Select } from "../../components/ui.jsx";

// "Give <staffer> access as [template] [Customise]" plus the Ask me first box. Templates come from GET /role-templates?kind=creator.
export default function RoleChoice({ staffer, templates, value, onChange, askMeFirst, onAsk, id }) {
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <label htmlFor={`tpl-${id}`} className="text-sm">Give {staffer} access as</label>
        <Select id={`tpl-${id}`} className="h-10 w-full sm:w-56" value={value} onChange={(e) => onChange(e.target.value)}>
          {templates.map((t) => <option key={t.key} value={t.key}>{t.name}</option>)}
        </Select>
        <Link to="/creator/team" className="inline-flex min-h-10 items-center text-sm text-accent">Customise</Link>
      </div>
      {templates.find((t) => t.key === value)?.description && <p className="text-xs text-muted">{templates.find((t) => t.key === value).description}</p>}
      <label className="flex min-h-10 items-center gap-2 text-sm"><input type="checkbox" className="size-4" checked={askMeFirst} onChange={(e) => onAsk(e.target.checked)} />Ask me first <span className="text-xs text-muted">(binding actions wait for you)</span></label>
    </div>
  );
}
