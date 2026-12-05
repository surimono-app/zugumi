import { aborted } from "./engines/types";

/** Let a caller stop waiting while the underlying provider finishes cleanup. */
export function abortable<T>(
  promise: Promise<T>,
  signal?: AbortSignal,
): Promise<T> {
  if (!signal) return promise;
  if (signal.aborted) {
    // The provider was already started by the caller. Even when its result is
    // discarded, observe a late failure so it cannot escape as an unhandled
    // rejection in the embedding application.
    void promise.catch(() => {});
    return Promise.reject(aborted());
  }
  return new Promise<T>((resolve, reject) => {
    const stop = () => reject(aborted());
    signal.addEventListener("abort", stop, { once: true });
    promise
      .then(resolve, reject)
      .finally(() => signal.removeEventListener("abort", stop));
  });
}
