import { useEffect, useState } from "react";
import { FileText, Pause, Play, RotateCcw, SkipBack, SkipForward } from "lucide-react";
import { api } from "../api.js";

// True only under `npm run demo`, which replays a saved investigation (backend/app/demo.py).
export const DEMO = import.meta.env.VITE_HELIX_DEMO === "1";

const SPEEDS = [1, 2, 4];
const clock = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

// Fills the "new research" box with the recorded problem.
export function useDemoProblem(setText) {
  useEffect(() => {
    if (DEMO) api.demo.state().then((d) => setText(d.problem_text)).catch(() => {});
  }, [setText]);
}

// Calls `reload` when the replay jumps, so the open page shows the new moment at once. Does nothing in the real app.
const SEEK = "helix-demo-seek";
export function onDemoSeek(reload) {
  if (!DEMO) return undefined;
  window.addEventListener(SEEK, reload);
  return () => window.removeEventListener(SEEK, reload);
}

const stageName = (d) => {
  const name = d.stage.replace(/_/g, " ");
  return `${name[0].toUpperCase()}${name.slice(1)}${d.rounds > 1 ? ` · round ${d.round} of ${d.rounds}` : ""}`;
};

export function DemoBar({ navigate }) {
  const [demo, setDemo] = useState(null);
  useEffect(() => {
    const load = () => api.demo.state().then(setDemo).catch(() => {});  // a missed poll keeps the bar
    load();
    const timer = setInterval(load, 1000);
    return () => clearInterval(timer);
  }, []);
  if (!demo) return null;
  const send = (body, to) => api.demo.control(body).then((d) => {
    setDemo(d);
    if (to) navigate(to);
    window.dispatchEvent(new Event(SEEK));
  }).catch(() => {});
  const running = demo.started && !demo.done;
  const text = !demo.started ? "Start a new research to play it" : demo.done ? "Finished" : demo.waiting ? "Waiting for you"
    : demo.playing ? "Playing" : "Paused";
  return (
    <div className="demo-bar" role="region" aria-label="Demo replay">
      <strong className="demo-tag">Demo replay</strong>
      <span className="demo-text">{text}{running && <span className="demo-stage"> {stageName(demo)}</span>}</span>
      <progress className="demo-progress" max={demo.total} value={demo.position} aria-label="Replay progress" />
      <span className="demo-time">{clock(demo.position)} / {clock(demo.total)}</span>
      <button className="btn btn-sm" disabled={!running} onClick={() => send({ action: demo.playing ? "pause" : "play" })}>
        {demo.playing ? <><Pause size={13} /> Pause</> : <><Play size={13} /> Play</>}
      </button>
      <button className="btn btn-sm" onClick={() => send({ speed: SPEEDS[(SPEEDS.indexOf(demo.speed) + 1) % SPEEDS.length] })}
              aria-label={`Speed ${demo.speed}x, change`}>{demo.speed}×</button>
      <button className="btn btn-sm" disabled={!demo.can_go_back} onClick={() => send({ action: "back" })}><SkipBack size={13} /> Previous stage</button>
      <button className="btn btn-sm" disabled={!running} onClick={() => send({ action: "next" })}><SkipForward size={13} /> Next stage</button>
      <button className="btn btn-sm" disabled={demo.done} onClick={() => send({ action: "report" }, `/investigations/${demo.investigation_id}`)}>
        <FileText size={13} /> Report
      </button>
      <button className="btn btn-sm" onClick={() => send({ action: "restart" }, "/investigations/new")}><RotateCcw size={13} /> Restart</button>
    </div>
  );
}
