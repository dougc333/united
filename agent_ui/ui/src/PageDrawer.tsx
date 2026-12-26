import { useEffect, useRef, useState } from "react";
import { get, number } from "./api";

export type Shown = { path: string; page: number; plan?: string; npi: string; name: string };
type Info = { w: number; h: number; pages: number; boxes: { what: string; box: number[] }[]; review: string | null };

export function PageDrawer({ shown, close }: { shown: Shown; close: () => void }) {
  const [info, setInfo] = useState<Info>(), [bad, setBad] = useState("");
  const box = useRef<HTMLDivElement>(null), dialog = useRef<HTMLDialogElement>(null);
  const q = new URLSearchParams({ path: shown.path, page: String(shown.page) });
  useEffect(() => {
    dialog.current?.showModal();
    get<Info>(`/api/page?${q}&${new URLSearchParams({ npi: shown.npi, name: shown.name })}`).then(setInfo, (e) => setBad(String(e.message ?? e)));
  }, []);
  const ready = () => box.current?.scrollIntoView({ block: "center" });
  return (
    <dialog ref={dialog} className="drawer" onClose={close} onClick={(e) => { if (e.target === dialog.current) dialog.current?.close(); }}>
      <div className="inside">
        <header>
          <div><h2>{shown.name}</h2><p className="muted">{shown.path.split("/").pop()}, page {number(shown.page)}{info ? ` of ${number(info.pages)}` : ""}{shown.plan ? `. Plan: ${shown.plan}` : ""}</p></div>
          {info?.review && <a href={info.review} target="_blank" rel="noreferrer">Open on the review site</a>}
          <button className="plain" onClick={() => dialog.current?.close()}>Close</button>
        </header>
        {bad && <p className="banner bad">The page can't be shown: {bad}</p>}
        {info && !info.boxes.length && <p className="banner">The name could not be marked on the picture. The index says it is on this page.</p>}
        <div className="scroll">
          {info && <div className="sheet" style={{ aspectRatio: `${info.w} / ${info.h}` }}>
            <img src={`/api/picture?${q}`} alt={`Page ${shown.page} of the directory`} onLoad={ready} />
            {info.boxes.map((b, i) => <div key={i} ref={i ? undefined : box} className="mark" style={{ left: `${(100 * (b.box[0] - 3)) / info.w}%`, top: `${(100 * (b.box[1] - 2)) / info.h}%`, width: `${(100 * (b.box[2] - b.box[0] + 6)) / info.w}%`, height: `${(100 * (b.box[3] - b.box[1] + 4)) / info.h}%` }} />)}
          </div>}
          {!info && !bad && <p className="muted empty">Loading the page</p>}
        </div>
      </div>
    </dialog>
  );
}
