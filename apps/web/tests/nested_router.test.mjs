// Regression: each tab runs its own MemoryRouter *inside* the app's outer router.
// Without isolation React Router throws "cannot render a <Router> inside another
// <Router>", which blanks the whole app. This renders the same nesting the shell
// uses (outer router > /brand/* route > tab router > absolute-path routes).
import { test } from "node:test";
import assert from "node:assert/strict";
import { createElement as h } from "react";
import { renderToString } from "react-dom/server";
import {
  StaticRouter, MemoryRouter, Routes, Route, useLocation,
  UNSAFE_LocationContext, UNSAFE_RouteContext,
} from "react-router-dom";

const Page = ({ name }) => {
  const loc = useLocation();
  return h("p", null, `${name}@${loc.pathname}`);
};

const inner = (entry) =>
  h(Routes, null,
    h(Route, { path: "/brand/dashboard", element: h(Page, { name: "dash" }) }),
    h(Route, { path: "/brand/briefs/:id", element: h(Page, { name: "brief" }) }),
  );

const EMPTY_ROUTE = { outlet: null, matches: [], isDataRoute: false };
const isolated = (entry) =>
  h(UNSAFE_LocationContext.Provider, { value: null },
    h(UNSAFE_RouteContext.Provider, { value: EMPTY_ROUTE },
      h(MemoryRouter, { initialEntries: [entry] }, inner(entry))));

const app = (child) =>
  h(StaticRouter, { location: "/brand/dashboard" },
    h(Routes, null, h(Route, { path: "/brand/*", element: child })));

test("a bare nested MemoryRouter throws (the original blank-page bug)", () => {
  const bare = h(MemoryRouter, { initialEntries: ["/brand/dashboard"] }, inner());
  assert.throws(() => renderToString(app(bare)), /inside another <Router>/);
});

test("the isolated tab router renders its own route, not the outer one", () => {
  const html = renderToString(app(isolated("/brand/briefs/123")));
  assert.match(html, /brief@\/brand\/briefs\/123/);
});

test("two tabs keep independent locations under one outer route", () => {
  const html = renderToString(app(h("div", null, isolated("/brand/dashboard"), isolated("/brand/briefs/9"))));
  assert.match(html, /dash@\/brand\/dashboard/);
  assert.match(html, /brief@\/brand\/briefs\/9/);
});
