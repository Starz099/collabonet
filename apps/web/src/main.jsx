import React from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import "./index.css";
import App from "./App.jsx";
import {AuthProvider} from "./features/account/AuthContext.jsx";
import { AppProvider } from "./store.jsx";

createRoot(document.getElementById("root")).render(
  <BrowserRouter>
    <AuthProvider>
      <AppProvider><App /></AppProvider>
    </AuthProvider>
  </BrowserRouter>,
);
