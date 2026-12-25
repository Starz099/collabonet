import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Button, Card, Field, Input, PageHeader, Select, Textarea } from "../../components/ui.jsx";
import { useAuth } from "../account/AuthContext.jsx";
import { api } from "../messaging/api.js";
import { discoveryPath, eligibleWorkspaces, httpLink, platforms } from "./workspaces.js";

const discoveryPermission = "brand.creators.discover";
const profilePermission = "creator.mediakit.edit";
const blankFilters = { q: "", city: "", genre: "", platform: "", min_followers: "" };
const blankRate = { deliverable_type: "", platform: null, amount: "", currency: "INR", is_public: true };
const outreachLabels = {
  available: "Available", being_contacted: "Being contacted", engaged: "Engaged",
  cooling_down: "Cooling down", worked_with_before: "Worked with before",
};

function useResource(path, revision = 0) {
  const [result, setResult] = useState(null);
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    api(path, "GET", undefined, controller.signal)
      .then(data => {
        if (!controller.signal.aborted) setResult({ path, revision, data });
      })
      .catch(error => {
        if (!controller.signal.aborted) setResult({ path, revision, error: error.message });
      });
    return () => controller.abort();
  }, [path, revision]);
  return path && result?.path === path && result.revision === revision ? result : {};
}

function Resource({ result, loading, retry, children }) {
  if (result.error) return <div role="alert" className="space-y-2">
    <p className="text-red-700">{result.error}</p>
    <Button variant="secondary" onClick={retry}>Try again</Button>
  </div>;
  if (!result.data) return <p role="status">{loading}</p>;
  return children(result.data);
}

function LiveWorkspace({ side, permission, title, children }) {
  const { account } = useAuth();
  const [params, setParams] = useSearchParams();
  const workspaces = eligibleWorkspaces(account, side, permission);
  const workspace = workspaces.find(item => item.id === params.get("workspace")) || workspaces[0];
  return <main className="mx-auto max-w-6xl space-y-5 p-6 sm:p-10">
    <Link to="/workspace" className="text-sm text-accent">← Your workspaces</Link>
    <PageHeader title={title} />
    {workspaces.length > 1 && <Field label="Workspace">
      <Select value={workspace.id} onChange={event => setParams({ workspace: event.target.value })}>
        {workspaces.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
      </Select>
    </Field>}
    {workspace ? children(workspace) : <p role="alert">This workspace is unavailable.</p>}
  </main>;
}

function CreatorFacts({ creator }) {
  const details = [creator.city, creator.country, ...creator.genres].filter(Boolean);
  return <>
    <p className="text-sm text-muted">@{creator.handle}{details.length > 0 && " · " + details.join(" · ")}</p>
    {creator.headline && <p>{creator.headline}</p>}
    {creator.platforms.length > 0 && <ul className="text-sm text-muted">
      {creator.platforms.map(platform => <li key={platform.platform + ":" + platform.handle}>
        {platform.platform}{platform.followers !== null && ` · ${platform.followers.toLocaleString()} followers`}
      </li>)}
    </ul>}
  </>;
}

function MediaKit({ path, close }) {
  const [revision, setRevision] = useState(0);
  const detail = useResource(path, revision);
  return <Card className="space-y-4 p-5">
    <Button variant="secondary" onClick={close}>Back to results</Button>
    <Resource result={detail} loading="Loading media kit…" retry={() => setRevision(value => value + 1)}>
      {creator => <div className="space-y-3">
        <h2 className="text-xl font-semibold">{creator.display_name}</h2>
        <CreatorFacts creator={creator} />
        {creator.bio && <p className="whitespace-pre-wrap">{creator.bio}</p>}
        {creator.languages.length > 0 && <p className="text-sm">{creator.languages.join(", ")}</p>}
        {creator.portfolio.length > 0 && <ul className="space-y-1">
          {creator.portfolio.map(item => {
            const href = httpLink(item.external_url);
            return <li key={item.id}>{href
              ? <a className="text-accent underline" href={href} target="_blank" rel="noreferrer">{item.title}</a>
              : item.title}</li>;
          })}
        </ul>}
        {creator.rate_bands?.map(rate => <p key={rate.currency} className="text-sm">
          Starting rate {rate.currency} {rate.lower}–{rate.upper}
        </p>)}
        {creator.rates?.length > 0 && <ul className="space-y-1">
          {creator.rates.map(rate => <li key={JSON.stringify([rate.deliverable_type, rate.platform, rate.currency])}
            className="text-sm">{rate.deliverable_type} {rate.platform && "· " + rate.platform} · {rate.currency} {rate.amount}</li>)}
        </ul>}
      </div>}
    </Resource>
  </Card>;
}

function DiscoverSearch({ organization }) {
  const [draft, setDraft] = useState(blankFilters);
  const [filters, setFilters] = useState(blankFilters);
  const [offset, setOffset] = useState(0);
  const [revision, setRevision] = useState(0);
  const [selected, setSelected] = useState(null);
  const result = useResource(discoveryPath(organization.id, filters, offset), revision);
  const genres = useResource("/creators/genres");
  const change = key => event => setDraft(previous => ({ ...previous, [key]: event.target.value }));
  if (selected) return <MediaKit path={`/organizations/${organization.id}/creators/${selected}`}
    close={() => setSelected(null)} />;
  return <>
    <form className="grid gap-3 sm:grid-cols-3" onSubmit={event => {
      event.preventDefault();
      setFilters(draft);
      setOffset(0);
      setRevision(value => value + 1);
    }}>
      <Field label="Search by name, handle, or keyword"><Input value={draft.q} maxLength={120} onChange={change("q")} /></Field>
      <Field label="City"><Input value={draft.city} maxLength={120} onChange={change("city")} /></Field>
      <Field label="Genre"><Select value={draft.genre} onChange={change("genre")} disabled={!genres.data}>
        <option value="">All genres</option>
        {genres.data?.genres.map(genre => <option key={genre.id} value={genre.slug}>{genre.name}</option>)}
      </Select></Field>
      <Field label="Platform"><Select value={draft.platform} onChange={change("platform")}>
        <option value="">All platforms</option>
        {platforms.map(platform => <option key={platform}>{platform}</option>)}
      </Select></Field>
      <Field label="Minimum followers"><Input type="number" min={0} max={2147483647}
        value={draft.min_followers} onChange={change("min_followers")} /></Field>
      <Button type="submit" className="self-end">Search</Button>
    </form>
    {genres.error && <p role="status" className="text-sm text-muted">Genre filters could not be loaded.</p>}
    <Resource result={result} loading="Loading creators…" retry={() => setRevision(value => value + 1)}>
      {data => <>
        {data.creators.length === 0 ? <p>No creators match your search.</p> :
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {data.creators.map(creator => <Card key={creator.id} className="space-y-2 p-4">
              <h2 className="font-semibold">{creator.display_name}</h2>
              <CreatorFacts creator={creator} />
              {outreachLabels[creator.outreach_status] && <p className="text-sm text-muted">
                {outreachLabels[creator.outreach_status]}
              </p>}
              <Button variant="secondary" onClick={() => setSelected(creator.id)}>Open media kit</Button>
            </Card>)}
          </div>}
        <div className="flex gap-3">
          {offset > 0 && <Button variant="secondary" onClick={() => setOffset(Math.max(0, offset - 30))}>Previous page</Button>}
          {data.next_offset !== null && <Button variant="secondary" onClick={() => setOffset(data.next_offset)}>Next page</Button>}
        </div>
      </>}
    </Resource>
  </>;
}

export function LiveDiscovery() {
  return <LiveWorkspace side="brand" permission={discoveryPermission} title="Discover creators">
    {workspace => <DiscoverSearch key={workspace.id} organization={workspace} />}
  </LiveWorkspace>;
}

function RateEditor({ profile, path }) {
  const [rates, setRates] = useState(profile.rates);
  const [floor, setFloor] = useState(profile.floor || { amount: "", currency: "INR" });
  const [status, setStatus] = useState({ pending: false });
  const update = (index, patch) => setRates(previous => previous.map((rate, i) => i === index ? { ...rate, ...patch } : rate));
  async function save(event) {
    event.preventDefault();
    setStatus({ pending: true });
    try {
      const saved = await api(path, "PATCH", { rates, floor: floor.amount === "" ? null : floor });
      setRates(saved.rates);
      setStatus({ message: "Rates saved." });
    } catch (error) {
      setStatus({ error: error.message });
    }
  }
  return <Card className="space-y-4 p-5">
    <h2 className="text-lg font-semibold">Rates</h2>
    <form onSubmit={save} className="space-y-3">
      <fieldset disabled={status.pending} className="space-y-3">
        {rates.map((rate, index) => <div key={index} className="grid gap-2 rounded-lg border border-line p-3 sm:grid-cols-4">
          <Field label="Deliverable"><Input required maxLength={120} value={rate.deliverable_type}
            onChange={e => update(index, { deliverable_type: e.target.value })} /></Field>
          <Field label="Platform"><Select value={rate.platform ?? ""} onChange={e => update(index, { platform: e.target.value || null })}>
            <option value="">Any</option>{platforms.map(platform => <option key={platform}>{platform}</option>)}
          </Select></Field>
          <Field label="Amount"><Input required type="number" min={0} step="0.01" value={rate.amount}
            onChange={e => update(index, { amount: e.target.value })} /></Field>
          <Field label="Currency"><Input required pattern="[A-Z]{3}" maxLength={3} value={rate.currency}
            onChange={e => update(index, { currency: e.target.value.toUpperCase() })} /></Field>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={rate.is_public}
            onChange={e => update(index, { is_public: e.target.checked })} /> Share with brands</label>
          <Button type="button" variant="secondary" aria-label={`Remove rate ${index + 1}`}
            onClick={() => setRates(previous => previous.filter((_, i) => i !== index))}>Remove</Button>
        </div>)}
        <Button type="button" variant="secondary" disabled={rates.length >= 50}
          onClick={() => setRates(previous => [...previous, { ...blankRate }])}>Add rate</Button>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Private rate floor"><Input type="number" min={0} step="0.01" value={floor.amount}
            onChange={e => setFloor({ ...floor, amount: e.target.value })} /></Field>
          <Field label="Floor currency"><Input required={floor.amount !== ""} pattern="[A-Z]{3}" maxLength={3}
            value={floor.currency} onChange={e => setFloor({ ...floor, currency: e.target.value.toUpperCase() })} /></Field>
        </div>
        <Button type="submit">{status.pending ? "Saving…" : "Save rates"}</Button>
      </fieldset>
      {status.message && <p role="status">{status.message}</p>}
      {status.error && <p role="alert" className="text-red-700">{status.error}</p>}
    </form>
  </Card>;
}

function editableLinks(profile) {
  return profile.portfolio.filter(item => item.external_url && !item.has_file)
    .map(item => ({ id: item.id, title: item.title, url: item.external_url }));
}

function ProfileEditor({ profile, path, owner }) {
  const [data, setData] = useState(profile);
  const [bio, setBio] = useState(profile.bio ?? "");
  const [name, setName] = useState(profile.display_name);
  const [headline, setHeadline] = useState(profile.headline ?? "");
  const [city, setCity] = useState(profile.city ?? "");
  const [visible, setVisible] = useState(profile.is_discoverable);
  const [links, setLinks] = useState(() => editableLinks(profile));
  const [linksEdited, setLinksEdited] = useState(false);
  const [status, setStatus] = useState({ pending: false });
  const updateLinks = next => { setLinks(next); setLinksEdited(true); };
  async function save(event) {
    event.preventDefault();
    setStatus({ pending: true });
    try {
      const saved = await api(path + "/profile", "PATCH", {
        display_name: name, bio: bio.trim() || null, headline: headline.trim() || null, city: city.trim() || null,
        ...(linksEdited ? { portfolio: links } : {}), ...(owner ? { is_discoverable: visible } : {}),
      });
      setData(saved);
      setLinks(editableLinks(saved));
      setLinksEdited(false);
      setStatus({ message: "Profile saved." });
    } catch (error) {
      setStatus({ error: error.message });
    }
  }
  return <div className="space-y-4">
    <Card className="space-y-4 p-5">
      <CreatorFacts creator={data} />
      <form onSubmit={save} className="space-y-3">
        <fieldset disabled={status.pending} className="space-y-3">
          <Field label="Display name"><Input required maxLength={120} value={name} onChange={e => setName(e.target.value)} /></Field>
          <Field label="Headline"><Input maxLength={240} value={headline} onChange={e => setHeadline(e.target.value)} /></Field>
          <Field label="City"><Input maxLength={120} value={city} onChange={e => setCity(e.target.value)} /></Field>
          <Field label="Bio"><Textarea aria-label="Bio" maxLength={5000} value={bio}
            onChange={e => setBio(e.target.value)} /></Field>
          {links.map((link, index) => <div key={index} className="grid gap-2 sm:grid-cols-[1fr_2fr_auto] sm:items-end">
            <Field label="Portfolio title"><Input required maxLength={120} value={link.title} onChange={e =>
              updateLinks(links.map((item, i) => i === index ? { ...item, title: e.target.value } : item))} /></Field>
            <Field label="Portfolio URL"><Input required type="url" value={link.url} onChange={e =>
              updateLinks(links.map((item, i) => i === index ? { ...item, url: e.target.value } : item))} /></Field>
            <Button type="button" variant="secondary" aria-label={`Remove portfolio link ${index + 1}`}
              onClick={() => updateLinks(links.filter((_, i) => i !== index))}>Remove</Button>
          </div>)}
          <Button type="button" variant="secondary" disabled={links.length >= 50}
            onClick={() => updateLinks([...links, { title: "", url: "" }])}>Add portfolio link</Button>
          {owner && <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={visible} onChange={e => setVisible(e.target.checked)} /> Show my profile in discovery
          </label>}
          <Button type="submit">{status.pending ? "Saving…" : "Save profile"}</Button>
        </fieldset>
        {status.message && <p role="status">{status.message}</p>}
        {status.error && <p role="alert" className="text-red-700">{status.error}</p>}
      </form>
    </Card>
    {owner && <RateEditor path={path + "/rates"} profile={profile} />}
  </div>;
}

function ProfileWorkspace({ workspace }) {
  const [revision, setRevision] = useState(0);
  const path = `/creators/${workspace.id}`;
  const result = useResource(path + "/profile", revision);
  return <Resource result={result} loading="Loading profile…" retry={() => setRevision(value => value + 1)}>
    {profile => <ProfileEditor profile={profile} path={path} owner={workspace.role_key === "creator"} />}
  </Resource>;
}

export function LiveProfile() {
  return <LiveWorkspace side="creator" permission={profilePermission} title="Creator profile">
    {workspace => <ProfileWorkspace key={workspace.id} workspace={workspace} />}
  </LiveWorkspace>;
}
