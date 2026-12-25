import { useEffect, useState } from 'react';
import { store, useStore } from '../store';
import type { Settings } from '../types';

type Tab = 'settings' | 'glossary';

export default function SettingsModal() {
  const modal = useStore((s) => s.modal);
  const project = useStore((s) => s.project);
  const settings = useStore((s) => s.settings);
  const health = useStore((s) => s.health);
  const open = modal === 'settings' || modal === 'glossary';
  const [tab, setTab] = useState<Tab>('settings');

  const [form, setForm] = useState<Settings>({ ...settings, api_key: '' });
  const [keyTouched, setKeyTouched] = useState(false);
  const [saving, setSaving] = useState(false);

  const [rows, setRows] = useState<{ k: string; v: string }[]>([]);
  const [glossarySaving, setGlossarySaving] = useState(false);

  useEffect(() => {
    if (modal === 'settings' || modal === 'glossary') {
      setTab(modal);
    }
  }, [modal]);

  useEffect(() => {
    if (modal === 'settings') {
      setForm({ ...settings, api_key: '' });
      setKeyTouched(false);
    }
  }, [modal, settings]);

  const glossaryJson = JSON.stringify(project?.glossary || {});
  useEffect(() => {
    if (modal === 'glossary') {
      setRows(Object.entries(project?.glossary || {}).map(([k, v]) => ({ k, v })));
    }
  }, [modal, project?.id, glossaryJson]);

  if (!open) return null;

  const close = () => store.setModal(null);

  const saveSettings = async () => {
    setSaving(true);
    const patch: Partial<Settings> = {
      provider: form.provider,
      api_base: form.api_base.trim(),
      model: form.model.trim(),
      temperature: Number(form.temperature) || 0.3,
      timeout: Number(form.timeout) || 120,
    };
    if (keyTouched) patch.api_key = form.api_key;
    await store.saveSettings(patch);
    setSaving(false);
    setKeyTouched(false);
    setForm((prev) => ({ ...prev, api_key: '' }));
  };

  const addRow = () => setRows((prev) => [...prev, { k: '', v: '' }]);
  const updateRow = (i: number, patch: Partial<{ k: string; v: string }>) =>
    setRows((prev) => prev.map((r, j) => (j === i ? { ...r, ...patch } : r)));
  const removeRow = (i: number) => setRows((prev) => prev.filter((_, j) => j !== i));

  const saveGlossary = async () => {
    const obj: Record<string, string> = {};
    for (const r of rows) {
      const k = r.k.trim();
      if (k) obj[k] = r.v.trim();
    }
    setGlossarySaving(true);
    await store.saveGlossary(obj);
    setGlossarySaving(false);
  };

  const translatorNow = project?.engine_config?.translator || 'auto';

  return (
    <div className="modal-backdrop" onMouseDown={close}>
      <div className="modal" onMouseDown={(e) => e.stopPropagation()}>
        <div className="modal-head">
          <div className="modal-tabs">
            <button className={`modal-tab ${tab === 'settings' ? 'active' : ''}`} onClick={() => setTab('settings')}>
              翻译设置
            </button>
            <button
              className={`modal-tab ${tab === 'glossary' ? 'active' : ''}`}
              onClick={() => setTab('glossary')}
              disabled={!project}
              title={!project ? '打开项目后可编辑术语表' : '项目术语表'}
            >
              术语表
            </button>
          </div>
          <button className="icon-btn" onClick={close} title="关闭（Esc）">
            ×
          </button>
        </div>

        {tab === 'settings' ? (
          <div className="modal-body">
            <h3>翻译 API（全局）</h3>
            <p className="muted small">
              本地使用 Mock 占位翻译时不需要任何 API Key；配置 OpenAI 兼容接口（OpenAI / DeepSeek / 本地网关）后，
              把本项目引擎切到 auto 或 openai 即可真实翻译。
            </p>

            <div className="field-grid-2">
              <div className="field-row">
                <label>默认引擎</label>
                <select
                  className="input"
                  value={form.provider}
                  onChange={(e) => setForm((p) => ({ ...p, provider: e.target.value }))}
                >
                  <option value="mock">mock — 离线占位翻译</option>
                  <option value="openai">openai — OpenAI 兼容 API</option>
                </select>
              </div>
              <div className="field-row">
                <label>模型 model</label>
                <input
                  className="input"
                  placeholder="gpt-4o-mini / deepseek-chat …"
                  value={form.model}
                  onChange={(e) => setForm((p) => ({ ...p, model: e.target.value }))}
                />
              </div>
            </div>

            <div className="field-row">
              <label>API 地址 api_base</label>
              <input
                className="input"
                placeholder="https://api.openai.com/v1"
                value={form.api_base}
                onChange={(e) => setForm((p) => ({ ...p, api_base: e.target.value }))}
              />
              <span className="muted small">请求会发往 {'{api_base}'}/chat/completions（如果已以 /chat/completions 结尾则直接使用）</span>
            </div>

            <div className="field-row">
              <label>API Key</label>
              <div className="inline-row">
                <input
                  className="input flex-1"
                  type="password"
                  autoComplete="off"
                  placeholder={settings.api_key_set ? '已配置（留空保持不变）' : '未配置（本地接口可留空）'}
                  value={form.api_key}
                  onChange={(e) => {
                    setForm((p) => ({ ...p, api_key: e.target.value }));
                    setKeyTouched(true);
                  }}
                />
                <button
                  className="btn btn-ghost btn-sm"
                  onClick={() => {
                    setForm((p) => ({ ...p, api_key: '' }));
                    setKeyTouched(true);
                  }}
                  title="保存时清空已存 Key"
                >
                  清空 Key
                </button>
              </div>
              <span className="muted small">Key 只保存在本机 workspace/config.json，不会上传到别处</span>
            </div>

            <div className="field-grid-2">
              <div className="field-row">
                <label>temperature</label>
                <input
                  className="input"
                  type="number"
                  step={0.1}
                  min={0}
                  max={2}
                  value={form.temperature}
                  onChange={(e) => setForm((p) => ({ ...p, temperature: Number(e.target.value) }))}
                />
              </div>
              <div className="field-row">
                <label>超时（秒）</label>
                <input
                  className="input"
                  type="number"
                  min={5}
                  step={1}
                  value={form.timeout}
                  onChange={(e) => setForm((p) => ({ ...p, timeout: Number(e.target.value) }))}
                />
              </div>
            </div>

            <div className="btn-row">
              <button className="btn btn-primary" onClick={() => void saveSettings()} disabled={saving}>
                {saving ? '保存中…' : '保存 API 设置'}
              </button>
            </div>

            {project && (
              <>
                <h3>本项目引擎</h3>
                <div className="field-grid-2">
                  <div className="field-row">
                    <label>翻译引擎</label>
                    <select
                      className="input"
                      value={translatorNow}
                      onChange={(e) => void store.setEngineTranslator(e.target.value)}
                    >
                      <option value="auto">auto（按全局设置：openai 或 mock）</option>
                      <option value="mock">mock（离线占位）</option>
                      <option value="openai">openai（强制走 OpenAI 兼容 API）</option>
                    </select>
                  </div>
                  <div className="field-row">
                    <label>检测 / OCR / 擦除</label>
                    <div className="static-value">
                      手动框选（detector=manual） / 手动录入（ocr=manual） / 边缘取色擦除（pillow_edge_fill）
                    </div>
                  </div>
                </div>
              </>
            )}

            {health && (
              <div className="health-line muted small">
                后端 v{health.version} · 工作区 {health.workspace} · 可用翻译引擎：
                {health.engines.translator.map((t) => `${t.name}${t.available ? '' : '（未配置）'}`).join('、')}
              </div>
            )}
          </div>
        ) : (
          <div className="modal-body">
            <h3>术语表（{project?.name}）</h3>
            <p className="muted small">
              术语表会随每次整页翻译一起发送给翻译引擎（llm），提示模型统一译名；每行一条「原文 → 译文」。
            </p>
            {rows.length === 0 && <div className="panel-empty">还没有术语，点下面「＋ 添加术语」。</div>}
            <div className="glossary-rows">
              {rows.map((r, i) => (
                <div className="glossary-row" key={i}>
                  <input
                    className="input"
                    placeholder="原文术语（如 先輩）"
                    value={r.k}
                    onChange={(e) => updateRow(i, { k: e.target.value })}
                  />
                  <span className="muted">→</span>
                  <input
                    className="input"
                    placeholder="统一译名（如 前辈）"
                    value={r.v}
                    onChange={(e) => updateRow(i, { v: e.target.value })}
                  />
                  <button className="mini-btn danger" onClick={() => removeRow(i)} title="删除">
                    ×
                  </button>
                </div>
              ))}
            </div>
            <div className="btn-row">
              <button className="btn btn-ghost" onClick={addRow}>
                ＋ 添加术语
              </button>
              <button className="btn btn-primary" onClick={() => void saveGlossary()} disabled={glossarySaving}>
                {glossarySaving ? '保存中…' : '保存术语表'}
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}