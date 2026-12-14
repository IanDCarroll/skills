// Whether a skill's tools can be used as installed, and if not, why.

export function detectState({ skillLock, olderLocks = [], installedLock, binFolderExists }) {
  if (skillLock === null) return { usable: false, reason: "This skill has no package-lock.json, so it has no tools." };
  if (installedLock === null || !binFolderExists) return { usable: false, reason: "The tools are not installed." };
  if (olderLocks.includes(installedLock)) return { usable: true, reason: "The tools are installed from this skill's older pins, because the newest did not suit this computer or its registry." };
  if (installedLock !== skillLock) {
    return { usable: false, reason: "The tools were installed from older pins than this skill now uses, so they need updating." };
  }
  return { usable: true, reason: "The tools are installed from this skill's current pins." };
}
