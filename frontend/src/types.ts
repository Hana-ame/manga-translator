export interface FontInfo {
  id: string;
  name: string;
  filename: string;
  source: string;
}

export interface EngineInfo {
  id: string;
  name: string;
  description: string;
  available: boolean;
}

export interface Engines {
  detector: EngineInfo[];
  ocr: EngineInfo[];
  translator: EngineInfo[];
  inpainter: EngineInfo[];
}

export interface Health {
  ok: boolean;
  version: string;
  workspace: string;
  engines: Engines;
  fonts_count: number;
  projects_count: number;
}

export interface Settings {
  provider: 'mock' | 'openai' | string;
  api_base: string;
  api_key: string;
  model: string;
  temperature: number;
  timeout: number;
  api_key_set?: boolean;
}

export interface BBox {
  x: number;
  y: number;
  w: number;
  h: number;
}

export type BlockStatus = 'draft' | 'translated' | 'reviewed' | 'locked';
export type EraseMode = 'auto_bg' | 'fixed' | 'none';

export interface TextStyle {
  writing_mode?: 'vertical' | 'horizontal';
  font_family?: string;
  font_size?: number;
  auto_fit?: boolean;
  color?: string;
  stroke_color?: string;
  stroke_width?: number;
  line_spacing?: number;
  letter_spacing?: number;
  align?: 'left' | 'center' | 'right';
  padding?: number;
}

export interface Block {
  id: string;
  order: number;
  bbox: BBox;
  source_text: string;
  translated_text: string;
  status: BlockStatus;
  erase_mode: EraseMode;
  erase_color: string;
  style: TextStyle;
}

export interface Page {
  id: string;
  index: number;
  orig_filename: string;
  stored_filename: string;
  width: number;
  height: number;
  status: 'new' | 'draft' | 'translated' | string;
  blocks: Block[];
  render_version?: string;
  created_at?: string;
  updated_at?: string;
}

export interface EngineConfig {
  detector?: string;
  ocr?: string;
  translator?: string;
  inpainter?: string;
}

export interface Project {
  id: string;
  name: string;
  created_at: string;
  updated_at: string;
  source_lang: string;
  target_lang: string;
  reading_direction: string;
  glossary: Record<string, string>;
  engine_config: EngineConfig;
  default_style: TextStyle;
  pages: Page[];
}

export interface ProjectSummary {
  id: string;
  name: string;
  page_count: number;
  block_count: number;
  translated_count: number;
  created_at: string;
  updated_at: string;
  cover_url: string | null;
}

export interface JobError {
  page_id: string;
  message: string;
}

export interface Job {
  id: string;
  project_id: string;
  type: string;
  steps: string[];
  page_ids: string[];
  total_pages: number;
  done_pages: number;
  current_page: string | null;
  status: 'queued' | 'running' | 'done' | 'partial' | 'failed' | string;
  errors: JobError[];
  created_at: string;
  updated_at: string;
}

export type ViewMode = 'original' | 'blocks' | 'rendered';
export type ToolMode = 'select' | 'draw';
export type SaveStatus = 'saved' | 'dirty' | 'saving' | 'error';
export type ModalKind = 'settings' | 'glossary' | 'export' | null;

export interface ToastMessage {
  id: number;
  text: string;
  kind: 'info' | 'success' | 'error';
}

export interface WorkbenchState {
  booted: boolean;
  projects: ProjectSummary[];
  projectsLoading: boolean;
  project: Project | null;
  pageId: string | null;
  selectedBlockId: string | null;
  view: ViewMode;
  tool: ToolMode;
  zoom: number;
  pan: { x: number; y: number };
  viewport: { w: number; h: number };
  needsFit: boolean;
  fonts: FontInfo[];
  settings: Settings;
  health: Health | null;
  saveStatus: SaveStatus;
  saveError: string;
  job: Job | null;
  toast: ToastMessage | null;
  modal: ModalKind;
  peeking: boolean;
  loadingProject: boolean;
}