import React from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { MotionConfig } from "motion/react";
import "./index.css";
import App from "./App.jsx";
import {AuthProvider} from "./features/account/AuthContext.jsx";
import { AppProvider } from "./store.jsx";
import ScrollBlur from "./components/ScrollBlur.jsx";
import { installTooltips } from "./components/tooltipLayer.js";

installTooltips();

// Feeds the cursor position to the .lift spotlight (index.css).
document.addEventListener("pointermove", (e) => {
  const card = e.target.closest?.(".lift");
  if (!card) return;
  const r = card.getBoundingClientRect();
  card.style.setProperty("--mx", `px`);
  card.style.setProperty("--my", `px`);
}, { passive: true });

createRoot(document.getElementById("root")).render(
  <BrowserRouter>
    <AuthProvider>
      <AppProvider><MotionConfig reducedMotion="user"><App /><ScrollBlur /></MotionConfig></AppProvider>
    </AuthProvider>
  </BrowserRouter>,
);
