import React, { useRef, useState } from 'react';
import { dataTransferApi, EXPORT_SECTIONS, ExportFile, ImportResult, SECTION_LABELS } from '../../api/dataTransfer';
import { useCalendarStore } from '../../store/useCalendarStore';
import { useToastStore } from '../../store/useToastStore';
import Backdrop from '../ui/Backdrop';

interface ImportModalProps {
  onClose: () => void;
  theme: 'dark' | 'light';
  onImported: (file: ExportFile) => void;
}

export const ImportModal: React.FC<ImportModalProps> = ({ onClose, theme, onImported }) => {
  const [data, setData] = useState<ExportFile | null>(null);
  const [result, setResult] = useState<ImportResult | null>(null); // Only if something needs to be read
  const [error, setError] = useState<string | null>(null);
  const [importing, setImporting] = useState(false);
  const chosenFile = useRef<File | undefined>(undefined); // A big file may be read after a later choice
  const addToast = useToastStore((state) => state.addToast);
  const timeFormat = useCalendarStore((state) => state.timeFormat);

  const handleFile = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    chosenFile.current = file;
    setData(null);
    setError(null);
    if (!file) return;

    try {
      const text = await file.text();
      if (chosenFile.current !== file) return;
      const parsed = JSON.parse(text);
      if (!EXPORT_SECTIONS.some((section) => parsed?.[section])) throw new Error();
      setData(parsed);
    } catch {
      if (chosenFile.current === file) setError('This is not a file exported from this application');
    }
  };

  const handleImport = async () => {
    if (!data) return;

    setImporting(true);
    setError(null);
    try {
      const imported = await dataTransferApi.importData(data, timeFormat);
      onImported(data);
      if (imported.messages.length > 0) {
        setResult(imported);
      } else {
        addToast(`Data imported\nYour previous data is in ${imported.backup}`, 'success');
        onClose();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to import data');
    } finally {
      setImporting(false);
    }
  };

  const bgClass = theme === 'dark' ? 'bg-slate-900' : 'bg-white';
  const borderClass = theme === 'dark' ? 'border-slate-700' : 'border-slate-300';
  const textClass = theme === 'dark' ? 'text-slate-100' : 'text-slate-900';

  if (result) {
    return (
      <Backdrop onClose={onClose} className="z-[9999]">
        <div
          role="dialog"
          aria-label="Data imported"
          className={`${bgClass} ${textClass} custom-scrollbar max-h-full w-full max-w-md overflow-y-auto rounded-2xl border p-6 shadow-2xl ${borderClass}`}
        >
          <h2 className="mb-4 text-xl font-bold">Data imported, with changes</h2>
          <div className="space-y-4 text-sm">
            {result.messages.map((message) => {
              const [title, ...details] = message.split('\n');
              return (
                <div key={title}>
                  <p className="font-medium">{title}</p>
                  {details.length > 0 && (
                    <ul className="mt-1 list-disc break-words pl-5">
                      {details.map((line, index) => <li key={index}>{line}</li>)}
                    </ul>
                  )}
                </div>
              );
            })}
            <p className="break-words text-slate-600 dark:text-slate-400">
              To go back, import the copy of your previous data: {result.backup}
            </p>
          </div>
          <button
            onClick={onClose}
            className="mt-6 w-full rounded-lg bg-accent-700 px-4 py-2 text-sm font-medium text-on-accent transition-colors hover:bg-accent-800"
          >
            Close
          </button>
        </div>
      </Backdrop>
    );
  }

  return (
    <Backdrop onClose={importing ? undefined : onClose} className="z-[9999]">
      <div className={`${bgClass} rounded-2xl shadow-2xl max-w-md w-full border ${borderClass}`}>
        <div className="p-6">
          <div className="flex items-center justify-between mb-6">
            <h2 className={`text-xl font-bold ${textClass}`}>
              Import Data
            </h2>
            <button
              onClick={onClose}
              disabled={importing}
              aria-label="Close"
              className="text-slate-400 hover:text-slate-600 dark:hover:text-slate-300 text-2xl leading-none disabled:cursor-not-allowed disabled:opacity-50"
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
                disabled={importing}
                className={`w-full disabled:opacity-50 px-3 py-2 text-sm rounded-lg border ${borderClass} ${textClass} file:mr-4 file:py-2 file:px-4 file:rounded-lg file:border-0 file:text-sm file:font-medium file:bg-accent-600 file:text-on-accent hover:file:bg-accent-700 file:cursor-pointer cursor-pointer`}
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
                onClick={onClose}
                disabled={importing}
                className={`flex-1 rounded-lg border px-4 py-2 text-sm font-medium transition-colors hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-50 dark:hover:bg-slate-800 ${borderClass} ${textClass}`}
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleImport}
                disabled={!data || importing}
                className="flex-1 rounded-lg bg-accent-700 px-4 py-2 text-sm font-medium text-on-accent transition-colors hover:bg-accent-800 disabled:opacity-50 disabled:cursor-not-allowed"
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
