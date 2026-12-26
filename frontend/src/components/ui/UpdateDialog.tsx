import { useEffect, useState } from 'react'

import Backdrop from './Backdrop'
import LicenseLink from './LicenseLink'
import { useToastStore } from '../../store/useToastStore'
import { useUIStore } from '../../store/useUIStore'
import { useUpdateStore } from '../../store/useUpdateStore'
import { getErrorMessage } from '../../utils/errors'

const HOUR = 60 * 60 * 1000
const DAY = 24 * HOUR

/** Looks for a new version now and once a day. The app can run in the background for weeks. */
const useUpdateChecks = () => {
  const checksUpdates = useUIStore((state) => state.checksUpdates)
  const check = useUpdateStore((state) => state.check)

  useEffect(() => {
    if (!checksUpdates) return
    let lastCheck = 0
    const checkIfDue = () => {
      if (Date.now() - lastCheck < DAY) return
      // Without internet it tries again in an hour, and nobody has to know
      check().then(() => { lastCheck = Date.now() }, () => undefined)
    }
    // The api is there before its functions, so look for the one that is needed
    window.addEventListener('pywebviewready', checkIfDue)
    if (window.pywebview?.api?.find_update) checkIfDue()
    const timer = setInterval(checkIfDue, HOUR)
    return () => {
      window.removeEventListener('pywebviewready', checkIfDue)
      clearInterval(timer)
    }
  }, [checksUpdates, check])
}

const UpdateDialog = () => {
  useUpdateChecks()
  const { update, isInstalling, isDialogOpen, setDialogOpen, install } = useUpdateStore()
  const addToast = useToastStore((state) => state.addToast)
  // The version and not just yes: a later check may find another one with other terms
  const [acceptedVersion, setAcceptedVersion] = useState<string | null>(null)

  if (!update || !isDialogOpen) return null

  const isAccepted = !update.has_new_license || acceptedVersion === update.version
  const close = () => setDialogOpen(false)
  const handleInstall = () =>
    install().catch((error) => addToast(getErrorMessage(error, 'Failed to update.'), 'error'))

  return (
    <Backdrop onClose={isInstalling ? undefined : close}>
      <div
        role="dialog"
        aria-label="Update"
        className="w-full max-w-md rounded-xl bg-white p-6 shadow-2xl dark:bg-slate-900"
      >
        <h2 className="text-lg font-semibold">Version {update.version} is available</h2>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          You have {update.current}. Your tasks and settings stay.
        </p>
        {update.notes.trim() && (
          <div className="custom-scrollbar mt-4 max-h-60 overflow-y-auto whitespace-pre-line break-words rounded-lg bg-slate-100 p-3 text-sm dark:bg-slate-800">
            {update.notes.trim()}
          </div>
        )}
        {update.has_new_license ? (
          <div className="mt-4 text-sm">
            <p className="font-medium">This version comes with new license terms.</p>
            <LicenseLink url={update.license_url}>Read the new license</LicenseLink>
            <label className="mt-3 flex items-center gap-2">
              <input
                type="checkbox"
                className="h-4 w-4"
                checked={isAccepted}
                disabled={isInstalling}
                onChange={(e) => setAcceptedVersion(e.target.checked ? update.version : null)}
              />
              I accept the new license terms
            </label>
          </div>
        ) : (
          <p className="mt-4">
            <LicenseLink url={update.license_url}>License</LicenseLink>
          </p>
        )}
        <div className="mt-6 flex justify-end gap-3">
          <button
            onClick={close}
            disabled={isInstalling}
            className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium hover:bg-slate-100 disabled:opacity-50 dark:border-slate-700 dark:hover:bg-slate-800"
          >
            Later
          </button>
          <button
            onClick={handleInstall}
            disabled={isInstalling || !isAccepted}
            className="rounded-lg bg-accent-700 px-4 py-2 text-sm font-medium text-on-accent hover:bg-accent-800 disabled:opacity-50"
          >
            {isInstalling ? 'Downloading...' : update.has_new_license ? 'Accept and update' : 'Update now'}
          </button>
        </div>
      </div>
    </Backdrop>
  )
}

export default UpdateDialog
