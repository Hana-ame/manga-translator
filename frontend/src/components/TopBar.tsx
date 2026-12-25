import { store, useStore } from '../store';
import type { ViewMode } from '../types';

const VIEWS: { id: ViewMode; label: string; hint: string }[] = [
  { id: 'original', label: '① 原图', hint: '只看原图（快捷键 1）' },
  { id: 'blocks', label: '② 框选', hint: '在原图上拉框 / 调整文本框（快捷键 2）' },
  { id: 'rendered', label: '③ 成品', hint: '擦除 + 嵌字后的成品图（快捷键 3）' },
];

const SAVE_TEXT: Record<string, string> = {
  saved: '已保存',
  dirty: '待保存…',
  saving: '保存中…',
  error: '保存失败',
};

export default function TopBar() {
  const project = useStore((s) => s.project);
  const pageId = useStore((s) => s.pageId);
  const view = useStore((s) => s.view);
  const tool = useStore((s) => s.tool);
  const zoom = useStore((s) => s.zoom);
  const saveStatus = useStore((s) => s.saveStatus);
  const saveError = useStore((s) => s.saveError);
  const job = useStore((s) => s.job);
  const peeking = useStore((s) => s.peeking);
  if (!project) return null;
  const page = project.pages.find((p) => p.id === pageId) ?? null;
  const jobActive = !!job && (job.status === 'queued' || job.status === 'running');

  const rename = () => {
    const next = window.prompt('项目名称', project.name);
    if (next && next.trim() && next.trim() !== project.name) {
      void store.patchProjectFields({ name: next.trim() }, '项目已重命名');
    }
  };

  return (
    <div className="topbar-wrap">
      <header className="topbar">
        <div className="topbar-left">
          <button className="btn btn-ghost" onClick={() => void store.closeProject()} title="返回项目列表（自动保存）">
            ← 项目
          </button>
          <span className="project-name" title={project.name}>
            {project.name}
          </span>
          <button className="icon-btn" onClick={rename} title="重命名项目">
            ✎
          </button>
          <span className="topbar-sep" />
          <span className="page-indicator">
            {page ? `第 ${page.index} / ${project.pages.length} 页` : '无页面'}
          </span>
          <span className={`save-pill save-${saveStatus}`} title={saveError || 'Ctrl+S 立即保存'}>
            {SAVE_TEXT[saveStatus] || saveStatus}
          </span>
        </div>

        <div className="topbar-center">
          <div className="seg" role="group" aria-label="视图">
            {VIEWS.map((v) => (
              <button
                key={v.id}
                className={`seg-btn ${(peeking ? 'original' : view) === v.id ? 'active' : ''}`}
                onClick={() => store.setView(v.id)}
                title={v.hint}
              >
                {v.label}
              </button>
            ))}
          </div>

          <div className="seg" role="group" aria-label="工具">
            <button
              className={`seg-btn ${tool === 'select' ? 'active' : ''}`}
              onClick={() => store.setTool('select')}
              title="选择 / 移动 / 缩放文本框（快捷键 V）"
            >
              V 选择
            </button>
            <button
              className={`seg-btn ${tool === 'draw' ? 'active' : ''}`}
              onClick={() => {
                store.setView('blocks');
                store.setTool('draw');
              }}
              title="拉框创建文本框（快捷键 R）"
            >
              R 拉框
            </button>
          </div>

          <div className="zoom-group">
            <button className="icon-btn" onClick={() => store.zoomBy(1 / 1.2)} title="缩小">
              −
            </button>
            <button className="zoom-value" onClick={() => store.fitView()} title="点击适应窗口（双击画布同效）">
              {Math.round(zoom * 100)}%
            </button>
            <button className="icon-btn" onClick={() => store.zoomBy(1.2)} title="放大">
              ＋
            </button>
          </div>
        </div>

        <div className="topbar-right">
          <button className="btn btn-ghost" onClick={() => store.setModal('glossary')} title="术语表">
            术语表
          </button>
          <button className="btn btn-ghost" onClick={() => store.setModal('settings')} title="翻译 API 与引擎设置">
            设置
          </button>
          <button className="btn btn-ghost" onClick={() => store.setModal('export')} title="导出">
            导出
          </button>
          <button
            className="btn btn-primary"
            onClick={() => void store.submitBatch()}
            disabled={jobActive || project.pages.length === 0}
            title="对整本所有页面执行翻译（锁定框跳过，Mock 引擎离线可用）"
          >
            {jobActive ? '翻译中…' : '批量翻译'}
          </button>
        </div>
      </header>

      {job && (
        <div className={`job-strip job-${job.status}`}>
          <span className="job-text">
            {jobActive && (
              <>
                批量翻译中：{job.done_pages}/{job.total_pages} 页
                {job.current_page ? `（当前 ${job.current_page}）` : ''}
              </>
            )}
            {job.status === 'done' && <>批量翻译完成：{job.total_pages}/{job.total_pages} 页</>}
            {(job.status === 'partial' || job.status === 'failed') && (
              <>
                批量翻译{job.status === 'partial' ? '部分完成' : '失败'}（{job.done_pages}/{job.total_pages} 页）：
                {job.errors[0]?.message || '未知错误'}
                {job.errors.length > 1 ? ` 等 ${job.errors.length} 个错误` : ''}
              </>
            )}
          </span>
          {jobActive && (
            <div className="job-bar">
              <div
                className="job-bar-fill"
                style={{ width: `${job.total_pages ? Math.round((job.done_pages / job.total_pages) * 100) : 0}%` }}
              />
            </div>
          )}
          {!jobActive && (
            <button className="icon-btn" onClick={() => store.clearJob()} title="关闭">
              ×
            </button>
          )}
        </div>
      )}
    </div>
  );
}