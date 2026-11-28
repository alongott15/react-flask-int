/**
 * Offline support for runs.
 * - Outbox: runs that couldn't be uploaded are queued in IndexedDB and synced later
 *   (idempotent thanks to client_id).
 * - Active run snapshot: iOS may reload a backgrounded web app; the tracker state is
 *   checkpointed so an interrupted run can be resumed.
 */
import { createStore, del, get, set } from "idb-keyval";
import { api, ApiError, NetworkError } from "./api";
import type { RunSaveResponse } from "./types";

const store = createStore("rebelrun", "kv");
const OUTBOX = "outbox";
const ACTIVE = "active-run";

export interface QueuedRun { client_id: string; body: Record<string, unknown>; queued_at: string }

export async function outbox(): Promise<QueuedRun[]> {
  try {
    return (await get<QueuedRun[]>(OUTBOX, store)) ?? [];
  } catch {
    return [];
  }
}

export async function enqueueRun(body: Record<string, unknown>): Promise<void> {
  const items = await outbox();
  const id = String(body.client_id);
  if (!items.some((i) => i.client_id === id)) items.push({ client_id: id, body, queued_at: new Date().toISOString() });
  await set(OUTBOX, items, store);
}

let syncing = false;

/** Upload queued runs. Returns the responses of runs that were saved. */
export async function syncOutbox(): Promise<RunSaveResponse[]> {
  if (syncing || !navigator.onLine) return [];
  syncing = true;
  const saved: RunSaveResponse[] = [];
  try {
    let items = await outbox();
    for (const item of [...items]) {
      try {
        saved.push(await api<RunSaveResponse>("/runs", { method: "POST", body: item.body }));
        items = items.filter((i) => i.client_id !== item.client_id);
      } catch (e) {
        if (e instanceof NetworkError) break;
        if (e instanceof ApiError && e.status === 401) break;
        if (e instanceof ApiError && e.status >= 400 && e.status < 500 && e.status !== 429) {
          items = items.filter((i) => i.client_id !== item.client_id); // invalid forever: drop
        } else break;
      }
    }
    await set(OUTBOX, items, store);
  } finally {
    syncing = false;
  }
  return saved;
}

export async function saveActiveRun(snapshot: unknown): Promise<void> {
  try {
    await set(ACTIVE, snapshot, store);
  } catch {
    /* storage may be unavailable in private mode */
  }
}

export async function loadActiveRun<T>(): Promise<T | undefined> {
  try {
    return await get<T>(ACTIVE, store);
  } catch {
    return undefined;
  }
}

export async function clearActiveRun(): Promise<void> {
  try {
    await del(ACTIVE, store);
  } catch {
    /* ignore */
  }
}

export async function clearLocalData(): Promise<void> {
  try {
    await del(OUTBOX, store);
    await del(ACTIVE, store);
  } catch {
    /* ignore */
  }
}
