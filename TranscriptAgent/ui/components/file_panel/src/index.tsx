import React from "react";
import ReactDOM from "react-dom/client";
import FilePanel from "./FilePanel";

const container = document.getElementById("root");
if (container) {
  ReactDOM.createRoot(container).render(<FilePanel />);
}
