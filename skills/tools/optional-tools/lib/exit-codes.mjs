// One exit code per kind of failure, so a caller can tell them apart.
export const EXIT = {
  ok: 0,
  usage: 2,
  prerequisite: 3, // Node or npm missing or too old, or no build for this platform
  offline: 4, // no network at all
  blocked: 5, // the network, a proxy or a policy refused the download
  folder: 6, // the tools folder could not be written
  toolBlocked: 7, // a downloaded tool was stopped from running
  failed: 8, // npm failed for another reason
  interrupted: 130,
};
