import React, { useState } from 'react';
import { aiApi } from '../../api/ai';
import { useToastStore } from '../../store/useToastStore';
import { LLMProvider, LLMSettings } from '../../types/ai';

interface ApiKeyFieldProps {
  provider: LLMProvider;
  storage: string; // What keeps the key
  onChange: (settings: LLMSettings) => void;
}

const buttonClass =
  'rounded-lg border border-slate-300 px-3 text-sm font-medium hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-50 dark:border-slate-700 dark:hover:bg-slate-800';

/** The key of a cloud provider. A saved key is never shown, only its end. */
export const ApiKeyField: React.FC<ApiKeyFieldProps> = ({ provider, storage, onChange }) => {
  const [key, setKey] = useState('');
  const [busy, setBusy] = useState(false);
  const addToast = useToastStore((state) => state.addToast);

  const change = async (request: () => Promise<LLMSettings>, message: string) => {
    setBusy(true);
    try {
      onChange(await request());
      setKey('');
      addToast(message, 'success');
    } catch (error) {
      addToast(error instanceof Error ? error.message : 'Failed to change the key', 'error');
    } finally {
      setBusy(false);
    }
  };

  const handleSave = (event: React.FormEvent) => {
    event.preventDefault();
    change(() => aiApi.saveKey(provider.id, key.trim()), 'Key saved');
  };

  const isSaved = provider.key_source === 'app';
  const ending = provider.key_end ? ` ending in ${provider.key_end}` : '';
  const hints = {
    app: `The key${ending} is kept in ${storage}.`,
    env: `Using the key${ending} from ${provider.key_env} in .env. A key added here replaces it.`,
    none: `It will be kept in ${storage}.`,
  };

  return (
    <form onSubmit={handleSave}>
      <label htmlFor="ai-key" className="mb-1 block text-sm text-slate-600 dark:text-slate-400">API key</label>
      <div className="flex gap-2">
        <input
          id="ai-key"
          type="password"
          value={key}
          onChange={(e) => setKey(e.target.value)}
          placeholder={provider.key_source ? 'Paste a new key to replace it' : 'Paste your key'}
          autoComplete="off"
          spellCheck={false}
          className="min-w-0 flex-1 rounded-lg border border-slate-300 bg-slate-100 px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
        />
        <button type="submit" disabled={busy || !key.trim()} className={buttonClass}>
          Save key
        </button>
        {isSaved && (
          <button
            type="button"
            disabled={busy}
            onClick={() => change(() => aiApi.deleteKey(provider.id), 'Key removed')}
            className={buttonClass}
          >
            Remove
          </button>
        )}
      </div>
      <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">{hints[provider.key_source ?? 'none']}</p>
    </form>
  );
};
