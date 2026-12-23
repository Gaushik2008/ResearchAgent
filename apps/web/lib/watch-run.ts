const terminal = new Set([
  "completed", "partial", "failed", "cancelled", "interrupted", "budget_exhausted",
]);

export function isFinalRun(status: string) {
  return terminal.has(status);
}

export function watchRun<T extends { status: string }>(
  read: (signal: AbortSignal) => Promise<T>,
  update: (run: T | null, message: string | null) => void,
) {
  const controller = new AbortController();
  const { signal } = controller;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let last: T | null = null;
  let failures = 0;

  async function refresh() {
    let run: T;
    try {
      run = await read(signal);
    } catch (error) {
      if (signal.aborted) return;
      const status = (error as { response?: { status?: number } } | null)?.response?.status;
      if (status && status < 500 && status !== 408 && status !== 429) {
        update(null, status === 401 || status === 403
          ? "Check your sign-in and access to this run."
          : "This research run is unavailable.");
        return;
      }
      const delay = status === 429 ? 60 : Math.min(30, 3 * 2 ** failures);
      failures++;
      timer = setTimeout(refresh, delay * 1000);
      update(last, (last ? "Showing the last confirmed progress." : "Unable to load progress.") +
        " Retrying in " + delay + " seconds.");
      return;
    }
    if (signal.aborted) return;
    failures = 0;
    last = run;
    if (!isFinalRun(run.status)) timer = setTimeout(refresh, 2500);
    update(run, null);
  }

  void refresh();
  return () => {
    clearTimeout(timer);
    controller.abort();
  };
}
