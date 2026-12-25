import { useEffect } from 'react';
import { store, useStore } from './store';
import TopBar from './components/TopBar';
import PageSidebar from './components/PageSidebar';
import CanvasView from './components/CanvasView';
import BlockPanel from './components/BlockPanel';
import ProjectsScreen from './components/ProjectsScreen';
import SettingsModal from './components/SettingsModal';
import ExportModal from './components/ExportModal';
import Toast from './components/Toast';

function isEditableTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  const tag = target.tagName;
  return tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || target.isContentEditable;
}

export default function App() {
  const booted = useStore((s) => s.booted);
  const project = useStore((s) => s.project);

  useEffect(() => {
    void store.boot();
  }, []);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
        e.preventDefault();
        if (store.state.project) {
          void store.flushSave().then((ok) => {
            if (ok) store.toast('已保存', 'success');
          });
        }
        return;
      }
      if (isEditableTarget(e.target)) return;
      const st = store.state;
      if (!st.project) return;
      if (e.key === 'Tab') {
        e.preventDefault();
        store.setPeeking(true);
        return;
      }
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      if (e.key === '1') store.setView('original');
      else if (e.key === '2') store.setView('blocks');
      else if (e.key === '3') store.setView('rendered');
      else if (e.key === 'v' || e.key === 'V') {
        if (st.view !== 'blocks') store.setView('blocks');
        store.setTool('select');
      } else if (e.key === 'r' || e.key === 'R') {
        store.setView('blocks');
        store.setTool('draw');
      } else if (e.key === 'Escape') {
        if (st.modal) store.setModal(null);
        else store.selectBlock(null);
      } else if ((e.key === 'Delete' || e.key === 'Backspace') && st.selectedBlockId) {
        e.preventDefault();
        store.deleteBlock(st.selectedBlockId);
      }
    };
    const onKeyUp = (e: KeyboardEvent) => {
      if (e.key === 'Tab') store.setPeeking(false);
    };
    const onBlur = () => store.setPeeking(false);
    window.addEventListener('keydown', onKeyDown);
    window.addEventListener('keyup', onKeyUp);
    window.addEventListener('blur', onBlur);
    return () => {
      window.removeEventListener('keydown', onKeyDown);
      window.removeEventListener('keyup', onKeyUp);
      window.removeEventListener('blur', onBlur);
    };
  }, []);

  if (!booted) {
    return <div className="boot-screen">正在加载漫画翻译工作台…</div>;
  }

  return (
    <>
      {project ? (
        <div className="workbench">
          <TopBar />
          <div className="workbench-body">
            <PageSidebar />
            <CanvasView />
            <BlockPanel />
          </div>
        </div>
      ) : (
        <ProjectsScreen />
      )}
      <SettingsModal />
      <ExportModal />
      <Toast />
    </>
  );
}