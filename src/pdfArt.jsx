// Dev only (pdf-art.html): the dashboard's DnaHelix, still, on the report PDF's background colours, to capture
// the images in backend/app/research/assets/. ?mode=cover (diagonal, top left → bottom right) or ?mode=end
// (horizontal, four loops).
import { createRoot } from "react-dom/client";
import { DnaHelix } from "./components/DnaHelix.jsx";
import "./styles/pdf-art.css";

const mode = new URLSearchParams(window.location.search).get("mode") === "cover" ? "cover" : "end";

createRoot(document.getElementById("root")).render(
  <div className={`art art-${mode}`}>
    <DnaHelix still bases={false} turns={mode === "end" ? 2.25 : 1.85} density={mode === "end" ? 2 : 2} />
  </div>,
);
