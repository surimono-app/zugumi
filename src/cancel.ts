import { aborted, EngineError } from "./engines/types";

/** Structural validation also accepts signals supplied by another window. */
export function isAbortSignal(value: unknown): value is AbortSignal {
  return (
    value !== null &&
    typeof value === "object" &&
    "aborted" in value &&
    typeof value.aborted === "boolean" &&
    "addEventListener" in value &&
    typeof value.addEventListener === "function" &&
    "removeEventListener" in value &&
    typeof value.removeEventListener === "function"
  );
}

/** Register cancellation before starting deferred provider work. A caller may
 * stop waiting while already started work finishes its observed cleanup. */
export function abortable<T>(
  work: Promise<T> | (() => Promise<T>),
  signal?: AbortSignal,
): Promise<T> {
  // Existing callers can still supply a started promise. Its failure must be
  // observed even if reading or registering the signal fails immediately.
  if (typeof work !== "function") void work.catch(() => {});
  if (!signal) {
    try {
      return typeof work === "function" ? work() : work;
    } catch (error) {
      return Promise.reject(error);
    }
  }
  return new Promise<T>((resolve, reject) => {
    let settled = false;
    let listening = false;
    const cleanup = () => {
      if (!listening) return;
      listening = false;
      try {
        signal.removeEventListener("abort", stop);
      } catch {
        // Host cleanup cannot change a completed result or reject an orphaned
        // promise chain. The settled listener is inert if it remains attached.
      }
    };
    const complete = (value: T) => {
      if (settled) return;
      settled = true;
      cleanup();
      resolve(value);
    };
    const fail = (error: unknown) => {
      if (settled) return;
      settled = true;
      cleanup();
      reject(error);
    };
    const stop = () => fail(aborted());
    try {
      if (signal.aborted) {
        stop();
        return;
      }
      listening = true;
      signal.addEventListener("abort", stop, { once: true });
      if (settled || signal.aborted) {
        stop();
        return;
      }
    } catch {
      fail(
        new EngineError(
          "request.invalid",
          "signal",
          "描画の中断通知を登録できませんでした。",
        ),
      );
      return;
    }
    try {
      const pending = typeof work === "function" ? work() : work;
      // Both callbacks settle normally; there is no discarded rejecting
      // finally-chain when the host's listener cleanup throws.
      void pending.then(complete, fail);
    } catch (error) {
      fail(error);
    }
  });
}
