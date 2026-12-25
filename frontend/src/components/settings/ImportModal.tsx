import React, { useState } from 'react';
import { dataTransferApi, EXPORT_SECTIONS, ExportFile, SECTION_LABELS } from '../../api/dataTransfer';
import { useToastStore } from '../../store/useToastStore';
import Backdrop from '../ui/Backdrop';

interface ImportModalProps {
  isOpen: boolean;
  onClose: () => void;
  theme: 'dark' | 'light';
  onImported: () => void;
}

export const ImportModal: React.FC<ImportModalProps> = ({ isOpen, onClose, theme, onImported }) => {
  const [data, setData] = useState<ExportFile | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [importing, setImporting] = useState(false);
  const addToast = useToastStore((state) => state.addToast);

  const handleClose = () => {
    setData(null);
    setError(null);
    onClose();
  };

  const handleFile = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    setData(null);
    setError(null);
    if (!file) return;

    try {
      const parsed = JSON.parse(await file.text());
      if (!EXPORT_SECTIONS.some((section) => parsed?.[section])) throw new Error();
      setData(parsed);
    } catch {
      setError('This is not a file exported from this application');
    }
  };

  const handleImport = async () => {
    if (!data) return;

    setImporting(true);
    setError(null);
    try {
      await dataTransferApi.importData(data);
      addToast('Data imported', 'success');
      onImported();
      handleClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to import data');
    } finally {
      setImporting(false);
    }
  };

  if (!isOpen) return null;

  const bgClass = theme === 'dark' ? 'bg-slate-900' : 'bg-white';
  const borderClass = theme === 'dark' ? 'border-slate-700' : 'border-slate-300';
  const textClass = theme === 'dark' ? 'text-slate-100' : 'text-slate-900';

  return (
    <Backdrop onClose={importing ? undefined : onClose} className="z-[9999]">
      <div className={`${bgClass} rounded-2xl shadow-2xl max-w-md w-full border ${borderClass}`}>
        <div className="p-6">
          <div className="flex items-center justify-between mb-6">
            <h2 className={`text-xl font-bold ${textClass}`}>
              Import Data
            </h2>
            <button
              onClick={handleClose}
              className="text-slate-400 hover:text-slate-600 dark:hover:text-slate-300 text-2xl leading-none"
            >
              ×
            </button>
          </div>

          <div className="space-y-4">
            <div className={`p-4 rounded-lg bg-yellow-50 dark:bg-yellow-900/20 border border-yellow-200 dark:border-yellow-800`}>
              <p className="text-sm text-yellow-900 dark:text-yellow-300">
                <strong>Warning:</strong> Importing replaces the sections found in the file. The current data in them is deleted.
              </p>
            </div>

            <div>
              <label className={`block text-sm font-medium ${textClass} mb-3`}>
                Select JSON file to import
              </label>
              <input
                type="file"
                accept=".json"
                onChange={handleFile}
                className={`w-full px-3 py-2 text-sm rounded-lg border ${borderClass} ${textClass} file:mr-4 file:py-2 file:px-4 file:rounded-lg file:border-0 file:text-sm file:font-medium file:bg-accent-600 file:text-on-accent hover:file:bg-accent-700 file:cursor-pointer cursor-pointer`}
              />
              <p className="text-xs text-slate-500 dark:text-slate-400 mt-2">
                Only .json files exported from this application are supported
              </p>
            </div>

            {data && (
              <div className={`text-sm ${textClass}`}>
                <p className="font-medium mb-1">Will be replaced:</p>
                <ul className="list-disc pl-5">
                  {EXPORT_SECTIONS.filter((section) => data[section]).map((section) => {
                    const content = data[section];
                    return (
                      <li key={section}>
                        {SECTION_LABELS[section]}
                        {Array.isArray(content) && ` (${content.length} in the file)`}
                      </li>
                    );
                  })}
                </ul>
                {data.recurring && !data.scheduled && (
                  <p className="mt-2">
                    The coming tasks of your current recurring tasks are deleted too, also those you
                    moved or edited in the calendar. The ones from the file take their place.
                  </p>
                )}
              </div>
            )}

            {error && <p className="text-sm text-red-600 dark:text-red-400">{error}</p>}

            <div className="flex gap-3 pt-2">
              <button
                type="button"
                onClick={handleClose}
                className={`flex-1 rounded-lg border px-4 py-2 text-sm font-medium transition-colors hover:bg-slate-100 dark:hover:bg-slate-800 ${borderClass} ${textClass}`}
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleImport}
                disabled={!data || importing}
                className="flex-1 rounded-lg bg-accent-600 px-4 py-2 text-sm font-medium text-on-accent transition-colors hover:bg-accent-700 disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {importing ? 'Importing...' : 'Replace and Import'}
              </button>
            </div>
          </div>
        </div>
      </div>
    </Backdrop>
  );
};
