import React, { useEffect } from 'react';
import { CircleAlert, CircleCheck, Info, X } from 'lucide-react';
import { useToastStore } from '../../store/useToastStore';

export type ToastType = 'success' | 'error' | 'info';

export interface ToastAction {
  label: string;
  run: () => void;
}

interface ToastProps {
  id: string;
  message: string; // Lines after the first one are details
  type: ToastType;
  action?: ToastAction;
}

// Problems need more time to read than "Saved"
const LOOKS = {
  success: { Icon: CircleCheck, color: 'text-green-600 dark:text-green-400', duration: 3000 },
  error: { Icon: CircleAlert, color: 'text-red-600 dark:text-red-400', duration: 8000 },
  info: { Icon: Info, color: 'text-accent-600 dark:text-accent-400', duration: 6000 },
};

const Toast: React.FC<ToastProps> = ({ id, message, type, action }) => {
  const removeToast = useToastStore((state) => state.removeToast);
  const { Icon, color } = LOOKS[type];
  const duration = action ? 8000 : LOOKS[type].duration;
  const [title, ...details] = message.split('\n');

  useEffect(() => {
    const timer = setTimeout(() => removeToast(id), duration);
    return () => clearTimeout(timer);
  }, [id, duration, removeToast]);

  return (
    <div
      className="flex w-fit max-w-md animate-toast-in items-start gap-3 rounded-lg border border-slate-300 bg-white px-4 py-3 text-sm text-slate-900 shadow-2xl dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
      role={type === 'error' ? 'alert' : 'status'}
    >
      <Icon className={`h-5 w-5 shrink-0 ${color}`} aria-hidden="true" />
      <div className="min-w-0 flex-1 break-words">
        <p className="line-clamp-3 font-medium">{title}</p>
        {details.map((line) => (
          <p key={line} className="mt-0.5 text-slate-600 dark:text-slate-400">{line}</p>
        ))}
      </div>
      {action && (
        <button
          onClick={() => {
            removeToast(id);
            action.run();
          }}
          className="shrink-0 font-semibold underline"
        >
          {action.label}
        </button>
      )}
      <button
        onClick={() => removeToast(id)}
        aria-label="Close"
        className="shrink-0 rounded text-slate-500 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-100"
      >
        <X className="h-5 w-5" />
      </button>
    </div>
  );
};

export const ToastContainer: React.FC = () => {
  const toasts = useToastStore((state) => state.toasts);

  return (
    <div className="fixed bottom-6 left-6 z-[9999] space-y-2">
      {toasts.map((toast) => (
        <Toast key={toast.id} {...toast} />
      ))}
    </div>
  );
};
