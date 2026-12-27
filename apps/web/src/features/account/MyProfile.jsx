import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../messaging/api.js";
import { useApp } from "../../store.jsx";
import { useAuth } from "./AuthContext.jsx";
import { canAny } from "../../lib/perms.js";
import { Avatar, Button, Card, CardHead, Field, Input, PageHeader, Row, Select, Tabs } from "../../components/ui.jsx";
import { ErrorState, Skeleton, useResource } from "../team/common.jsx";

const TABS = [{ key: "profile", label: "Profile" }, { key: "settings", label: "Settings" }];
const LOCALES = [["en-IN", "English (India)"], ["en-US", "English (United States)"], ["en-GB", "English (United Kingdom)"]];
const zones = () => Intl.supportedValuesOf?.("timeZone") || [];
// Keep a saved value selectable even when it is not in our list.
const withCurrent = (list, value) => (!value || list.includes(value) ? list : [value, ...list]);

// The signed-in person's own account (not the company page or the creator's public profile).
export default function MyProfile() {
  const { session, reload } = useApp();
  const auth = useAuth();
  const [params, setParams] = useSearchParams();
  const tab = params.get("tab") === "settings" ? "settings" : "profile";
  const res = useResource(() => api("/users/me"), []);
  const [form, setForm] = useState(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState(null);
  useEffect(() => { if (res.data) setForm(Object.fromEntries(["full_name", "display_name", "locale", "timezone"].map((k) => [k, res.data[k] ?? ""]))); }, [res.data]);

  if (res.error) return <><PageHeader title="My account" /><ErrorState what="your account" error={res.error} onRetry={res.retry} /></>;
  if (!form) return <><PageHeader title="My account" /><Skeleton /></>;

  const person = session.person;
  const set = (key) => (e) => { setMessage(null); setForm({ ...form, [key]: e.target.value }); };
  const save = (keys) => async (e) => {
    e.preventDefault();
    const changes = {};
    for (const key of keys) {
      const value = form[key].trim();
      if (value === (res.data[key] ?? "")) continue;
      if (value) changes[key] = value;
      else if (key === "display_name") changes[key] = null;
    }
    setBusy(true);
    setMessage(null);
    try {
      if (Object.keys(changes).length) {
        await api("/users/me", "PATCH", changes);
        await res.retry();
        await auth.refresh();
        await reload();
      }
      setMessage({ ok: true, text: "Saved." });
    } catch (error) {
      setMessage({ ok: false, text: error.message });
    } finally {
      setBusy(false);
    }
  };
  const status = message && <p role="status" className={`type-body-md ${message.ok ? "text-ok" : "text-bad"}`}>{message.text}</p>;
  const role = person.roleLabel || person.role || (session.persona === "creator" ? "Creator" : "");

  return (
    <>
      <PageHeader title="My account" />
      <Tabs value={tab} onChange={(key) => { setMessage(null); setParams({ tab: key }, { replace: true }); }} tabs={TABS} />
      {tab === "profile" ? (
        <div className="max-w-2xl space-y-gutter-lg">
          <Card className="flex items-center gap-gutter-lg p-gutter-xl">
            <Avatar name={res.data.full_name} size={64} />
            <div className="min-w-0">
              <p className="type-headline-md truncate text-on-surface">{res.data.display_name || res.data.full_name}</p>
              <p className="type-body-md truncate text-on-surface-variant">{res.data.email}</p>
            </div>
          </Card>
          <Card>
            <CardHead title="Your details" />
            <form className="space-y-gutter-md p-gutter-xl" onSubmit={save(["full_name", "display_name"])}>
              <Field label="Full name"><Input required value={form.full_name} onChange={set("full_name")} /></Field>
              <Field label="Display name" hint="Optional."><Input value={form.display_name} onChange={set("display_name")} /></Field>
              {status}
              <Button type="submit" disabled={busy || !form.full_name.trim()}>{busy ? "Saving" : "Save profile"}</Button>
            </form>
          </Card>
          <Card className="px-gutter-xl py-gutter-sm">
            {role && <Row label="Role">{role}</Row>}
            {session.workspace?.name && <Row label="Workspace">{session.workspace.name}</Row>}
            {person.branch && <Row label="Branch">{person.branch}</Row>}
          </Card>
          {session.persona === "creator" && !session.isManager && <Link className="type-label-lg inline-block text-accent underline underline-offset-2" to="/creator/profile">Edit your public creator profile</Link>}
        </div>
      ) : (
        <div className="max-w-2xl space-y-gutter-lg">
          <Card>
            <CardHead title="Language and time" />
            <form className="space-y-gutter-md p-gutter-xl" onSubmit={save(["locale", "timezone"])}>
              <Field label="Language">
                <Select value={form.locale} onChange={set("locale")}>
                  {!form.locale && <option value="">Not set</option>}
                  {withCurrent(LOCALES.map(([v]) => v), form.locale).map((v) => <option key={v} value={v}>{LOCALES.find(([k]) => k === v)?.[1] || v}</option>)}
                </Select>
              </Field>
              <Field label="Time zone">
                <Select value={form.timezone} onChange={set("timezone")}>
                  {!form.timezone && <option value="">Not set</option>}
                  {withCurrent(zones(), form.timezone).map((z) => <option key={z} value={z}>{z}</option>)}
                </Select>
              </Field>
              {status}
              <Button type="submit" disabled={busy}>{busy ? "Saving" : "Save settings"}</Button>
            </form>
          </Card>
          {session.persona === "brand" && canAny(session, ["org.settings.general.view"]) && <Link className="type-label-lg inline-block text-accent underline underline-offset-2" to="/brand/settings">Open company settings</Link>}
        </div>
      )}
    </>
  );
}
