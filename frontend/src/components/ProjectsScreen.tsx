import { useRef, useState } from 'react';
import { errMsg, store, useStore } from '../store';

export default function ProjectsScreen() {
  const booted = useStore((s) => s.booted);
  const projects = useStore((s) => s.projects);
  const loading = useStore((s) => s.projectsLoading);
  const health = useStore((s) => s.health);
  const settings = useStore((s) => s.settings);
  const [showForm, setShowForm] = useState(false);
  const [name, setName] = useState('');
  const [files, setFiles] = useState<File[]>([]);
  const [localDir, setLocalDir] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const [opening, setOpening] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement | null>(null);
  const [dragOver, setDragOver] = useState(false);

  if (!booted) {
    return (
      <div className="projects-page">
        <div className="projects-loading">正在连接本地后端…</div>
      </div>
    );
  }

  const addFiles = (list: FileList | File[] | null) => {
    if (!list) return;
    const arr = Array.from(list);
    if (arr.length) setFiles((prev) => [...prev, ...arr]);
  };

  const create = async () => {
    setErr('');
    if (files.length === 0 && !localDir.trim()) {
      setErr('请选择图片 / ZIP / CBZ 文件，或填写服务器本机上的图片文件夹路径');
      return;
    }
    setBusy(true);
    try {
      await store.createProject(name.trim() || '未命名项目', files, localDir);
      setShowForm(false);
      setName('');
      setFiles([]);
      setLocalDir('');
    } catch (e) {
      setErr(errMsg(e));
    } finally {
      setBusy(false);
    }
  };

  const open = async (pid: string) => {
    setOpening(pid);
    try {
      await store.openProject(pid);
    } finally {
      setOpening(null);
    }
  };

  const remove = async (pid: string, pname: string) => {
    if (!window.confirm(`确定删除项目「${pname}」？原图、缓存和译文都会被删除，不可恢复。`)) return;
    try {
      await store.deleteProject(pid);
    } catch (e) {
      store.toast('删除失败：' + errMsg(e), 'error');
    }
  };

  return (
    <div className="projects-page">
      <header className="projects-head">
        <div>
          <h1>漫画翻译工作台</h1>
          <p className="muted">
            本地优先 · 手动框选 / 引擎可插拔 / Pillow 竖排嵌字
            {health ? ` · v${health.version} · ${health.fonts_count} 个字体` : ''}
            {settings.provider === 'openai' ? ' · 翻译引擎：OpenAI 兼容' : ' · 翻译引擎：Mock（离线）'}
          </p>
        </div>
        <div className="projects-head-actions">
          <button className="btn btn-ghost" onClick={() => void store.refreshProjects()} disabled={loading}>
            {loading ? '刷新中…' : '刷新'}
          </button>
          <button className="btn btn-primary" onClick={() => setShowForm((v) => !v)}>
            {showForm ? '收起表单' : '＋ 新建项目'}
          </button>
        </div>
      </header>

      {!health && (
        <div className="error-banner">
          无法连接本地后端（/api/health 失败）。请在项目目录运行 <code>python app.py</code> 后点击刷新。
        </div>
      )}

      {showForm && (
        <section className="create-card">
          <h2>新建项目</h2>
          <div className="field-row">
            <label>项目名称</label>
            <input
              className="input"
              placeholder="例如：某漫画第 1 话"
              value={name}
              onChange={(e) => setName(e.target.value)}
              autoFocus
            />
          </div>

          <div className="field-row">
            <label>导入文件</label>
            <div
              className={`dropzone ${dragOver ? 'over' : ''}`}
              onClick={() => fileRef.current?.click()}
              onDragOver={(e) => {
                e.preventDefault();
                setDragOver(true);
              }}
              onDragLeave={() => setDragOver(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDragOver(false);
                addFiles(e.dataTransfer.files);
              }}
            >
              <div className="dropzone-main">拖拽图片 / ZIP / CBZ 到这里，或点击选择文件</div>
              <div className="muted small">
                支持 png / jpg / webp / bmp / gif / tif，多个文件按文件名自然排序；压缩包自动按页序解包
              </div>
              <input
                ref={fileRef}
                type="file"
                multiple
                accept=".png,.jpg,.jpeg,.webp,.bmp,.gif,.tif,.tiff,.zip,.cbz"
                style={{ display: 'none' }}
                onChange={(e) => {
                  addFiles(e.target.files);
                  e.target.value = '';
                }}
              />
            </div>
            {files.length > 0 && (
              <div className="file-chips">
                {files.map((f, i) => (
                  <span className="file-chip" key={`${f.name}-${i}`}>
                    {f.name}
                    <button
                      className="chip-x"
                      onClick={() => setFiles((prev) => prev.filter((_, j) => j !== i))}
                      title="移除"
                    >
                      ×
                    </button>
                  </span>
                ))}
                <button className="link-btn" onClick={() => setFiles([])}>
                  清空
                </button>
              </div>
            )}
          </div>

          <div className="field-row">
            <label>或读服务器本机文件夹</label>
            <input
              className="input"
              placeholder="例如 D:\\manga\\chapter1（本机绝对路径，可选）"
              value={localDir}
              onChange={(e) => setLocalDir(e.target.value)}
            />
            <span className="muted small">不需要上传，直接读取本机目录里的图片（按相对路径自然排序）</span>
          </div>

          {err && <div className="form-error">{err}</div>}
          <div className="btn-row">
            <button className="btn btn-primary" onClick={() => void create()} disabled={busy}>
              {busy ? '正在导入…' : '创建并打开'}
            </button>
            <button className="btn btn-ghost" onClick={() => setShowForm(false)} disabled={busy}>
              取消
            </button>
          </div>
        </section>
      )}

      {projects.length === 0 ? (
        <div className="projects-empty">
          <div className="projects-empty-icon">🗂</div>
          <div>还没有项目</div>
          <div className="muted">点击右上角「新建项目」，导入图片、ZIP/CBZ 或本机文件夹开始翻译。</div>
        </div>
      ) : (
        <section className="project-grid">
          {projects.map((p) => (
            <div
              key={p.id}
              className={`project-card ${opening === p.id ? 'opening' : ''}`}
              onClick={() => void open(p.id)}
              role="button"
              tabIndex={0}
              onKeyDown={(e) => {
                if (e.key === 'Enter') void open(p.id);
              }}
            >
              <div className="project-cover">
                {p.cover_url ? (
                  <img src={p.cover_url} alt={p.name} loading="lazy" draggable={false} />
                ) : (
                  <span className="muted">无封面</span>
                )}
                {opening === p.id && <div className="project-cover-loading">打开中…</div>}
              </div>
              <div className="project-info">
                <div className="project-title" title={p.name}>
                  {p.name}
                </div>
                <div className="muted small">
                  {p.page_count} 页 · {p.translated_count}/{p.block_count} 框已译
                </div>
                <div className="muted small">
                  更新于 {p.updated_at ? new Date(p.updated_at).toLocaleString('zh-CN', { hour12: false }) : '-'}
                </div>
                <div className="project-actions">
                  <button
                    className="btn btn-secondary btn-sm"
                    onClick={(e) => {
                      e.stopPropagation();
                      void open(p.id);
                    }}
                  >
                    打开
                  </button>
                  <button
                    className="btn btn-ghost btn-sm danger-text"
                    onClick={(e) => {
                      e.stopPropagation();
                      void remove(p.id, p.name);
                    }}
                  >
                    删除
                  </button>
                </div>
              </div>
            </div>
          ))}
        </section>
      )}
      {health && <footer className="projects-foot muted small">工作区：{health.workspace}</footer>}
    </div>
  );
}