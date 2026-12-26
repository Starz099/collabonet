// Mounts one page tree per tab.
//
// Every tab gets its own MemoryRouter, so each one carries an independent
// history - that is what the strip's back and home controls act on. Inactive
// tabs stay mounted inside <Activity mode="hidden">, which preserves their DOM
// and state while unmounting their effects, so a hidden tab stops polling and
// resumes when you return to it.
//
// Each tab also owns its scroll container, and its scroll offset is saved and
// restored around hiding, because a subtree hidden with display:none is not
// guaranteed to keep scrollTop when it is shown again.
import { Activity, useEffect, useLayoutEffect, useRef, useState } from "react";
import {
  MemoryRouter, useLocation, useNavigate, useNavigationType,
  UNSAFE_LocationContext, UNSAFE_RouteContext,
} from "react-router-dom";
import PersonaRoutes from "../../routes/PersonaRoutes.jsx";
import { TabIdCtx, useTabs } from "./TabsContext.jsx";
import { cn } from "../../lib/cn.js";

// Lives inside a tab's router and wires it to the engine.
function TabBridge({ id, onReport }) {
  const loc = useLocation();
  const navigate = useNavigate();
  const navType = useNavigationType();
  const { registerControls } = useTabs();
  const [depth, setDepth] = useState(0);
  const lastKey = useRef(null);

  // Guarded by loc.key so a double-invoked effect cannot double-count.
  useEffect(() => {
    if (lastKey.current === loc.key) return;
    lastKey.current = loc.key;
    if (navType === "PUSH") setDepth((d) => d + 1);
    else if (navType === "POP") setDepth((d) => Math.max(0, d - 1));
  }, [navType, loc.key]);

  useEffect(() => {
    registerControls(id, { navigate: (to) => navigate(to), back: () => navigate(-1) });
    return () => registerControls(id, null);
  }, [id, navigate, registerControls]);

  const path = loc.pathname + loc.search;
  useEffect(() => { onReport(id, path, depth > 0); }, [id, path, depth, onReport]);

  return null;
}

// The scroll container and width frame for one tab's content.
function TabFrame({ active, children }) {
  const loc = useLocation();
  const ref = useRef(null);
  const saved = useRef(0);
  const full = /\/inbox(\/|$)/.test(loc.pathname);

  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (active) el.scrollTop = saved.current;
    else saved.current = el.scrollTop;
  }, [active]);

  return (
    <div ref={ref} onScroll={(e) => { if (active) saved.current = e.currentTarget.scrollTop; }}
      className={cn("h-full", full ? "overflow-hidden" : "overflow-y-auto")}>
      {full ? <div className="h-full">{children}</div> : <div className="mx-auto w-full max-w-[1360px] px-6 py-7">{children}</div>}
    </div>
  );
}

// The shell lives inside the app's BrowserRouter, and React Router refuses to
// render a Router inside another one. Each tab needs its own history, so we
// hide the outer router from the subtree: LocationContext = null passes the
// "already in a router" check, and an empty RouteContext stops the tab's
// absolute-path routes from resolving relative to the outer /brand/* match.
const EMPTY_ROUTE = { outlet: null, matches: [], isDataRoute: false };
const IsolatedRouter = ({ entry, children }) => (
  <UNSAFE_LocationContext.Provider value={null}>
    <UNSAFE_RouteContext.Provider value={EMPTY_ROUTE}>
      <MemoryRouter initialEntries={[entry]}>{children}</MemoryRouter>
    </UNSAFE_RouteContext.Provider>
  </UNSAFE_LocationContext.Provider>
);

export default function TabHost({ persona }) {
  const { tabs, activeId, reportPath } = useTabs();
  return (
    <>
      {tabs.map((t) => {
        const active = t.id === activeId;
        return (
          <Activity key={t.treeKey} mode={active ? "visible" : "hidden"}>
            <div className={cn("h-full", !active && "hidden")}>
              <TabIdCtx.Provider value={t.id}>
                <IsolatedRouter entry={t.path}>
                  <TabBridge id={t.id} onReport={reportPath} />
                  <TabFrame active={active}><PersonaRoutes persona={persona} /></TabFrame>
                </IsolatedRouter>
              </TabIdCtx.Provider>
            </div>
          </Activity>
        );
      })}
    </>
  );
}
