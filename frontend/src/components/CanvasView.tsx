import { useEffect, useRef, useState } from 'react';
import type { PointerEvent as ReactPointerEvent } from 'react';
import { imageUrl, store, useStore } from '../store';
import type { BBox, Block, Page } from '../types';

const HANDLES = ['nw', 'n', 'ne', 'e', 'se', 's', 'sw', 'w'] as const;
type Handle = (typeof HANDLES)[number];
const MIN_BOX = 12;

interface DragBase {
  pointerId: number;
}
type Drag =
  | (DragBase & { kind: 'pan'; startX: number; startY: number; startPanX: number; startPanY: number })
  | (DragBase & { kind: 'draw'; startImg: { x: number; y: number }; curImg: { x: number; y: number } })
  | (DragBase & { kind: 'move'; blockId: string; startImg: { x: number; y: number }; orig: BBox; cur: BBox })
  | (DragBase & { kind: 'resize'; blockId: string; handle: Handle; startImg: { x: number; y: number }; orig: BBox; cur: BBox });

function clamp(v: number, lo: number, hi: number): number {
  return Math.min(hi, Math.max(lo, v));
}

function isEditableTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  const tag = target.tagName;
  return tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || target.isContentEditable;
}

function resizeBBox(orig: BBox, handle: Handle, dx: number, dy: number, W: number, H: number): BBox {
  let x0 = orig.x;
  let y0 = orig.y;
  let x1 = orig.x + orig.w;
  let y1 = orig.y + orig.h;
  if (handle.includes('w')) x0 = clamp(orig.x + dx, 0, x1 - MIN_BOX);
  if (handle.includes('e')) x1 = clamp(orig.x + orig.w + dx, x0 + MIN_BOX, W);
  if (handle.includes('n')) y0 = clamp(orig.y + dy, 0, y1 - MIN_BOX);
  if (handle.includes('s')) y1 = clamp(orig.y + orig.h + dy, y0 + MIN_BOX, H);
  return {
    x: Math.round(x0),
    y: Math.round(y0),
    w: Math.round(x1 - x0),
    h: Math.round(y1 - y0),
  };
}

function bboxFromPoints(a: { x: number; y: number }, b: { x: number; y: number }): BBox {
  const x = Math.min(a.x, b.x);
  const y = Math.min(a.y, b.y);
  const w = Math.abs(a.x - b.x);
  const h = Math.abs(a.y - b.y);
  return { x: Math.round(x), y: Math.round(y), w: Math.round(w), h: Math.round(h) };
}

function statusLabel(s: string): string {
  switch (s) {
    case 'translated':
      return '已翻译';
    case 'reviewed':
      return '已校对';
    case 'locked':
      return '已锁定';
    default:
      return '草稿';
  }
}

export default function CanvasView() {
  const project = useStore((s) => s.project);
  const page = useStore((s) => {
    if (!s.project || !s.pageId) return null;
    return s.project.pages.find((p) => p.id === s.pageId) ?? null;
  });
  const view = useStore((s) => s.view);
  const tool = useStore((s) => s.tool);
  const zoom = useStore((s) => s.zoom);
  const pan = useStore((s) => s.pan);
  const selectedId = useStore((s) => s.selectedBlockId);
  const peeking = useStore((s) => s.peeking);

  const containerRef = useRef<HTMLDivElement | null>(null);
  const [drag, setDrag] = useState<Drag | null>(null);
  const [spaceDown, setSpaceDown] = useState(false);
  const spaceRef = useRef(false);

  const effectiveView = peeking ? 'original' : view;
  const interactive = effectiveView === 'blocks';

  // ---- container size tracking (fit view once known)
  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const report = () => {
      const r = el.getBoundingClientRect();
      if (r.width > 10 && r.height > 10) store.setViewport(r.width, r.height);
    };
    report();
    const ro = new ResizeObserver(report);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  // ---- wheel zoom (non-passive native listener)
  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const onWheel = (e: WheelEvent) => {
      if (!store.currentPage()) return;
      e.preventDefault();
      const r = el.getBoundingClientRect();
      const raw = Math.exp(-e.deltaY * 0.0015);
      const factor = clamp(raw, 0.75, 1.3);
      store.zoomAt(factor, e.clientX - r.left, e.clientY - r.top);
    };
    el.addEventListener('wheel', onWheel, { passive: false });
    return () => el.removeEventListener('wheel', onWheel);
  }, []);

  // ---- space = temporary pan tool
  useEffect(() => {
    const down = (e: KeyboardEvent) => {
      if (e.code === 'Space' && !isEditableTarget(e.target)) {
        e.preventDefault();
        spaceRef.current = true;
        setSpaceDown(true);
      }
    };
    const up = (e: KeyboardEvent) => {
      if (e.code === 'Space') {
        spaceRef.current = false;
        setSpaceDown(false);
      }
    };
    const blur = () => {
      spaceRef.current = false;
      setSpaceDown(false);
    };
    window.addEventListener('keydown', down);
    window.addEventListener('keyup', up);
    window.addEventListener('blur', blur);
    return () => {
      window.removeEventListener('keydown', down);
      window.removeEventListener('keyup', up);
      window.removeEventListener('blur', blur);
    };
  }, []);

  const toImagePoint = (clientX: number, clientY: number, rect: DOMRect, pg: Page) => {
    const st = store.state;
    const x = (clientX - rect.left - st.pan.x) / st.zoom;
    const y = (clientY - rect.top - st.pan.y) / st.zoom;
    return { x: clamp(x, 0, pg.width), y: clamp(y, 0, pg.height) };
  };

  const startSession = (init: Drag) => {
    let latest: Drag = init;
    setDrag(init);
    const onMove = (ev: PointerEvent) => {
      if (ev.pointerId !== init.pointerId) return;
      if (init.kind === 'pan') {
        store.setPan(init.startPanX + (ev.clientX - init.startX), init.startPanY + (ev.clientY - init.startY));
        return;
      }
      const el = containerRef.current;
      const pg = store.currentPage();
      if (!el || !pg) return;
      const rect = el.getBoundingClientRect();
      const p = toImagePoint(ev.clientX, ev.clientY, rect, pg);
      if (init.kind === 'draw') {
        latest = { ...init, curImg: p };
      } else if (init.kind === 'move') {
        const dx = p.x - init.startImg.x;
        const dy = p.y - init.startImg.y;
        latest = {
          ...init,
          cur: {
            x: Math.round(clamp(init.orig.x + dx, 0, Math.max(0, pg.width - init.orig.w))),
            y: Math.round(clamp(init.orig.y + dy, 0, Math.max(0, pg.height - init.orig.h))),
            w: init.orig.w,
            h: init.orig.h,
          },
        };
      } else if (init.kind === 'resize') {
        const dx = p.x - init.startImg.x;
        const dy = p.y - init.startImg.y;
        latest = { ...init, cur: resizeBBox(init.orig, init.handle, dx, dy, pg.width, pg.height) };
      }
      setDrag(latest);
    };
    const finish = (ev: PointerEvent) => {
      if (ev.pointerId !== init.pointerId) return;
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerup', finish);
      window.removeEventListener('pointercancel', finish);
      setDrag(null);
      if (latest.kind === 'draw') {
        const bb = bboxFromPoints(latest.startImg, latest.curImg);
        if (bb.w >= 8 && bb.h >= 8) {
          store.addBlock(bb);
        }
      } else if (latest.kind === 'move' || latest.kind === 'resize') {
        const a = latest.orig;
        const b = latest.cur;
        if (a.x !== b.x || a.y !== b.y || a.w !== b.w || a.h !== b.h) {
          store.updateBlock(latest.blockId, { bbox: b });
        }
      }
    };
    window.addEventListener('pointermove', onMove);
    window.addEventListener('pointerup', finish);
    window.addEventListener('pointercancel', finish);
  };

  const startPan = (e: ReactPointerEvent, rect: DOMRect) => {
    const st = store.state;
    void rect;
    startSession({
      kind: 'pan',
      pointerId: e.pointerId,
      startX: e.clientX,
      startY: e.clientY,
      startPanX: st.pan.x,
      startPanY: st.pan.y,
    });
  };

  const onContainerPointerDown = (e: ReactPointerEvent<HTMLDivElement>) => {
    const pg = store.currentPage();
    const el = containerRef.current;
    if (!pg || !el) return;
    const rect = el.getBoundingClientRect();
    // Panning works in every view.
    if (spaceRef.current || e.button === 1) {
      e.preventDefault();
      startPan(e, rect);
      return;
    }
    if (!interactive || e.button !== 0) return;
    if (store.state.tool === 'draw') {
      const p = toImagePoint(e.clientX, e.clientY, rect, pg);
      store.selectBlock(null);
      startSession({ kind: 'draw', pointerId: e.pointerId, startImg: p, curImg: p });
    } else {
      store.selectBlock(null);
    }
  };

  const onBlockPointerDown = (e: ReactPointerEvent<HTMLDivElement>, block: Block) => {
    if (spaceRef.current || e.button === 1) return; // let the container start a pan
    if (store.state.tool !== 'select') return;
    if (e.button !== 0) return;
    e.stopPropagation();
    const pg = store.currentPage();
    const el = containerRef.current;
    if (!pg || !el) return;
    store.selectBlock(block.id);
    const rect = el.getBoundingClientRect();
    const p = toImagePoint(e.clientX, e.clientY, rect, pg);
    const handle = (e.target as HTMLElement).dataset.handle as Handle | undefined;
    const orig = { ...block.bbox };
    if (handle && HANDLES.includes(handle)) {
      startSession({
        kind: 'resize',
        pointerId: e.pointerId,
        blockId: block.id,
        handle,
        startImg: p,
        orig,
        cur: orig,
      });
    } else {
      startSession({
        kind: 'move',
        pointerId: e.pointerId,
        blockId: block.id,
        startImg: p,
        orig,
        cur: orig,
      });
    }
  };

  if (!project || !page) {
    return (
      <div className="canvas-wrap canvas-empty" ref={containerRef}>
        <div className="canvas-empty-text">选择页面开始工作</div>
      </div>
    );
  }

  const blocks: Block[] = page.blocks.map((b) => {
    if (drag && (drag.kind === 'move' || drag.kind === 'resize') && drag.blockId === b.id) {
      return { ...b, bbox: drag.cur };
    }
    return b;
  });
  const drawPreview: BBox | null =
    drag && drag.kind === 'draw' ? bboxFromPoints(drag.startImg, drag.curImg) : null;

  const renderedBlocks = [...blocks].sort((a, b) => {
    const sa = a.id === selectedId ? 1 : 0;
    const sb = b.id === selectedId ? 1 : 0;
    if (sa !== sb) return sa - sb;
    return a.order - b.order;
  });

  const imgSrc = imageUrl(project.id, page, effectiveView === 'rendered' ? 'rendered' : 'original');
  const cursor = spaceDown ? (drag?.kind === 'pan' ? 'grabbing' : 'grab') : interactive && tool === 'draw' ? 'crosshair' : 'default';

  return (
    <div
      className="canvas-wrap"
      ref={containerRef}
      onPointerDown={onContainerPointerDown}
      onDoubleClick={() => store.fitView()}
      style={{ cursor }}
    >
      <img
        className="canvas-img"
        src={imgSrc}
        alt={`page ${page.index}`}
        draggable={false}
        style={{
          width: page.width * zoom,
          height: page.height * zoom,
          left: pan.x,
          top: pan.y,
        }}
      />

      {interactive && (
        <div className="block-layer" style={{ pointerEvents: 'none' }}>
          {renderedBlocks.map((b) => {
            const selected = b.id === selectedId;
            const left = pan.x + b.bbox.x * zoom;
            const top = pan.y + b.bbox.y * zoom;
            const width = b.bbox.w * zoom;
            const height = b.bbox.h * zoom;
            return (
              <div
                key={b.id}
                className={`block-box status-${b.status} ${selected ? 'selected' : ''}`}
                style={{
                  left,
                  top,
                  width,
                  height,
                  pointerEvents: tool === 'select' && !spaceDown ? 'auto' : 'none',
                }}
                onPointerDown={(e) => onBlockPointerDown(e, b)}
                onDoubleClick={(e) => e.stopPropagation()}
                title={`#${b.order} ${statusLabel(b.status)}`}
              >
                <span className="block-order">#{b.order}</span>
                {selected && tool === 'select' && (
                  <>
                    {HANDLES.map((h) => (
                      <span key={h} className={`handle handle-${h}`} data-handle={h} />
                    ))}
                  </>
                )}
              </div>
            );
          })}
          {drawPreview && drawPreview.w > 0 && drawPreview.h > 0 && (
            <div
              className="draw-preview"
              style={{
                left: pan.x + drawPreview.x * zoom,
                top: pan.y + drawPreview.y * zoom,
                width: drawPreview.w * zoom,
                height: drawPreview.h * zoom,
              }}
            >
              <span className="draw-preview-size">
                {drawPreview.w} × {drawPreview.h}
              </span>
            </div>
          )}
        </div>
      )}

      {peeking && <div className="canvas-badge">原图（松开 Tab 返回）</div>}
      {!peeking && interactive && tool === 'draw' && (
        <div className="canvas-hint">拉框模式：在画面上拖动创建文本框 · V 切回选择 · 空格拖动画布</div>
      )}
      {!peeking && effectiveView === 'rendered' && (
        <div className="canvas-hint">成品预览（按 Tab 闪回原图）</div>
      )}
    </div>
  );
}