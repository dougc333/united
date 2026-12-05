import React, { useEffect, useRef, useState } from "react";
import type { EditableBox, EditorTool } from "../types";

interface DragState {
  kind: "move" | "resize" | "tb" | "draw";
  id: string;
  handle?: string;
  sx: number;
  sy: number;
  orig: EditableBox;
}

const MIN_SIDE_PT = 12;
const HANDLES = ["nw", "n", "ne", "e", "se", "s", "sw", "w"] as const;
const clamp = (v: number, lo: number, hi: number) => Math.min(Math.max(v, lo), hi);

interface Props {
  src: string;
  w: number;
  h: number;
  boxes: EditableBox[];
  setBoxes: (updater: (prev: EditableBox[]) => EditableBox[]) => void;
  selected: string | null;
  setSelected: (id: string | null) => void;
  tool: EditorTool;
  setTool: (tool: EditorTool) => void;
}

/** Interactive PDF page with draggable/resizable table boxes and a dashed table-bottom footnote divider. */
export default function BoxEditor({
  src,
  w,
  h,
  boxes,
  setBoxes,
  selected,
  setSelected,
  tool,
  setTool,
}: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const dragRef = useRef<DragState | null>(null);
  const [scale, setScale] = useState(1);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const observer = new ResizeObserver(() => setScale(el.clientWidth / w));
    observer.observe(el);
    setScale(el.clientWidth / w);
    return () => observer.disconnect();
  }, [w, src]);

  const toPdfPoint = (e: { clientX: number; clientY: number }) => {
    const rect = containerRef.current!.getBoundingClientRect();
    return {
      x: clamp((e.clientX - rect.left) / scale, 0, w),
      y: clamp((e.clientY - rect.top) / scale, 0, h),
    };
  };

  const updateBox = (id: string, fn: (b: EditableBox) => EditableBox) =>
    setBoxes((prev) => prev.map((b) => (b.id === id ? fn(b) : b)));

  useEffect(() => {
    const onMove = (e: PointerEvent) => {
      const d = dragRef.current;
      if (!d) return;
      const p = toPdfPoint(e);
      const dx = p.x - d.sx;
      const dy = p.y - d.sy;
      const [x0, y0, x1, y1] = d.orig.bbox;

      if (d.kind === "draw") {
        updateBox(d.id, (b) => ({
          ...b,
          bbox: [Math.min(d.sx, p.x), Math.min(d.sy, p.y), Math.max(d.sx, p.x), Math.max(d.sy, p.y)],
        }));
      } else if (d.kind === "move") {
        const mx = clamp(dx, -x0, w - x1);
        const my = clamp(dy, -y0, h - y1);
        updateBox(d.id, (b) => ({
          ...b,
          bbox: [x0 + mx, y0 + my, x1 + mx, y1 + my],
          table_bottom: d.orig.table_bottom === undefined ? undefined : d.orig.table_bottom + my,
        }));
      } else if (d.kind === "tb") {
        updateBox(d.id, (b) => ({ ...b, table_bottom: clamp(p.y, y0 + MIN_SIDE_PT / 2, y1) }));
      } else {
        const hd = d.handle!;
        let nx0 = x0;
        let ny0 = y0;
        let nx1 = x1;
        let ny1 = y1;
        if (hd.includes("w")) nx0 = clamp(x0 + dx, 0, x1 - MIN_SIDE_PT);
        if (hd.includes("e")) nx1 = clamp(x1 + dx, x0 + MIN_SIDE_PT, w);
        if (hd.includes("n")) ny0 = clamp(y0 + dy, 0, y1 - MIN_SIDE_PT);
        if (hd.includes("s")) ny1 = clamp(y1 + dy, y0 + MIN_SIDE_PT, h);
        updateBox(d.id, (b) => ({
          ...b,
          bbox: [nx0, ny0, nx1, ny1],
          table_bottom: b.table_bottom === undefined ? undefined : clamp(b.table_bottom, ny0 + MIN_SIDE_PT / 2, ny1),
        }));
      }
    };

    const onUp = () => {
      const d = dragRef.current;
      dragRef.current = null;
      if (d?.kind === "draw") {
        setBoxes((prev) =>
          prev.filter((b) => b.id !== d.id || (b.bbox[2] - b.bbox[0] >= MIN_SIDE_PT && b.bbox[3] - b.bbox[1] >= MIN_SIDE_PT))
        );
        setTool("select");
      }
    };

    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
    return () => {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
    };
  });

  const startDrag = (e: React.PointerEvent, d: Omit<DragState, "sx" | "sy">) => {
    e.stopPropagation();
    const p = toPdfPoint(e);
    dragRef.current = { ...d, sx: p.x, sy: p.y };
  };

  const handlePageDown = (e: React.PointerEvent) => {
    if (tool === "draw") {
      const p = toPdfPoint(e);
      const id = "b" + Math.random().toString(36).slice(2, 8);
      const next: EditableBox = { id, bbox: [p.x, p.y, p.x, p.y] };
      setBoxes((prev) => [...prev, next]);
      setSelected(id);
      dragRef.current = { kind: "draw", id, sx: p.x, sy: p.y, orig: next };
    } else {
      setSelected(null);
    }
  };

  return (
    <div
      ref={containerRef}
      className="box-editor rounded shadow-sm"
      style={{ cursor: tool === "draw" ? "crosshair" : "default" }}
      onPointerDown={handlePageDown}
    >
      <img src={src} alt="" draggable={false} />
      {boxes.map((b) => {
        const isSelected = b.id === selected;
        const hasFootnote = b.table_bottom !== undefined && b.table_bottom < b.bbox[3] - 1;
        return (
          <div
            key={b.id}
            className={`box-rect ${isSelected ? "selected" : ""}`}
            style={{
              left: b.bbox[0] * scale,
              top: b.bbox[1] * scale,
              width: (b.bbox[2] - b.bbox[0]) * scale,
              height: (b.bbox[3] - b.bbox[1]) * scale,
            }}
            onPointerDown={(e) => {
              setSelected(b.id);
              if (tool === "select") startDrag(e, { kind: "move", id: b.id, orig: b });
              else e.stopPropagation();
            }}
          >
            {hasFootnote && <div className="box-footnote" style={{ top: (b.table_bottom! - b.bbox[1]) * scale }} />}
            {isSelected && (
              <>
                <div
                  className="box-table-bottom"
                  title="Drag to set where the table ends (below it is the footnote)"
                  style={{ top: ((b.table_bottom ?? b.bbox[3]) - b.bbox[1]) * scale - 6 }}
                  onPointerDown={(e) => startDrag(e, { kind: "tb", id: b.id, orig: b })}
                >
                  end of table
                </div>
                {HANDLES.map((hd) => (
                  <div
                    key={hd}
                    className={`box-handle h-${hd}`}
                    onPointerDown={(e) => startDrag(e, { kind: "resize", id: b.id, handle: hd, orig: b })}
                  />
                ))}
              </>
            )}
          </div>
        );
      })}
    </div>
  );
}
