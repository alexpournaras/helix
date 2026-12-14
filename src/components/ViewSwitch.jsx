import { useView } from "../mode.js";

// Simple ⇄ Advanced for the investigations pages; sits with each page's own top-right buttons.
// `small` matches pages whose own buttons are small (the case controls).
export function ViewSwitch({ small = false }) {
  const [view, setView] = useView();
  const simple = view === "simple";
  return (
    <button type="button" className={small ? "btn btn-sm" : "btn"} onClick={() => setView(simple ? "advanced" : "simple")}
            title={simple ? "The full workbench: plan, evidence, matrix, logs, tokens" : "The plain view: questions and the report"}>
      {simple ? "Advanced view" : "Simple view"}
    </button>
  );
}
