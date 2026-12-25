# 漫画翻译工作台（manga-workbench）

本地优先、零重依赖启动、引擎可插拔的漫画翻译 / 嵌字工作台：手动框选文本框 → 手动录入或接 OCR → Mock / OpenAI 兼容 LLM 翻译 → Pillow 擦除原文 + 竖排/横排中文嵌字 → 导出单页 PNG、整本 ZIP 或可迁移工程包。

后端 Python（Flask + Pillow + NumPy），前端 React 18 + Vite + TypeScript。**前端编译在 GitHub Actions 上完成**，构建产物作为 `frontend-dist` artifact 提供下载（见下文）。

## 功能（v1）

- 导入：单图 / 多图 / ZIP / CBZ（自动解码 Shift-JIS / GBK / UTF-8 文件名并按自然序排页），或直接读取本机文件夹。
- 项目目录持久化：`workspace/projects/<id>/project.json` 原子写入，重启/崩溃不丢编辑，支持断点续做。
- 画布：三视图（① 原图 / ② 框选 / ③ 成品），滚轮缩放、空格拖拽平移、双击适应窗口；矩形拉框、8 点缩放、移动、排序、删除；`Tab` 按住闪回原图对比。
- 右侧编辑：原文 / 译文、单条翻译、状态（草稿 / 已翻译 / 已校对 / 已锁定）、擦除方式（自动取边缘色 / 固定颜色 / 不擦除）；每框可覆盖竖横排、字体、字号、自动适配、字色、描边色/宽度、行距、字距、对齐、内边距；未选中文本框时编辑项目默认样式。
- 自动保存：1.5 秒防抖写入，`Ctrl+S` 立即保存；切换页面/项目/导出前自动等待保存完成。
- 批量翻译：后台单线程任务逐页执行，顶部显示进度条；`locked` 文本框会被跳过；失败页记录错误不阻塞其他页。
- 引擎抽象 + 降级：
  - detector：`manual`（手动框选，缺检测模型时的默认降级）
  - ocr：`manual`（手动录入）
  - translator：`mock`（离线占位词典，零 Key 可跑通全流程）/ `openai`（任意 OpenAI 兼容 `/chat/completions`，整页批量发送、带术语表和上一页最后两句上下文、严格 JSON 校验）
  - inpainter：`pillow_edge_fill`（采样 bbox 外 4px 环的中位数颜色填充 + 羽化，纯 CPU）
- 嵌字：Pillow + FreeType；竖排从右到左按列排版，中文/日文标点映射（「」『』（）【】《》—…等）并做右上偏移，自动字号在 12–48px 间二分适配 bbox，支持描边；ASCII 连续串自动整体旋转 90° 竖排。
- 导出：当前页 PNG、整本/当前页成品 ZIP（`0001.png` 命名）、工程包 ZIP（`project.json` + `originals/` + `README.txt`，用于备份/迁移）。
- 字体：优先 `backend/assets/fonts/` 内置字体，其次自动发现 Windows 中文/日文字体（微软雅黑、黑体、等线、Noto、Yu Gothic 等 21 个）与 Linux Noto CJK 字体。

不包含（留待后续）：PDF/EPUB、云同步、多用户、Photoshop 级图层、本地大模型下载、自动检测 / OCR 模型、自由多边形。

## 目录结构

```
manga-workbench/
├─ app.py                     # Flask 入口：/api blueprints + 托管 backend/static 前端
├─ requirements.txt
├─ .github/workflows/build.yml# GH Actions：npm build + 上传 frontend-dist + 后端 E2E
├─ backend/
│  ├─ api/                    # projects.py / pages.py / jobs.py / settings.py
│  ├─ core/                   # storage / fonts / project_service / renderer / pipeline / jobs
│  ├─ engines/                # base / registry / detector_manual / ocr_manual /
│  │                          # translator_mock / translator_openai / inpainter_pillow /
│  │                          # typesetter_pillow
│  ├─ assets/fonts/           # 可选：放入自带字体（.ttf/.ttc/.otf）
│  └─ static/                 # 前端构建产物（git 忽略，由 GH artifact 解压得到）
├─ frontend/                  # React 18 + Vite + TypeScript 源码
├─ scripts/
│  ├─ gen_sample_manga.py     # 生成 3 页模拟漫画 + sample.cbz
│  └─ e2e_check.py            # 后端全链路验收（Flask test client）
├─ samples/                   # 生成的样例（git 忽略）
└─ workspace/                 # 本地数据（git 忽略）：config.json + projects/<id>/
```

## 快速开始（本地运行）

环境：Windows + Python 3.10（已装 Flask 2.2.2 / Pillow 9.3.0 / numpy 2.2.6 / requests 2.28.1），或按 `requirements.txt` 新建环境。

1. 获取前端构建产物（两种方式之一）：
   - **从 GitHub Actions 下载（推荐）**：等待 `Hana-ame/manga-translator` 的 `build` workflow 变绿后，执行
     ```bash
     gh run download -R Hana-ame/manga-translator -n frontend-dist -D backend/static
     ```
     或到 Actions run 页面下载 `frontend-dist` 压缩包并解压到 `backend/static/`（即 `backend/static/index.html` 存在）。
   - 有 Node 22 环境也可本地构建：`cd frontend && npm install && npm run build`（产物同样在 `backend/static/`）。
2. 启动后端：
   ```powershell
   cd D:\WorkPlace\manga-workbench
   E:\Python310\python.exe -X utf8 app.py
   ```
   默认监听 `http://127.0.0.1:8766`（端口避开本地 KB 的 8765）。可用环境变量 `MANGA_PORT`、`MANGA_HOST`、`MANGA_WORKSPACE` 覆盖。
3. 开发期前端热更新（可选）：`cd frontend && npm run dev`（http://127.0.0.1:5173，`/api` 代理到 8766）。

## 使用流程

1. **新建项目**：上传图片 / ZIP / CBZ，或填本机文件夹绝对路径（如 `D:\manga\chapter1`）→ 创建并打开。
2. **框选**：默认「② 框选」视图，按 `R` 进入拉框模式，在漫画气泡上拖出矩形；`V` 切回选择模式可拖动/8 点缩放。也可点右侧列表框的 ↑↓ 调序、× 删除。
3. **录原文 / 翻译**：右侧选中文本框后填「原文」（Mock 引擎内置样例词典：おはようございます→早上好、ありがとう→谢谢、本当ですか！？→真的吗！？ 等，其余返回 `【译】原文` 占位）；点「翻译此条」或顶栏「批量翻译」。
4. **设置引擎（可选）**：顶栏「设置」里填 OpenAI 兼容 API 地址 / Key / 模型，将引擎切到 `openai`（或 `auto` 跟随全局 provider）；`术语表` 可维护原文→统一译名。
5. **看成品 / 调样式**：切「③ 成品」查看擦除 + 竖排嵌字效果；右侧可改该框竖排/横排、字体、字号、描边等（每框覆盖，可一键重置为默认）。
6. **导出**：顶栏「导出」→ 当前页 PNG / 成品 ZIP / 工程包 ZIP。

### 快捷键

| 快捷键 | 作用 |
| --- | --- |
| `1` / `2` / `3` | 原图 / 框选 / 成品 三视图 |
| `V` / `R` | 选择（移动/缩放） / 拉框工具 |
| `Tab`（按住） | 闪回原图对比 |
| 空格 + 拖拽 / 鼠标中键 | 平移画布 |
| 滚轮 | 以光标为中心缩放 |
| 双击画布 | 适应窗口 |
| `Ctrl+S` | 立即保存 |
| `Delete` / `Backspace` | 删除选中文本框 |
| `Esc` | 关闭弹窗 / 取消选择 |

## API 一览（前缀 `/api`）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/health` | 服务、引擎可用性、字体数 |
| GET / PUT | `/settings` | 全局翻译 API 设置（存 `workspace/config.json`） |
| GET | `/fonts` | 可用字体列表与默认字体 |
| GET / POST | `/projects` | 项目列表 / 新建（multipart：`name`、`files`、`local_dir`；或 JSON `{name, local_dir}`） |
| GET / PATCH / DELETE | `/projects/<pid>` | 项目详情（含每页 `render_version`）/ 更新名称、术语表、默认样式、引擎配置 / 删除 |
| POST | `/projects/<pid>/pages` | 追加页面（multipart 文件或 JSON `local_dir`） |
| PUT | `/projects/<pid>/pages/<page_id>/blocks` | 全量保存该页文本框，返回更新后的 project/page/render_version |
| GET | `/projects/<pid>/pages/<page_id>/image?view=original\|clean\|rendered` | 三视图图片（ETag / 304，缓存文件按内容 hash 命名） |
| POST | `/projects/<pid>/pages/<page_id>/{detect,ocr,translate}` | 单页单步执行 |
| POST | `/projects/<pid>/pages/<page_id>/translate-block` | 单条翻译 `{block_id}` |
| POST | `/projects/<pid>/jobs/batch` | 批量任务 `{page_ids, steps}` → 202 `{job_id...}` |
| GET | `/jobs/<job_id>` / `/jobs` | 任务进度（`done_pages/total_pages/status/errors`）/ 列表 |
| POST | `/projects/<pid>/export` | `{format: single_png\|zip_png\|project_zip, page_ids?}` 文件流下载 |

## 数据模型（`workspace/projects/<id>/project.json`）

- project：`id / name / created_at / updated_at / source_lang / target_lang / reading_direction / glossary / engine_config / default_style / pages[]`
- page：`id / index / orig_filename / stored_filename / width / height / status / blocks[]`
- block：`id / order / bbox{x,y,w,h 原图像素} / source_text / translated_text / status(draft|translated|reviewed|locked) / erase_mode(auto_bg|fixed|none) / erase_color / style{}`
- `default_style`：`writing_mode=vertical / font_family / font_size=24 / auto_fit=true / color=#111111 / stroke_color=#FFFFFF / stroke_width=2 / line_spacing=1.25 / letter_spacing=0 / align=center / padding=6`
- block 的 `style` 为覆盖字段，未写字段继承 `default_style`；`locked` 在单条/批量翻译中都会被跳过。
- 缓存：`cache/<page>_clean_<hash>.png`（擦除底图）与 `cache/<page>_render_<hash>.png`（成品图），输入或样式变化自动生成新缓存文件。

## 构建与测试（GitHub Actions）

推送到 `main`（或手动 `workflow_dispatch`）触发 `.github/workflows/build.yml`：

1. Node 22：`frontend` 下 `npm install` + `npm run build`（即 `tsc --noEmit && vite build`，产物输出到 `backend/static/`）。
2. 上传 artifact **`frontend-dist`**（30 天保留）。
3. Python 3.10 + `fonts-noto-cjk` + `requirements.txt`：`compileall` 语法检查 → 生成样例漫画 → 跑 `scripts/e2e_check.py --require-static`（覆盖健康检查、CBZ 导入、文本框保存、Mock 翻译、锁定保护、三视图渲染、ETag 304、术语表/默认样式、本地文件夹追加、批量任务、三种导出、重启持久化、删除项目）。

本地只跑后端验收（需本机有中文字体）：
```powershell
E:\Python310\python.exe -X utf8 scripts\gen_sample_manga.py
E:\Python310\python.exe -X utf8 scripts\e2e_check.py
```

## 扩展新引擎

在 `backend/engines/` 新建类继承 `base.py` 中的接口并在 `registry.py` 注册：
- `Detector.detect(image_path, page) -> [{bbox: {x,y,w,h}}]`
- `OCREngine.recognize(image_path, block) -> str`
- `Translator.translate_batch(items, glossary, context, settings) -> {id: text}`（items 为 `[{id, text}]`）
- `Inpainter.inpaint(image, bbox, mode, color) -> PIL.Image`

高价值后续方向：onnxruntime + comic-text-detector（CPU 检测）、manga-ocr / rapidocr ONNX、整页多模态 LLM OCR、simple-lama ONNX 擦除。

## 已知限制

- v1 仅内置手动检测 / 手动 OCR 与边缘取色矩形擦除；擦除矩形会覆盖框内全部像素（包括气泡外的边框线），需要靠框选贴合气泡或改用「不擦除」直接盖字。
- 批量任务单线程顺序执行，无任务取消 / 持久化队列；页面很多时建议分批。
- 前端构建产物不提交到 git，首次本地运行前需从 Actions artifact 解压到 `backend/static/`。