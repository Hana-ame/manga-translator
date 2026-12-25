import { store, useStore } from '../store';

export default function Toast() {
  const toast = useStore((s) => s.toast);
  if (!toast) return null;
  return (
    <div className={`toast toast-${toast.kind}`} onClick={() => store.clearToast()} role="status">
      {toast.text}
    </div>
  );
}