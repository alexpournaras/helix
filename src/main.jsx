import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "./styles/app.css";
import "./styles/chat.css";
import "./styles/notes.css";
import "./styles/research.css";
import "./styles/simple.css";
import "./styles/demo.css";
import App from "./App.jsx";

createRoot(document.getElementById("root")).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
