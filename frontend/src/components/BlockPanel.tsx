import { useEffect, useState } from 'react';
import { store, useStore } from '../store';
import type { Block, FontInfo, TextStyle } from '../types';

const STYLE_FALLBACK: Required<TextStyle> = {
  writing_mode: 'vertical',
  font_family: '',
  font_size: 24,
  auto_fit: true,
  color: '#111111',
  stroke_color: '#FFFFFF',
  stroke_width: 2,
  line_spacing: 1.25,
  letter_spacing: 0,
  align: 'center',
  padding: 6,
};

function blockSnippet(b: Block): string {
  const t = b.translated_text.trim() || b.source_text.trim();
  return t ? t.replace(/\s+/g, ' ') : '（空）';
}

interface StyleFieldsProps {
  values: TextStyle;
  fonts: FontInfo[];
  onChange: (key: keyof TextStyle, value: unknown) => void;
}

function StyleFields({ values, fonts, onChange }: StyleFieldsProps) {
  const v = { ...STYLE_FALLBACK, ...values };
  const num = (key: keyof TextStyle, fallback: number, min: number, max: number, step = 1) => (
    <input
      className="input"
      type="number"
      min={min}
      max={max}
      step={step}
      value={Number(v[key] ?? fallback)}
      onChange={(e) => {
        const n = Number(e.target.value);
        if (!Number.isNaN(n)) onChange(key, min === 0 && step === 1 && max >= 0 ? Math.max(0, n) : n);
      }}
    />
  );

  return (
    <div className="style-fields">
      <div className="field-row">
        <label>排版方向</label>
        <div className="pill-group">
          <button
            className={`pill-btn ${v.writing_mode === 'vertical' ? 'active' : ''}`}
            onClick={() => onChange('writing_mode', 'vertical')}
          >
            竖排
          </button>
          <button
            className={`pill-btn ${v.writing_mode === 'horizontal' ? 'active' : ''}`}
            onClick={() => onChange('writing_mode', 'horizontal')}
          >
            横排
          </button>
        </div>
      </div>

      <div className="field-row">
        <label>字体</label>
        <select className="input" value={v.font_family || ''} onChange={(e) => onChange('font_family', e.target.value)}>
          {!fonts.some((f) => f.id === v.font_family) && v.font_family && <option value={v.font_family}>{v.font_family}</option>}
          {fonts.map((f) => (
            <option key={f.id} value={f.id}>
              {f.name}
            </option>
          ))}
        </select>
      </div>

      <div className="field-grid-2">
        <div className="field-row">
          <label>字号</label>
          {num('font_size', 24, 6, 200)}
        </div>
        <div className="field-row">
          <label>描边宽</label>
          {num('stroke_width', 2, 0, 30)}
        </div>
        <div className="field-row">
          <label>行距</label>
          {num('line_spacing', 1.25, 0.8, 4, 0.05)}
        </div>
        <div className="field-row">
          <label>字距</label>
          {num('letter_spacing', 0, -20, 100, 0.5)}
        </div>
        <div className="field-row">
          <label>内边距</label>
          {num('padding', 6, 0, 200)}
        </div>
        <div className="field-row">
          <label>对齐</label>
          <select className="input" value={v.align} onChange={(e) => onChange('align', e.target.value)}>
            <option value="center">居中</option>
            <option value="left">左对齐</option>
            <option value="right">右对齐</option>
          </select>
        </div>
      </div>

      <div className="field-row">
        <label>自动适配</label>
        <label className="check-line">
          <input
            type="checkbox"
            checked={!!v.auto_fit}
            onChange={(e) => onChange('auto_fit', e.target.checked)}
          />
          <span>自动缩小字号以适配文本框（12–48px 二分）</span>
        </label>
      </div>

      <div className="field-grid-2">
        <div className="field-row">
          <label>文字颜色</label>
          <div className="color-line">
            <input
              type="color"
              value={String(v.color || '#111111')}
              onChange={(e) => onChange('color', e.target.value)}
            />
            <span className="muted small">{String(v.color || '#111111')}</span>
          </div>
        </div>
        <div className="field-row">
          <label>描边颜色</label>
          <div className="color-line">
            <input
              type="color"
              value={String(v.stroke_color || '#FFFFFF')}
              onChange={(e) => onChange('stroke_color', e.target.value)}
            />
            <span className="muted small">{String(v.stroke_color || '#FFFFFF')}</span>
          </div>
        </div>
      </div>
    </div>
  );
}

export default function BlockPanel() {
  const project = useStore((s) => s.project);
  const page = useStore((s) => {
    if (!s.project || !s.pageId) return null;
    return s.project.pages.find((p) => p.id === s.pageId) ?? null;
  });
  const selectedId = useStore((s) => s.selectedBlockId);
  const fonts = useStore((s) => s.fonts);
  const selected = page?.blocks.find((b) => b.id === selectedId) ?? null;
  const [translating, setTranslating] = useState(false);

  const [defDraft, setDefDraft] = useState<TextStyle>(() => ({
    ...STYLE_FALLBACK,
    ...(project?.default_style || {}),
  }));
  const defJson = JSON.stringify(project?.default_style || {});
  useEffect(() => {
    setDefDraft({ ...STYLE_FALLBACK, ...(project?.default_style || {}) });
  }, [project?.id, defJson]);

  if (!project || !page) return null;
  const blocks = [...page.blocks].sort((a, b) => a.order - b.order);

  const onTranslate = async () => {
    if (!selected || translating) return;
    setTranslating(true);
    try {
      await store.translateBlock(selected.id);
    } finally {
      setTranslating(false);
    }
  };

  const overrides = selected ? Object.keys(selected.style || {}).length : 0;

  return (
    <aside className="block-panel">
      <div className="panel-section">
        <div className="panel-head">
          <span>文本框</span>
          <span className="muted small">{blocks.length} 个</span>
        </div>
        {blocks.length === 0 ? (
          <div className="panel-empty">
            还没有文本框。切到「② 框选」视图（按 R 或点「拉框」），在画面上拖一个矩形即可创建。
          </div>
        ) : (
          <div className="block-list">
            {blocks.map((b) => (
              <div
                key={b.id}
                className={`block-item ${b.id === selectedId ? 'active' : ''}`}
                onClick={() => store.selectBlock(b.id)}
              >
                <span className={`status-dot status-${b.status}`} title={b.status} />
                <span className="block-item-order">#{b.order}</span>
                <span className="block-item-text" title={blockSnippet(b)}>
                  {blockSnippet(b)}
                </span>
                <span className="block-item-actions">
                  <button
                    className="mini-btn"
                    title="上移"
                    disabled={b.order <= 1}
                    onClick={(e) => {
                      e.stopPropagation();
                      store.moveBlock(b.id, -1);
                    }}
                  >
                    ↑
                  </button>
                  <button
                    className="mini-btn"
                    title="下移"
                    disabled={b.order >= blocks.length}
                    onClick={(e) => {
                      e.stopPropagation();
                      store.moveBlock(b.id, 1);
                    }}
                  >
                    ↓
                  </button>
                  <button
                    className="mini-btn danger"
                    title="删除文本框"
                    onClick={(e) => {
                      e.stopPropagation();
                      store.deleteBlock(b.id);
                    }}
                  >
                    ×
                  </button>
                </span>
              </div>
            ))}
          </div>
        )}
      </div>

      {selected ? (
        <div className="panel-section">
          <div className="panel-head">
            <span>
              编辑文本框 #{selected.order}
              {selected.status === 'locked' && <span className="lock-tag">已锁定</span>}
            </span>
            <button className="mini-btn" onClick={() => store.selectBlock(null)} title="取消选择">
              取消
            </button>
          </div>

          <div className="field-row">
            <label>原文</label>
            <textarea
              className="input textarea"
              rows={3}
              placeholder="原图上的文字（日文/英文…）；手动 OCR 下在这里输入"
              value={selected.source_text}
              onChange={(e) => store.updateBlock(selected.id, { source_text: e.target.value })}
            />
          </div>

          <div className="field-row">
            <label>译文</label>
            <textarea
              className="input textarea"
              rows={4}
              placeholder="中文译文；留空则成品图不擦除也不嵌字"
              value={selected.translated_text}
              onChange={(e) => store.updateBlock(selected.id, { translated_text: e.target.value })}
            />
          </div>

          <div className="btn-row">
            <button
              className="btn btn-secondary flex-1"
              onClick={() => void onTranslate()}
              disabled={translating || selected.status === 'locked' || !selected.source_text.trim()}
              title={
                selected.status === 'locked'
                  ? '已锁定，先解锁再翻译'
                  : !selected.source_text.trim()
                    ? '请先填写原文'
                    : '用当前翻译引擎翻译这一条'
              }
            >
              {translating ? '翻译中…' : '翻译此条'}
            </button>
            <button
              className="btn btn-ghost"
              onClick={() => store.updateBlock(selected.id, { status: selected.status === 'locked' ? 'translated' : 'locked' })}
              title="锁定后批量翻译会跳过此框"
            >
              {selected.status === 'locked' ? '解锁' : '锁定'}
            </button>
          </div>

          <div className="field-grid-2">
            <div className="field-row">
              <label>状态</label>
              <select
                className="input"
                value={selected.status}
                onChange={(e) => store.updateBlock(selected.id, { status: e.target.value as Block['status'] })}
              >
                <option value="draft">草稿</option>
                <option value="translated">已翻译</option>
                <option value="reviewed">已校对</option>
                <option value="locked">已锁定</option>
              </select>
            </div>
            <div className="field-row">
              <label>擦除方式</label>
              <select
                className="input"
                value={selected.erase_mode}
                onChange={(e) => store.updateBlock(selected.id, { erase_mode: e.target.value as Block['erase_mode'] })}
              >
                <option value="auto_bg">自动取边缘色</option>
                <option value="fixed">固定颜色</option>
                <option value="none">不擦除（直接覆盖）</option>
              </select>
            </div>
          </div>

          {selected.erase_mode === 'fixed' && (
            <div className="field-row">
              <label>擦除颜色</label>
              <div className="color-line">
                <input
                  type="color"
                  value={selected.erase_color || '#ffffff'}
                  onChange={(e) => store.updateBlock(selected.id, { erase_color: e.target.value })}
                />
                <span className="muted small">{selected.erase_color || '#ffffff'}</span>
              </div>
            </div>
          )}

          <div className="panel-subhead">
            <span>样式（此框）</span>
            <span className="muted small">
              {overrides > 0 ? `${overrides} 项覆盖` : '跟随默认'}
              {overrides > 0 && (
                <button className="link-btn" onClick={() => store.updateBlock(selected.id, { style: {} })}>
                  重置为默认
                </button>
              )}
            </span>
          </div>
          <StyleFields
            values={{ ...STYLE_FALLBACK, ...(project.default_style || {}), ...(selected.style || {}) }}
            fonts={fonts}
            onChange={(key, value) => {
              const next = { ...(selected.style || {}), [key]: value };
              store.updateBlock(selected.id, { style: next });
            }}
          />
        </div>
      ) : (
        <div className="panel-section">
          <div className="panel-head">
            <span>项目默认样式</span>
            <button
              className="mini-btn"
              onClick={() => setDefDraft({ ...STYLE_FALLBACK, ...(project.default_style || {}) })}
              title="还原为已保存的默认样式"
            >
              还原
            </button>
          </div>
          <div className="panel-empty">
            未选中文本框时编辑的是项目默认样式，所有未覆盖样式的文本框都会应用（切到「③ 成品」自动生效）。
          </div>
          <StyleFields
            values={{ ...STYLE_FALLBACK, ...defDraft }}
            fonts={fonts}
            onChange={(key, value) => setDefDraft((prev) => ({ ...prev, [key]: value }))}
          />
          <div className="btn-row">
            <button
              className="btn btn-primary btn-block"
              onClick={() => void store.patchProjectFields({ default_style: { ...STYLE_FALLBACK, ...defDraft } }, '默认样式已保存')}
            >
              保存为项目默认样式
            </button>
          </div>
        </div>
      )}
    </aside>
  );
}