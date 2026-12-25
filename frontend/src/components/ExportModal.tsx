import { useState } from 'react';
import { store, useStore } from '../store';

export default function ExportModal() {
  const modal = useStore((s) => s.modal);
  const project = useStore((s) => s.project);
  const pageId = useStore((s) => s.pageId);
  const [busy, setBusy] = useState<string | null>(null);
  const [scope, setScope] = useState<'all' | 'current'>('all');

  if (modal !== 'export' || !project) return null;
  const page = project.pages.find((p) => p.id === pageId) ?? null;

  const run = async (fmt: 'single_png' | 'zip_png' | 'project_zip') => {
    if (busy) return;
    setBusy(fmt);
    try {
      await store.exportFormat(fmt, fmt === 'single_png' ? 'current' : scope);
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="modal-backdrop" onMouseDown={() => store.setModal(null)}>
      <div className="modal modal-narrow" onMouseDown={(e) => e.stopPropagation()}>
        <div className="modal-head">
          <div className="modal-title">导出 · {project.name}</div>
          <button className="icon-btn" onClick={() => store.setModal(null)} title="关闭（Esc）">
            ×
          </button>
        </div>
        <div className="modal-body">
          <div className="field-row">
            <label>ZIP / 工程包范围</label>
            <div className="pill-group">
              <button className={`pill-btn ${scope === 'all' ? 'active' : ''}`} onClick={() => setScope('all')}>
                整本（{project.pages.length} 页）
              </button>
              <button
                className={`pill-btn ${scope === 'current' ? 'active' : ''}`}
                onClick={() => setScope('current')}
                disabled={!page}
              >
                仅当前页{page ? `（第 ${page.index} 页）` : ''}
              </button>
            </div>
          </div>

          <div className="export-cards">
            <div className="export-card">
              <div>
                <div className="export-title">当前页成品 PNG</div>
                <div className="muted small">擦除原文并嵌好译文的单页图片（含透明外的一切样式）</div>
              </div>
              <button className="btn btn-primary" onClick={() => void run('single_png')} disabled={!!busy || !page}>
                {busy === 'single_png' ? '渲染中…' : '导出 PNG'}
              </button>
            </div>

            <div className="export-card">
              <div>
                <div className="export-title">成品图 ZIP（{scope === 'all' ? '整本' : '当前页'}）</div>
                <div className="muted small">按页码命名 0001.png、0002.png… 的整本成品图压缩包</div>
              </div>
              <button className="btn btn-primary" onClick={() => void run('zip_png')} disabled={!!busy}>
                {busy === 'zip_png' ? '渲染中…' : '导出 ZIP'}
              </button>
            </div>

            <div className="export-card">
              <div>
                <div className="export-title">工程包 ZIP（可备份 / 迁移）</div>
                <div className="muted small">project.json（文本框、译文、样式、术语表）+ originals/ 原图 + README</div>
              </div>
              <button className="btn btn-secondary" onClick={() => void run('project_zip')} disabled={!!busy}>
                {busy === 'project_zip' ? '打包中…' : '导出工程包'}
              </button>
            </div>
          </div>
          <p className="muted small">
            导出前会自动等待当前编辑保存完成；成品图在服务端生成（Pillow 竖排嵌字 + 边缘取色擦除）。
          </p>
        </div>
      </div>
    </div>
  );
}