import { token } from './token.js';

export async function invoke(cmd, args = {}) {
  const res = await fetch('/api/invoke', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Remii-Token': token },
    body: JSON.stringify({ cmd, args }),
  });
  const data = await res.json();
  if (!res.ok || data.error !== undefined) {
    throw data.error ?? `Command ${cmd} failed`;
  }
  return data.result;
}
