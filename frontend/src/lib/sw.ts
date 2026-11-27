/** Service-worker update state, exposed as a tiny external store. */
import { useSyncExternalStore } from "react";

let needRefresh = false;
let updater: ((reload?: boolean) => Promise<void>) | null = null;
const listeners = new Set<() => void>();

export function initServiceWorker(): void {
  if (!("serviceWorker" in navigator) || import.meta.env.DEV) return;
  import("virtual:pwa-register")
    .then(({ registerSW }) => {
      updater = registerSW({
        immediate: true,
        onNeedRefresh() {
          needRefresh = true;
          listeners.forEach((l) => l());
        },
        onRegisteredSW(_url, reg) {
          // Check for updates hourly while the app is open.
          if (reg) setInterval(() => void reg.update().catch(() => undefined), 60 * 60 * 1000);
        },
      });
    })
    .catch(() => undefined);
}

export function useUpdateAvailable(): boolean {
  return useSyncExternalStore(
    (cb) => {
      listeners.add(cb);
      return () => listeners.delete(cb);
    },
    () => needRefresh,
  );
}

export function applyUpdate(): void {
  void updater?.(true);
}
