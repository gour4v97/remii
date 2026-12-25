<script>
  import { ui, unseenReleases, needsModel } from './state.svelte.js';
  import Logo from './Logo.svelte';
  import Icon from './Icon.svelte';

  const PAGES = [
    { id: 'home', name: 'Home' },
    { id: 'dictation', name: 'Dictation' },
    { id: 'words', name: 'Words' },
    { id: 'keys', name: 'API keys' },
    { id: 'general', name: 'General' },
  ];

  const unseen = $derived(unseenReleases().length > 0);

  const statusPill = $derived.by(() => {
    if (!ui.app.hookOk) return { tone: 'failure', label: 'Key hook off' };
    if (ui.phase === 'recording' || ui.phase === 'handsFree') return { tone: 'accent', label: 'Listening' };
    if (ui.phase === 'processing') return { tone: 'processing', label: 'Transcribing' };
    if (needsModel()) {
      return ui.app.local.downloading
        ? { tone: 'processing', label: 'Downloading' }
        : { tone: 'failure', label: 'Setup needed' };
    }
    if (ui.phase === 'error') return { tone: 'failure', label: 'Error' };
    return { tone: 'success', label: 'Armed' };
  });

  // Up and Down move focus through every item, What's new included; Enter
  // or Space opens the page.
  function onKey(event) {
    const items = [...event.currentTarget.querySelectorAll('[data-page]')];
    const i = items.indexOf(document.activeElement);
    if (i < 0) return;
    const next = {
      ArrowDown: (i + 1) % items.length,
      ArrowUp: (i - 1 + items.length) % items.length,
      Home: 0,
      End: items.length - 1,
    }[event.key];
    if (next === undefined) return;
    event.preventDefault();
    items[next].focus();
  }
</script>

{#snippet item(id, name, dot = false)}
  <button
    type="button"
    class="item"
    data-page={id}
    aria-current={ui.page === id ? 'page' : undefined}
    title={name}
    onclick={() => (ui.page = id)}
  >
    <Icon name={id} />
    <span class="label">{name}</span>
    {#if dot}<span class="dot" title="New notes"></span><span class="sr">, new notes</span>{/if}
  </button>
{/snippet}

<!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
<nav aria-label="Remii" onkeydown={onKey}>
  <div class="brand">
    <Logo size={28} />
    <span class="brand-text label">
      <span class="brand-name">Remii</span>
      <span class="brand-tag">STUDIO</span>
    </span>
  </div>
  <ul>
    {#each PAGES as page (page.id)}
      <li>{@render item(page.id, page.name)}</li>
    {/each}
  </ul>
  <div class="foot">
    <div class="status-pill {statusPill.tone}" title="Dictation status: {statusPill.label}">
      <span class="status-dot" aria-hidden="true"></span>
      <span class="label">{statusPill.label}</span>
    </div>
    {@render item('whats-new', "What's new", unseen)}
    <p class="version mono">v{ui.app.version}</p>
  </div>
</nav>

<style>
  nav {
    display: flex;
    flex-direction: column;
    height: 100%;
    padding: 18px 12px 14px;
    background: var(--sidebar);
    border-right: 1px solid var(--hairline);
  }
  .brand {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 2px 6px 20px;
  }
  .brand-text {
    display: flex;
    align-items: baseline;
    gap: 6px;
  }
  .brand-name {
    font-size: 16px;
    font-weight: 700;
    letter-spacing: -0.025em;
  }
  .brand-tag {
    font-family: var(--font-mono);
    font-size: 9.5px;
    font-weight: 600;
    letter-spacing: 0.08em;
    color: var(--color-text-accent, var(--accent));
    background: var(--accent-soft);
    padding: 1px 5px;
    border-radius: 5px;
  }
  ul {
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 3px;
  }
  .foot {
    margin-top: auto;
    display: flex;
    flex-direction: column;
    gap: 6px;
    padding-top: 12px;
    border-top: 1px solid var(--hairline);
  }
  .status-pill {
    --pill-tone: var(--success);
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 6px 10px;
    border-radius: 999px;
    background: color-mix(in srgb, var(--pill-tone) 10%, transparent);
    border: 1px solid color-mix(in srgb, var(--pill-tone) 24%, transparent);
    font-size: 12px;
    font-weight: 600;
    color: var(--text);
    margin-bottom: 2px;
  }
  .status-pill.accent {
    --pill-tone: var(--accent);
  }
  .status-pill.processing {
    --pill-tone: var(--processing);
  }
  .status-pill.failure {
    --pill-tone: var(--failure);
  }
  .status-dot {
    width: 7px;
    height: 7px;
    border-radius: 50%;
    flex: none;
    background: var(--pill-tone);
    box-shadow: 0 0 8px var(--pill-tone);
  }
  .item {
    position: relative;
    display: flex;
    align-items: center;
    gap: 10px;
    width: 100%;
    padding: 8px 11px;
    border: 1px solid transparent;
    border-radius: var(--radius-sm);
    background: none;
    color: var(--text-2);
    font-weight: 500;
    text-align: left;
    transition: background 0.14s ease, color 0.14s ease, border-color 0.14s ease;
  }
  .item:hover {
    color: var(--text);
    background: var(--overlay-1);
  }
  .item[aria-current='page'] {
    color: var(--text);
    font-weight: 600;
    background: var(--surface-elevated);
    border-color: var(--hairline);
    box-shadow: var(--shadow-low);
  }
  .item[aria-current='page']::before {
    content: '';
    position: absolute;
    left: 0;
    top: 7px;
    bottom: 7px;
    width: 3px;
    border-radius: 0 3px 3px 0;
    background: var(--accent);
  }
  .item[aria-current='page'] :global(svg) {
    color: var(--accent);
  }
  .item:focus-visible {
    outline-offset: -2px;
  }
  .dot {
    margin-left: auto;
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: var(--accent);
    box-shadow: 0 0 0 3px color-mix(in srgb, var(--accent) 20%, transparent);
  }
  .sr {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip-path: inset(50%);
    white-space: nowrap;
  }
  @media (max-width: 620px) {
    nav {
      padding: 16px 8px 12px;
    }
    .brand {
      justify-content: center;
      padding: 0 0 18px;
    }
    .status-pill {
      justify-content: center;
      padding: 7px;
    }
    .item {
      justify-content: center;
      padding: 9px 0;
    }
    .item[aria-current='page']::before {
      display: none;
    }
    .label {
      position: absolute;
      width: 1px;
      height: 1px;
      overflow: hidden;
      clip-path: inset(50%);
      white-space: nowrap;
    }
    .dot {
      position: absolute;
      top: 5px;
      right: 9px;
      margin: 0;
    }
    .version {
      display: none;
    }
  }
  .version {
    padding: 2px 11px 0;
    font-size: 11px;
    color: var(--text-2);
    opacity: 0.65;
    font-variant-numeric: tabular-nums;
  }
</style>
