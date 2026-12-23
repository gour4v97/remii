// Per-run secret from the URL the Python app opened; its API rejects calls without it.
export const token = new URLSearchParams(location.search).get('token') ?? '';
