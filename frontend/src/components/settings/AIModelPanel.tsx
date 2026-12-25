import React, { useEffect, useState } from 'react';
import { aiApi } from '../../api/ai';
import { useToastStore } from '../../store/useToastStore';
import { LLMSettings } from '../../types/ai';
import { pickFile } from '../../utils/desktop';
import { ApiKeyField } from './ApiKeyField';

interface AIModelPanelProps {
  theme: 'dark' | 'light';
}

const GGUF_PROVIDER = 'llamacpp'; // The app runs the model from a file by itself

type ModelList =
  | { status: 'loading' }
  | { status: 'ready'; names: string[] }
  | { status: 'error'; message: string };

const errorMessage = (error: unknown, fallback: string) =>
  error instanceof Error && error.message ? error.message : fallback;

export const AIModelPanel: React.FC<AIModelPanelProps> = ({ theme }) => {
  const [settings, setSettings] = useState<LLMSettings | null>(null);
  const [providerId, setProviderId] = useState('');
  const [model, setModel] = useState('');
  const [serverPath, setServerPath] = useState('');
  const [models, setModels] = useState<ModelList>({ status: 'loading' });
  const [checkCount, setCheckCount] = useState(0);
  const [saving, setSaving] = useState(false);
  const addToast = useToastStore((state) => state.addToast);

  const provider = settings?.providers.find((item) => item.id === providerId);
  const isFile = providerId === GGUF_PROVIDER;
  const needsKey = provider !== undefined && !provider.is_configured;

  useEffect(() => {
    aiApi
      .getSettings()
      .then((data) => {
        setSettings(data);
        setProviderId(data.provider);
        setServerPath(data.server_path);
        setModel(data.providers.find((item) => item.id === data.provider)?.model ?? '');
      })
      .catch((error) => {
        addToast(errorMessage(error, 'Failed to load AI settings'), 'error');
      });
  }, [addToast]);

  useEffect(() => {
    if (!providerId || needsKey || isFile) return;

    let isCurrent = true;
    setModels({ status: 'loading' });
    aiApi
      .getModels(providerId)
      .then((names) => isCurrent && setModels({ status: 'ready', names }))
      .catch((error) => {
        if (isCurrent) {
          setModels({ status: 'error', message: errorMessage(error, 'Failed to load models') });
        }
      });

    return () => {
      isCurrent = false;
    };
  }, [providerId, needsKey, isFile, checkCount]);

  const handleKeyChange = (data: LLMSettings) => {
    setSettings(data);
    setCheckCount((count) => count + 1); // The list of models shows whether the key works
  };

  const handleProviderChange = (id: string) => {
    setProviderId(id);
    setModel(settings?.providers.find((item) => item.id === id)?.model ?? '');
  };

  const handleSave = async () => {
    setSaving(true);
    try {
      setSettings(await aiApi.updateSettings(providerId, model.trim(), serverPath.trim()));
      addToast('AI model saved', 'success');
    } catch (error) {
      addToast(errorMessage(error, 'Failed to save AI settings'), 'error');
    } finally {
      setSaving(false);
    }
  };

  const subtextClass = theme === 'dark' ? 'text-slate-400' : 'text-slate-600';
  const warningClass = theme === 'dark' ? 'text-amber-400' : 'text-amber-700';
  const fieldClass = theme === 'dark'
    ? 'border-slate-700 bg-slate-800 text-slate-200'
    : 'border-slate-300 bg-slate-100 text-slate-900';

  const renderFileField = (
    id: string,
    label: string,
    value: string,
    setValue: (path: string) => void,
    extension: string
  ) => (
    <div>
      <label htmlFor={id} className={`block text-sm ${subtextClass} mb-1`}>{label}</label>
      <div className="flex gap-2">
        <input
          id={id}
          type="text"
          value={value}
          onChange={(e) => setValue(e.target.value)}
          spellCheck={false}
          className={`min-w-0 flex-1 rounded-lg border px-3 py-2 text-sm ${fieldClass}`}
        />
        <button
          onClick={() => pickFile(extension).then((path) => path && setValue(path))}
          className="rounded-lg border border-slate-300 px-3 text-sm font-medium hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
        >
          Browse
        </button>
      </div>
    </div>
  );

  const renderStatus = () => {
    if (isFile) {
      return (
        <p className={`text-sm ${subtextClass}`}>
          The app starts the model when you open the assistant, and stops it after 15 minutes
          without use or when you close the app.
        </p>
      );
    }
    if (needsKey) {
      return (
        <p className={`break-words text-sm ${warningClass}`}>
          {settings?.key_storage
            ? 'Add a key to use this provider'
            : `Set ${provider.key_env} in ${settings?.env_file} and restart the app`}
        </p>
      );
    }
    if (models.status === 'loading') {
      return <p className={`text-sm ${subtextClass}`}>Loading models...</p>;
    }
    if (models.status === 'error') {
      return (
        <p className={`text-sm ${warningClass}`}>
          {models.message}{' '}
          <button className="underline" onClick={() => setCheckCount((count) => count + 1)}>
            Retry
          </button>
        </p>
      );
    }
    if (models.names.length === 0) {
      return <p className={`text-sm ${warningClass}`}>Connected, but no models are installed</p>;
    }
    if (model.trim() && !models.names.includes(model.trim())) {
      return <p className={`text-sm ${warningClass}`}>Connected, but this model is not in the list</p>;
    }
    return (
      <p className={`text-sm ${subtextClass}`}>
        Connected, {models.names.length} available{' '}
        <button className="underline" onClick={() => setCheckCount((count) => count + 1)}>
          Check again
        </button>
      </p>
    );
  };

  if (!settings) return null;

  return (
    <div>
      <div className="space-y-3">
        <div>
          <label htmlFor="ai-provider" className={`block text-sm ${subtextClass} mb-1`}>Provider</label>
          <select
            id="ai-provider"
            value={providerId}
            onChange={(e) => handleProviderChange(e.target.value)}
            className={`w-full rounded-lg border px-3 py-2 text-sm ${fieldClass}`}
          >
            {settings.providers.map((item) => (
              <option key={item.id} value={item.id}>
                {item.label}{item.is_configured ? '' : ' - no key'}
              </option>
            ))}
          </select>
        </div>

        {settings.key_storage && provider?.key_env && (
          <ApiKeyField
            key={provider.id}
            provider={provider}
            storage={settings.key_storage}
            onChange={handleKeyChange}
          />
        )}

        {isFile ? (
          <>
            {renderFileField('ai-model-file', 'Model file (.gguf)', model, setModel, 'gguf')}
            {renderFileField('ai-server-file', 'llama-server.exe from llama.cpp', serverPath, setServerPath, 'exe')}
          </>
        ) : (
        <div>
          <label htmlFor="ai-model" className={`block text-sm ${subtextClass} mb-1`}>Model</label>
          <input
            id="ai-model"
            type="text"
            list="ai-model-names"
            value={model}
            onChange={(e) => setModel(e.target.value)}
            placeholder="Model name"
            className={`w-full rounded-lg border px-3 py-2 text-sm ${fieldClass}`}
          />
          <datalist id="ai-model-names">
            {!needsKey && models.status === 'ready' &&
              models.names.map((name) => <option key={name} value={name} />)}
          </datalist>
        </div>
        )}

        {renderStatus()}

        <button
          onClick={handleSave}
          disabled={saving || !model.trim() || (isFile && !serverPath.trim())}
          className="rounded-lg bg-accent-700 px-4 py-2 text-sm font-medium text-on-accent hover:bg-accent-800 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {saving ? 'Saving...' : 'Save AI model'}
        </button>
      </div>
    </div>
  );
};
