import type {
  FontInfo,
  Health,
  Job,
  Page,
  Project,
  ProjectSummary,
  Settings,
} from './types';

async function errorMessage(res: Response): Promise<string> {
  try {
    const data = await res.json();
    if (data && typeof data.error === 'string') return data.error;
  } catch {
    /* ignore */
  }
  return `HTTP ${res.status} ${res.statusText}`;
}

async function jsonRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = { ...(init.headers as Record<string, string> | undefined) };
  if (init.body && typeof init.body === 'string') {
    headers['Content-Type'] = 'application/json';
  }
  const res = await fetch(path, { ...init, headers });
  if (!res.ok) throw new Error(await errorMessage(res));
  if (res.status === 204) return undefined as unknown as T;
  return (await res.json()) as T;
}

function filenameFromDisposition(header: string | null, fallback: string): string {
  if (!header) return fallback;
  const star = /filename\*=UTF-8''([^;]+)/i.exec(header);
  if (star && star[1]) {
    try {
      return decodeURIComponent(star[1]);
    } catch {
      /* ignore */
    }
  }
  const plain = /filename="?([^";]+)"?/i.exec(header);
  if (plain && plain[1]) return plain[1];
  return fallback;
}

export const api = {
  health: () => jsonRequest<Health>('/api/health'),
  fonts: () => jsonRequest<{ fonts: FontInfo[]; default_font: string }>('/api/fonts'),
  getSettings: () => jsonRequest<Settings>('/api/settings'),
  putSettings: (patch: Partial<Settings>) =>
    jsonRequest<Settings>('/api/settings', { method: 'PUT', body: JSON.stringify(patch) }),

  listProjects: () => jsonRequest<{ projects: ProjectSummary[] }>('/api/projects'),
  createProject: (form: FormData) =>
    jsonRequest<Project>('/api/projects', { method: 'POST', body: form }),
  getProject: (pid: string) => jsonRequest<Project>(`/api/projects/${encodeURIComponent(pid)}`),
  patchProject: (pid: string, patch: Partial<Project>) =>
    jsonRequest<Project>(`/api/projects/${encodeURIComponent(pid)}`, {
      method: 'PATCH',
      body: JSON.stringify(patch),
    }),
  deleteProject: (pid: string) =>
    jsonRequest<{ ok: boolean }>(`/api/projects/${encodeURIComponent(pid)}`, { method: 'DELETE' }),
  addPages: (pid: string, form: FormData) =>
    jsonRequest<Project>(`/api/projects/${encodeURIComponent(pid)}/pages`, {
      method: 'POST',
      body: form,
    }),

  putBlocks: (pid: string, pageId: string, blocks: unknown) =>
    jsonRequest<{
      project: Project;
      page: Page;
      saved_at: string;
      page_status: string;
      render_version: string;
    }>(
      `/api/projects/${encodeURIComponent(pid)}/pages/${encodeURIComponent(pageId)}/blocks`,
      { method: 'PUT', body: JSON.stringify({ blocks }) },
    ),
  pageStep: (pid: string, pageId: string, step: 'detect' | 'ocr' | 'translate') =>
    jsonRequest<{ page: Page; render_version: string; page_status: string }>(
      `/api/projects/${encodeURIComponent(pid)}/pages/${encodeURIComponent(pageId)}/${step}`,
      { method: 'POST', body: JSON.stringify({}) },
    ),
  translateBlock: (pid: string, pageId: string, blockId: string) =>
    jsonRequest<{ page: Page; render_version: string; page_status: string }>(
      `/api/projects/${encodeURIComponent(pid)}/pages/${encodeURIComponent(pageId)}/translate-block`,
      { method: 'POST', body: JSON.stringify({ block_id: blockId }) },
    ),

  submitBatch: (pid: string, pageIds: string[], steps: string[]) =>
    jsonRequest<Job>(`/api/projects/${encodeURIComponent(pid)}/jobs/batch`, {
      method: 'POST',
      body: JSON.stringify({ page_ids: pageIds, steps }),
    }),
  getJob: (jobId: string) => jsonRequest<Job>(`/api/jobs/${encodeURIComponent(jobId)}`),

  exportProject: async (
    pid: string,
    body: { format: 'single_png' | 'zip_png' | 'project_zip'; page_ids?: string[] },
  ): Promise<{ blob: Blob; filename: string }> => {
    const res = await fetch(`/api/projects/${encodeURIComponent(pid)}/export`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    if (!res.ok) throw new Error(await errorMessage(res));
    const blob = await res.blob();
    const fallback = body.format === 'single_png' ? 'page.png' : body.format === 'zip_png' ? 'translated.zip' : 'project.zip';
    const filename = filenameFromDisposition(res.headers.get('Content-Disposition'), fallback);
    return { blob, filename };
  },
};

export function imageUrl(pid: string, page: Page, view: 'original' | 'clean' | 'rendered'): string {
  const v = view === 'original' ? '' : page.render_version || '';
  return `/api/projects/${encodeURIComponent(pid)}/pages/${encodeURIComponent(page.id)}/image?view=${view}&v=${encodeURIComponent(v)}`;
}