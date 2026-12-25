import { useRef } from 'react';
import { imageUrl, store, useStore } from '../store';
import type { Page } from '../types';

function statusText(status: string): string {
  if (status === 'translated') return '已翻译';
  if (status === 'draft') return '草稿';
  return '未处理';
}

export default function PageSidebar() {
  const project = useStore((s) => s.project);
  const pageId = useStore((s) => s.pageId);
  const inputRef = useRef<HTMLInputElement | null>(null);
  if (!project) return null;

  const onPickFiles = (files: FileList | null) => {
    if (!files || files.length === 0) return;
    void store.addPages(Array.from(files));
  };

  return (
    <aside className="page-sidebar">
      <div className="sidebar-head">
        <span>页面</span>
        <span className="muted">{project.pages.length} 页</span>
      </div>
      <div className="page-list">
        {project.pages.map((p: Page) => {
          const blocks = p.blocks.length;
          const translated = p.blocks.filter((b) => b.translated_text.trim()).length;
          return (
            <button
              key={p.id}
              className={`page-thumb ${p.id === pageId ? 'active' : ''}`}
              onClick={() => void store.selectPage(p.id)}
              title={`${p.orig_filename}（${p.width}×${p.height}）`}
            >
              <div className="page-thumb-img">
                <img src={imageUrl(project.id, p, 'original')} alt={`page ${p.index}`} loading="lazy" draggable={false} />
                <span className="page-thumb-no">{p.index}</span>
              </div>
              <div className="page-thumb-meta">
                <span className={`chip chip-${p.status}`}>{statusText(p.status)}</span>
                <span className="muted small">{blocks > 0 ? `${translated}/${blocks} 框` : '无框'}</span>
              </div>
            </button>
          );
        })}
      </div>
      <div className="sidebar-foot">
        <input
          ref={inputRef}
          type="file"
          multiple
          accept=".png,.jpg,.jpeg,.webp,.bmp,.gif,.tif,.tiff,.zip,.cbz"
          style={{ display: 'none' }}
          onChange={(e) => {
            onPickFiles(e.target.files);
            e.target.value = '';
          }}
        />
        <button className="btn btn-ghost btn-block" onClick={() => inputRef.current?.click()}>
          ＋ 追加页面
        </button>
      </div>
    </aside>
  );
}