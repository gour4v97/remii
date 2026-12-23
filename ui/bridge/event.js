import { token } from './token.js';

const handlers = new Map();
let source = null;

function ensureSource() {
  if (source) return;
  source = new EventSource(`/api/events?token=${encodeURIComponent(token)}`);
  source.onmessage = (msg) => {
    try {
      const { event, payload } = JSON.parse(msg.data);
      for (const fn of handlers.get(event) ?? []) {
        fn({ event, payload });
      }
    } catch {
      // ignore malformed keepalive/event
    }
  };
}

export function listen(name, handler) {
  ensureSource();
  if (!handlers.has(name)) handlers.set(name, new Set());
  handlers.get(name).add(handler);
  return Promise.resolve(() => {
    handlers.get(name)?.delete(handler);
  });
}
