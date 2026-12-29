import React, { useState } from 'react';
import { dataTransferApi, EXPORT_SECTIONS, ExportSection, SECTION_LABELS } from '../../api/dataTransfer';
import { useToastStore } from '../../store/useToastStore';
import Backdrop from '../ui/Backdrop';

interface ExportModalProps {
  isOpen: boolean;
  onClose: () => void;
  theme: 'dark' | 'light';
}

export const ExportModal: React.FC<ExportModalProps> = ({ isOpen, onClose, theme }) => {
  const [exportOptions, setExportOptions] = useState<Record<ExportSection, boolean>>({
    recurring: true,
    backlog: true,
    scheduled: true,
    settings: false,
  });
  const [exporting, setExporting] = useState(false);
  const addToast = useToastStore((state) => state.addToast);
  const [fileName, setFileName] = useState('scheduler-export');

  const handleExport = async () => {
    setExporting(true);
    try {
      const data = await dataTransferApi.exportData(exportOptions);
      const url = URL.createObjectURL(
        new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
      );
      const link = document.createElement('a');
      link.href = url;
      link.download = `${fileName.trim() || 'scheduler-export'}.json`;
      link.click();
      URL.revokeObjectURL(url);
      onClose();
    } catch (error) {
      addToast(error instanceof Error ? error.message : 'Failed to export data', 'error');
    } finally {
      setExporting(false);
    }
  };

  const toggleOption = (option: ExportSection) => {
    setExportOptions(prev => ({ ...prev, [option]: !prev[option] }));
  };

  if (!isOpen) return null;

  const bgClass = theme === 'dark' ? 'bg-slate-900' : 'bg-white';
  const borderClass = theme === 'dark' ? 'border-slate-700' : 'border-slate-300';
  const textClass = theme === 'dark' ? 'text-slate-100' : 'text-slate-900';
  const inputClass = theme === 'dark'
    ? 'bg-slate-800 border-slate-700 text-slate-100'
    : 'bg-white border-slate-300 text-slate-900';

  return (
    <Backdrop onClose={onClose} className="z-[9999]">
      <div role="dialog" aria-modal="true" aria-label="Export data" className={`${bgClass} rounded-2xl shadow-2xl max-w-md w-full border ${borderClass}`}>
        <div className="p-6">
          <div className="flex items-center justify-between mb-6">
            <h2 className={`text-xl font-bold ${textClass}`}>
              Export Data
            </h2>
            <button
              onClick={onClose}
              className="text-slate-400 hover:text-slate-600 dark:hover:text-slate-300 text-2xl leading-none"
            >
              ×
            </button>
          </div>

          <div className="space-y-4">
            {/* Export Options */}
            <div>
              <label className={`block text-sm font-medium ${textClass} mb-3`}>
                Select data to export
              </label>
              <div className="space-y-2.5">
                {EXPORT_SECTIONS.map((section) => (
                  <label
                    key={section}
                    className={`flex items-center gap-3 p-3 rounded-lg border cursor-pointer transition-colors ${
                      exportOptions[section]
                        ? 'border-accent-500 bg-accent-50 dark:bg-accent-900/20'
                        : 'border-slate-300 dark:border-slate-600 hover:border-slate-400 dark:hover:border-slate-500'
                    }`}
                  >
                    <input
                      type="checkbox"
                      checked={exportOptions[section]}
                      onChange={() => toggleOption(section)}
                      className="w-4 h-4 rounded border-slate-300 dark:border-slate-600 text-accent-600 focus:ring-2 focus:ring-accent-500"
                    />
                    <span className={`text-sm font-medium ${textClass}`}>{SECTION_LABELS[section]}</span>
                  </label>
                ))}
              </div>
            </div>

            {/* File Name */}
            <div>
              <label className={`block text-sm font-medium ${textClass} mb-2`}>
                Export file name
              </label>
              <input
                type="text"
                value={fileName}
                onChange={(e) => setFileName(e.target.value)}
                placeholder="export-filename"
                className={`w-full px-3 py-2 text-sm rounded-lg border focus:outline-none focus:ring-2 focus:ring-accent-500 ${inputClass}`}
              />
              <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
                File will be saved as {fileName}.json
              </p>
            </div>

            {/* Buttons */}
            <div className="flex gap-3 pt-2">
              <button
                type="button"
                onClick={onClose}
                className={`flex-1 rounded-lg border px-4 py-2 text-sm font-medium transition-colors hover:bg-slate-100 dark:hover:bg-slate-800 ${borderClass} ${textClass}`}
              >
                Cancel
              </button>
              <button
                onClick={handleExport}
                disabled={exporting || !Object.values(exportOptions).some(v => v)}
                className="flex-1 rounded-lg bg-accent-700 px-4 py-2 text-sm font-medium text-on-accent transition-colors hover:bg-accent-800 disabled:opacity-50 disabled:cursor-not-allowed"
              >
                Export
              </button>
            </div>
          </div>
        </div>
      </div>
    </Backdrop>
  );
};
