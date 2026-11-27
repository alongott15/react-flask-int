/** Keep the screen on during a run (iOS 16.4+ Safari, 18.4+ home-screen apps). */

let sentinel: WakeLockSentinel | null = null;
let wanted = false;

async function request(): Promise<boolean> {
  if (!("wakeLock" in navigator)) return false;
  try {
    sentinel = await navigator.wakeLock.request("screen");
    sentinel.addEventListener("release", () => {
      sentinel = null;
    });
    return true;
  } catch {
    return false;
  }
}

function onVisibility() {
  if (wanted && document.visibilityState === "visible" && !sentinel) void request();
}

export async function acquireWakeLock(): Promise<boolean> {
  wanted = true;
  document.addEventListener("visibilitychange", onVisibility);
  return request();
}

export function releaseWakeLock(): void {
  wanted = false;
  document.removeEventListener("visibilitychange", onVisibility);
  void sentinel?.release().catch(() => undefined);
  sentinel = null;
}

export function wakeLockSupported(): boolean {
  return "wakeLock" in navigator;
}
