import { useSyncExternalStore } from 'react';
import { api, imageUrl } from './api';
import type {
  BBox,
  Block,
  Job,
  ModalKind,
  Page,
  Project,
  SaveStatus,
  Settings,
  TextStyle,
  ViewMode,
  WorkbenchState,
} from './types';

export function errMsg(e: unknown): string {
  if (e instanceof Error) return e.message;
  return String(e);
}

const initialState: WorkbenchState = {
  booted: false,
  projects: [],
  projectsLoading: false,
  project: null,
  pageId: null,
  selectedBlockId: null,
  view: 'blocks',
  tool: 'select',
  zoom: 1,
  pan: { x: 0, y: 0 },
  viewport: { w: 0, h: 0 },
  needsFit: true,
  fonts: [],
  settings: {
    provider: 'mock',
    api_base: '',
    api_key: '',
    model: '',
    temperature: 0.3,
    timeout: 120,
  },
  health: null,
  saveStatus: 'saved',
  saveError: '',
  job: null,
  toast: null,
  modal: null,
  peeking: false,
  loadingProject: false,
};

const ACTIVE_JOB = new Set(['queued', 'running']);

class WorkbenchStore {
  state: WorkbenchState = { ...initialState };
  private listeners = new Set<() => void>();
  private saveTimer: number | null = null;
  private savingPromise: Promise<boolean> | null = null;
  private editSeq = 0;
  private dirty = false;
  private jobTimer: number | null = null;
  private toastTimer: number | null = null;
  private bootPromise: Promise<void> | null = null;

  getState = (): WorkbenchState => this.state;

  subscribe = (listener: () => void): (() => void) => {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  };

  private set(patch: Partial<WorkbenchState> | ((s: WorkbenchState) => Partial<WorkbenchState>)): void {
    const p = typeof patch === 'function' ? patch(this.state) : patch;
    this.state = { ...this.state, ...p };
    for (const l of this.listeners) l();
  }

  currentPage(): Page | null {
    const { project, pageId } = this.state;
    if (!project || !pageId) return null;
    return project.pages.find((p) => p.id === pageId) ?? null;
  }

  selectedBlock(): Block | null {
    const page = this.currentPage();
    if (!page || !this.state.selectedBlockId) return null;
    return page.blocks.find((b) => b.id === this.state.selectedBlockId) ?? null;
  }

  toast(text: string, kind: 'info' | 'success' | 'error' = 'info'): void {
    const id = Date.now() + Math.random();
    this.set({ toast: { id, text, kind } });
    if (this.toastTimer) window.clearTimeout(this.toastTimer);
    this.toastTimer = window.setTimeout(() => {
      if (this.state.toast?.id === id) this.set({ toast: null });
    }, 3600);
  }

  // ------------------------------------------------------------------ boot
  boot(): Promise<void> {
    if (this.bootPromise) return this.bootPromise;
    this.bootPromise = (async () => {
      try {
        const [health, fontsRes, settings, projRes] = await Promise.all([
          api.health(),
          api.fonts(),
          api.getSettings(),
          api.listProjects(),
        ]);
        this.set({
          health,
          fonts: fontsRes.fonts,
          settings,
          projects: projRes.projects,
          booted: true,
          projectsLoading: false,
        });
      } catch (e) {
        this.set({ booted: true });
        this.toast('初始化失败：' + errMsg(e) + '（请确认后端已启动）', 'error');
      }
    })();
    return this.bootPromise;
  }

  async refreshProjects(): Promise<void> {
    this.set({ projectsLoading: true });
    try {
      const res = await api.listProjects();
      this.set({ projects: res.projects, projectsLoading: false });
    } catch (e) {
      this.set({ projectsLoading: false });
      this.toast('刷新项目列表失败：' + errMsg(e), 'error');
    }
  }

  // --------------------------------------------------------------- projects
  private applyServerProject(
    project: Project,
    opts: { resetView?: boolean; keepJob?: boolean } = {},
  ): void {
    const st = this.state;
    const pageId =
      st.pageId && project.pages.some((p) => p.id === st.pageId)
        ? st.pageId
        : project.pages[0]?.id ?? null;
    const page = project.pages.find((p) => p.id === pageId);
    const selected =
      st.selectedBlockId && page && page.blocks.some((b) => b.id === st.selectedBlockId)
        ? st.selectedBlockId
        : null;
    const patch: Partial<WorkbenchState> = { project, pageId, selectedBlockId: selected };
    if (opts.resetView) {
      patch.view = 'blocks';
      patch.tool = 'select';
      patch.needsFit = true;
      patch.dirty = false;
    }
    this.set(patch);
    if (opts.resetView) {
      this.editSeq++;
      this.dirty = false;
      this.set({ saveStatus: 'saved', saveError: '' });
      if (this.state.viewport.w > 10) this.fitView();
    }
  }

  async openProject(pid: string): Promise<void> {
    await this.flushSave();
    this.set({ loadingProject: true });
    try {
      const project = await api.getProject(pid);
      if (this.jobTimer) {
        window.clearTimeout(this.jobTimer);
        this.jobTimer = null;
      }
      this.set({ job: null, modal: null, peeking: false, selectedBlockId: null, pageId: null });
      this.applyServerProject(project, { resetView: true });
    } catch (e) {
      this.toast('打开项目失败：' + errMsg(e), 'error');
    } finally {
      this.set({ loadingProject: false });
    }
  }

  async closeProject(): Promise<void> {
    await this.flushSave();
    if (this.jobTimer) {
      window.clearTimeout(this.jobTimer);
      this.jobTimer = null;
    }
    this.editSeq++;
    this.dirty = false;
    this.set({
      project: null,
      pageId: null,
      selectedBlockId: null,
      job: null,
      modal: null,
      peeking: false,
      saveStatus: 'saved',
      saveError: '',
    });
    void this.refreshProjects();
  }

  async createProject(name: string, files: File[], localDir: string): Promise<void> {
    const form = new FormData();
    form.append('name', name);
    if (localDir.trim()) form.append('local_dir', localDir.trim());
    for (const f of files) form.append('files', f, f.name);
    const project = await api.createProject(form);
    if (this.jobTimer) {
      window.clearTimeout(this.jobTimer);
      this.jobTimer = null;
    }
    this.dirty = false;
    this.editSeq++;
    this.set({
      project: null,
      pageId: null,
      selectedBlockId: null,
      job: null,
      modal: null,
      peeking: false,
      saveStatus: 'saved',
      saveError: '',
    });
    this.applyServerProject(project, { resetView: true });
    this.toast(`已创建项目：${project.name}（${project.pages.length} 页）`, 'success');
    void this.refreshProjects();
  }

  async deleteProject(pid: string): Promise<void> {
    await api.deleteProject(pid);
    this.toast('项目已删除', 'success');
    await this.refreshProjects();
  }

  async addPages(files: File[]): Promise<void> {
    const project = this.state.project;
    if (!project || files.length === 0) return;
    const ok = await this.flushSave();
    if (!ok) return;
    const form = new FormData();
    for (const f of files) form.append('files', f, f.name);
    try {
      const fresh = await api.addPages(project.id, form);
      this.applyServerProject(fresh);
      this.toast(`已追加页面，共 ${fresh.pages.length} 页`, 'success');
    } catch (e) {
      this.toast('导入页面失败：' + errMsg(e), 'error');
    }
  }

  async patchProjectFields(patch: Partial<Project>, successMsg?: string): Promise<void> {
    const project = this.state.project;
    if (!project) return;
    const ok = await this.flushSave();
    if (!ok) return;
    try {
      const fresh = await api.patchProject(project.id, patch);
      this.applyServerProject(fresh);
      if (successMsg) this.toast(successMsg, 'success');
    } catch (e) {
      this.toast('更新项目失败：' + errMsg(e), 'error');
    }
  }

  // -------------------------------------------------------- page & viewport
  selectPage(pageId: string): Promise<void> | void {
    if (pageId === this.state.pageId) return;
    return (async () => {
      await this.flushSave();
      const page = this.state.project?.pages.find((p) => p.id === pageId);
      if (!page) return;
      this.set({ pageId, selectedBlockId: null, needsFit: true, peeking: false });
      if (this.state.viewport.w > 10) this.fitView();
    })();
  }

  setViewport(w: number, h: number): void {
    if (w < 10 || h < 10) return;
    if (Math.abs(w - this.state.viewport.w) < 1 && Math.abs(h - this.state.viewport.h) < 1) return;
    this.set({ viewport: { w, h } });
    if (this.state.needsFit) this.fitView();
  }

  fitView(): void {
    const page = this.currentPage();
    const { w, h } = this.state.viewport;
    if (!page || w < 10 || h < 10) return;
    const z = Math.min(4, Math.max(0.05, Math.min((w - 32) / page.width, (h - 32) / page.height)));
    this.set({
      zoom: z,
      pan: { x: (w - page.width * z) / 2, y: (h - page.height * z) / 2 },
      needsFit: false,
    });
  }

  zoomAt(factor: number, cx: number, cy: number): void {
    const { zoom, pan } = this.state;
    const nz = Math.min(8, Math.max(0.05, zoom * factor));
    if (Math.abs(nz - zoom) < 1e-6) return;
    const ix = (cx - pan.x) / zoom;
    const iy = (cy - pan.y) / zoom;
    this.set({ zoom: nz, pan: { x: cx - ix * nz, y: cy - iy * nz }, needsFit: false });
  }

  zoomBy(factor: number): void {
    const { w, h } = this.state.viewport;
    this.zoomAt(factor, w / 2, h / 2);
  }

  setPan(x: number, y: number): void {
    this.set({ pan: { x, y } });
  }

  setView(view: ViewMode): void {
    this.set({ view, needsFit: false });
  }

  setTool(tool: WorkbenchState['tool']): void {
    this.set({ tool });
  }

  selectBlock(id: string | null): void {
    this.set({ selectedBlockId: id });
  }

  setPeeking(peeking: boolean): void {
    if (this.state.peeking !== peeking) this.set({ peeking });
  }

  setModal(modal: ModalKind): void {
    this.set({ modal });
  }

  // ----------------------------------------------------------- blocks saving
  private scheduleSave(): void {
    if (this.saveTimer) window.clearTimeout(this.saveTimer);
    this.saveTimer = window.setTimeout(() => {
      this.saveTimer = null;
      void this.flushSave();
    }, 1500);
  }

  updateBlocks(blocks: Block[], opts: { immediate?: boolean } = {}): void {
    const { project, pageId } = this.state;
    if (!project || !pageId) return;
    const hasTranslated = blocks.some((b) => b.translated_text.trim().length > 0);
    const pageStatus = hasTranslated ? 'translated' : blocks.length ? 'draft' : 'new';
    const pages = project.pages.map((p) =>
      p.id === pageId ? { ...p, blocks, status: pageStatus } : p,
    );
    this.editSeq++;
    this.dirty = true;
    this.set({
      project: { ...project, pages },
      saveStatus: 'dirty' as SaveStatus,
      saveError: '',
    });
    if (opts.immediate) void this.flushSave();
    else this.scheduleSave();
  }

  async flushSave(): Promise<boolean> {
    if (this.saveTimer) {
      window.clearTimeout(this.saveTimer);
      this.saveTimer = null;
    }
    if (this.savingPromise) await this.savingPromise;
    if (!this.dirty) return true;
    const st = this.state;
    const project = st.project;
    const pageId = st.pageId;
    if (!project || !pageId) return true;
    const page = project.pages.find((p) => p.id === pageId);
    if (!page) return true;
    const pid = project.id;
    const seq = this.editSeq;
    const blocksSnapshot: Block[] = JSON.parse(JSON.stringify(page.blocks));
    this.set({ saveStatus: 'saving' });
    const promise = (async (): Promise<boolean> => {
      try {
        const res = await api.putBlocks(pid, pageId, blocksSnapshot);
        if (this.state.project?.id !== pid) return true;
        if (this.editSeq === seq && this.state.pageId === pageId) {
          const freshPage = res.project.pages.find((p) => p.id === pageId);
          const sel = this.state.selectedBlockId;
          const stillThere = !!(sel && freshPage?.blocks.some((b) => b.id === sel));
          this.dirty = false;
          this.set({
            project: res.project,
            saveStatus: 'saved',
            saveError: '',
            selectedBlockId: stillThere ? sel : null,
          });
          return true;
        }
        if (this.state.pageId === pageId) {
          this.dirty = true;
          this.set({ saveStatus: 'dirty' });
          this.scheduleSave();
        }
        return true;
      } catch (e) {
        if (this.state.project?.id === pid) {
          this.set({ saveStatus: 'error', saveError: errMsg(e) });
        }
        this.toast('保存失败：' + errMsg(e), 'error');
        return false;
      }
    })();
    this.savingPromise = promise;
    const ok = await promise;
    if (this.savingPromise === promise) this.savingPromise = null;
    return ok;
  }

  updateBlock(blockId: string, patch: Partial<Block>): void {
    const page = this.currentPage();
    if (!page) return;
    const blocks = page.blocks.map((b) => (b.id === blockId ? { ...b, ...patch } : b));
    this.updateBlocks(blocks);
  }

  addBlock(bbox: BBox): void {
    const page = this.currentPage();
    if (!page) return;
    const id = 'b_' + Math.random().toString(36).slice(2, 10);
    const block: Block = {
      id,
      order: page.blocks.length + 1,
      bbox,
      source_text: '',
      translated_text: '',
      status: 'draft',
      erase_mode: 'auto_bg',
      erase_color: '#ffffff',
      style: {},
    };
    this.updateBlocks([...page.blocks, block]);
    this.set({ selectedBlockId: id });
  }

  deleteBlock(blockId: string): void {
    const page = this.currentPage();
    if (!page) return;
    const blocks = page.blocks
      .filter((b) => b.id !== blockId)
      .map((b, i) => ({ ...b, order: i + 1 }));
    if (this.state.selectedBlockId === blockId) this.set({ selectedBlockId: null });
    this.updateBlocks(blocks);
  }

  moveBlock(blockId: string, dir: -1 | 1): void {
    const page = this.currentPage();
    if (!page) return;
    const sorted = [...page.blocks].sort((a, b) => a.order - b.order);
    const idx = sorted.findIndex((b) => b.id === blockId);
    const swap = idx + dir;
    if (idx < 0 || swap < 0 || swap >= sorted.length) return;
    const tmp = sorted[idx];
    sorted[idx] = sorted[swap];
    sorted[swap] = tmp;
    const blocks = sorted.map((b, i) => ({ ...b, order: i + 1 }));
    this.updateBlocks(blocks);
  }

  private replacePage(projectId: string, page: Page): void {
    const st = this.state;
    if (!st.project || st.project.id !== projectId) return;
    const pages = st.project.pages.map((p) => (p.id === page.id ? page : p));
    const selected = st.selectedBlockId && page.blocks.some((b) => b.id === st.selectedBlockId) ? st.selectedBlockId : null;
    this.set({ project: { ...st.project, pages }, selectedBlockId: selected });
  }

  async translateBlock(blockId: string): Promise<void> {
    const project = this.state.project;
    const pageId = this.state.pageId;
    if (!project || !pageId) return;
    const ok = await this.flushSave();
    if (!ok) return;
    try {
      const res = await api.translateBlock(project.id, pageId, blockId);
      this.replacePage(project.id, res.page);
    } catch (e) {
      this.toast('翻译失败：' + errMsg(e), 'error');
    }
  }

  // ------------------------------------------------------------------- jobs
  async submitBatch(): Promise<void> {
    const cur = this.state.job;
    if (cur && ACTIVE_JOB.has(cur.status)) return;
    const ok = await this.flushSave();
    if (!ok) {
      this.toast('保存失败，无法开始批量翻译', 'error');
      return;
    }
    const project = this.state.project;
    if (!project || project.pages.length === 0) return;
    try {
      const job = await api.submitBatch(
        project.id,
        project.pages.map((p) => p.id),
        ['translate'],
      );
      this.set({ job });
      this.pollJob(job.id, project.id, 0);
      this.toast(`已开始批量翻译：${job.total_pages} 页`, 'info');
    } catch (e) {
      this.toast('批量翻译启动失败：' + errMsg(e), 'error');
    }
  }

  private pollJob(jobId: string, pid: string, failures: number): void {
    if (this.jobTimer) window.clearTimeout(this.jobTimer);
    const tick = async () => {
      if (!this.state.project || this.state.project.id !== pid) return;
      try {
        const job: Job = await api.getJob(jobId);
        if (!this.state.project || this.state.project.id !== pid) return;
        this.set({ job });
        if (ACTIVE_JOB.has(job.status)) {
          this.jobTimer = window.setTimeout(tick, 350);
          return;
        }
        this.jobTimer = null;
        await this.flushSave();
        try {
          const fresh = await api.getProject(pid);
          if (this.state.project?.id === pid) this.applyServerProject(fresh);
        } catch {
          /* ignore refresh failure; job result is still reported */
        }
        if (job.status === 'done') {
          this.toast(`批量翻译完成（${job.total_pages} 页）`, 'success');
        } else {
          const first = job.errors[0]?.message || '未知错误';
          this.toast(`批量翻译${job.status === 'partial' ? '部分完成' : '失败'}：${first}`, 'error');
        }
      } catch (e) {
        if (failures >= 5) {
          this.jobTimer = null;
          this.toast('轮询任务状态失败：' + errMsg(e), 'error');
          return;
        }
        this.jobTimer = window.setTimeout(tick, 800);
      }
    };
    void tick();
  }

  clearJob(): void {
    if (this.state.job && ACTIVE_JOB.has(this.state.job.status)) return;
    this.set({ job: null });
  }

  // --------------------------------------------------------- settings & misc
  async saveSettings(patch: Partial<Settings>): Promise<void> {
    try {
      const fresh = await api.putSettings(patch);
      this.set({ settings: fresh });
      this.toast('翻译 API 设置已保存', 'success');
    } catch (e) {
      this.toast('保存设置失败：' + errMsg(e), 'error');
    }
  }

  async saveGlossary(glossary: Record<string, string>): Promise<void> {
    await this.patchProjectFields({ glossary }, '术语表已保存');
  }

  async setEngineTranslator(translator: string): Promise<void> {
    const project = this.state.project;
    if (!project) return;
    await this.patchProjectFields({ engine_config: { ...project.engine_config, translator } }, '翻译引擎已切换');
  }

  async exportFormat(
    format: 'single_png' | 'zip_png' | 'project_zip',
    scope: 'current' | 'all' = 'all',
  ): Promise<void> {
    await this.flushSave();
    const project = this.state.project;
    const page = this.currentPage();
    if (!project || !page) return;
    let pageIds: string[] | undefined;
    if (format === 'single_png' || scope === 'current') pageIds = [page.id];
    try {
      const { blob, filename } = await api.exportProject(project.id, { format, page_ids: pageIds });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 5000);
      this.toast(`已导出：${filename}`, 'success');
    } catch (e) {
      this.toast('导出失败：' + errMsg(e), 'error');
    }
  }

  clearToast(): void {
    this.set({ toast: null });
  }
}

export const store = new WorkbenchStore();

export function useStore<T>(selector: (s: WorkbenchState) => T): T {
  const snapshot = useSyncExternalStore(store.subscribe, store.getState, store.getState);
  return selector(snapshot);
}

export { imageUrl };
export type { TextStyle };