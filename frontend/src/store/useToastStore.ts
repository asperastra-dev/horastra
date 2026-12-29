import { create } from 'zustand';
import { ToastAction, ToastType } from '../components/ui/Toast';

interface Toast {
  id: string;
  message: string;
  type: ToastType;
  action?: ToastAction;
}

interface ToastStore {
  toasts: Toast[];
  addToast: (message: string, type: ToastType, action?: ToastAction) => void;
  removeToast: (id: string) => void;
  forgetActions: () => void;
}

export const useToastStore = create<ToastStore>((set) => ({
  toasts: [],
  addToast: (message, type, action) => {
    const id = Math.random().toString(36).substring(7);
    set((state) => ({
      // Trying the same thing again shows its message anew instead of a second copy
      toasts: [...state.toasts.filter((toast) => toast.message !== message), { id, message, type, action }],
    }));
  },
  removeToast: (id) => {
    set((state) => ({
      toasts: state.toasts.filter((toast) => toast.id !== id),
    }));
  },
  // They bring back tasks of a calendar that an import has replaced
  forgetActions: () => set((state) => ({ toasts: state.toasts.filter((toast) => !toast.action) })),
}));
