import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import "./styles/base.css";
import "./styles/workspace.css";
import "./styles/admin.css";
import "./styles/dialogs.css";
import "./styles/themes.css";
import "./styles/mineru.css";

ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
