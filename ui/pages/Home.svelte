<script>
  import { ui, isMac } from '../state.svelte.js';
  import Permissions from '../Permissions.svelte';
  import ErrorLine from '../ErrorLine.svelte';

  let now = $state(Date.now());
  let copiedFor = $state(null);
  let error = $state('');

  const recording = $derived(ui.phase === 'recording' || ui.phase === 'handsFree');
  const copied = $derived(copiedFor !== null && copiedFor === ui.transcript);

  // Ticks only while a Recording runs.
  $effect(() => {
    if (!recording) return;
    now = Date.now();
    const id = setInterval(() => (now = Date.now()), 250);
    return () => clearInterval(id);
  });

  const elapsed = $derived.by(() => {
    const seconds = Math.max(0, Math.floor((now - ui.recordingSince) / 1000));
    return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`;
  });

  // Local mode can't dictate until its model is on this PC.
  const needsModel = $derived(ui.app.mode === 'local' && !!ui.app.local && !ui.app.local.installed);

  // tone: ready | recording | processing | failure
  const hero = $derived.by(() => {
    if (!ui.app.hookOk && isMac()) {
      return {
        tone: 'failure',
        badge: 'Permission needed',
        title: 'Allow Input Monitoring',
        detail: "The Trigger Key isn't working yet. Turn on Remii in System Settings → Privacy & Security → Input Monitoring.",
      };
    }
    if (!ui.app.hookOk) {
      return {
        tone: 'failure',
        badge: 'Restart required',
        title: 'Remii needs a restart',
        detail: "The Trigger Key isn't working. Quit Remii from the tray and open it again.",
      };
    }
    if (needsModel && (ui.phase === 'idle' || ui.phase === 'error')) {
      return ui.app.local.downloading
        ? { tone: 'processing', badge: 'Downloading', title: 'Getting your speech model…', detail: 'You can dictate when it finishes.', action: 'Show progress' }
        : { tone: 'failure', badge: 'Setup needed', title: 'Download a speech model', detail: 'Remii needs one to turn your voice into text on this PC.', action: 'Choose a model' };
    }
    switch (ui.phase) {
      case 'recording':
        return { tone: 'recording', badge: 'Live', title: 'Listening…', timer: true, detail: 'Release to transcribe. Esc cancels.' };
      case 'handsFree':
        return { tone: 'recording', badge: 'Hands-free', title: 'Listening…', timer: true, hint: 'handsFree' };
      case 'processing':
        return { tone: 'processing', badge: 'Processing', title: 'Working on your Transcript…', detail: '' };
      case 'error':
        return { tone: 'failure', badge: 'Failed', title: 'Last dictation failed', detail: ui.phaseMessage };
      default:
        return { tone: 'ready', badge: 'Armed', title: 'Ready to dictate', hint: 'ready' };
    }
  });

  // Windows only: how Remii transcribes, and for Local which tier on which device.
  const transcription = $derived.by(() => {
    const local = ui.app.local;
    if (!local) return null;
    if (local.cloudUntilDownloaded) return { value: 'Cloud (downloading local)' };
    if (ui.app.mode !== 'local') return { value: 'Cloud' };
    const ready = local.engine === 'ready' && local.engineTier;
    const tier = local.tiers.find((t) => t.id === (ready ? local.engineTier : local.activeTier));
    const gpu = ready ? local.engineDevice !== 'cpu' : local.onGpu;
    const device = gpu ? 'GPU' : 'CPU';
    return {
      value: `Local · ${tier?.name ?? 'no model'} · ${device}`,
      title: tier ? `${tier.name} (${tier.modelName}) on ${gpu ? local.device : 'the CPU'}` : '',
    };
  });

  const glance = $derived([
    ...(transcription ? [{ label: 'Engine', ...transcription }] : []),
    { label: 'Delivery', value: ui.app.autoPaste ? 'Pastes automatically' : 'Copies to clipboard' },
    { label: 'Writing', value: ui.app.tone === 'informal' ? 'Informal' : 'Formal' },
  ]);

  const wordCount = $derived.by(() => {
    const t = ui.transcript?.trim();
    if (!t) return 0;
    return t.split(/\s+/).length;
  });

  const WAVE_HEIGHTS = [28, 48, 72, 42, 88, 60, 96, 52, 78, 38, 84, 56, 68, 34, 62, 44];

  async function copyTranscript() {
    if (!ui.transcript) return;
    try {
      await navigator.clipboard.writeText(ui.transcript);
      copiedFor = ui.transcript;
    } catch (e) {
      error = 'Could not copy to the clipboard.';
    }
  }
</script>

<section class="hero {hero.tone}" aria-live="polite">
  <div class="hero-top">
    <span class="state-badge">
      <span class="dot" aria-hidden="true"></span>
      <span>{hero.badge}</span>
    </span>
    {#if hero.timer}
      <span class="timer mono" aria-hidden="true">{elapsed}</span>
    {/if}
  </div>

  <div class="hero-main">
    <div class="hero-copy">
      <h1>{hero.title}</h1>
      {#if hero.hint === 'ready'}
        <p class="muted">Hold <kbd>{ui.app.trigger.label}</kbd>, speak, release. Double-tap for hands-free, <kbd>Esc</kbd> to cancel.</p>
      {:else if hero.hint === 'handsFree'}
        <p class="muted">Hands-free active. Press <kbd>{ui.app.trigger.label}</kbd> to transcribe, <kbd>Esc</kbd> to cancel.</p>
      {:else if hero.detail}
        <p class="muted">{hero.detail}</p>
      {/if}
      {#if hero.action}
        <button type="button" class="pill" onclick={() => (ui.page = 'dictation')}>{hero.action}</button>
      {/if}
    </div>

    <div class="waveform" aria-hidden="true">
      {#each WAVE_HEIGHTS as h, i (i)}
        <span class="bar" style="--h: {h}%; --d: {(i % 5) * 90}ms"></span>
      {/each}
    </div>
  </div>
</section>

<Permissions />

<dl class="bento">
  <button type="button" class="tile" onclick={() => (ui.page = 'dictation')} title="Configure Trigger Key">
    <dt>Trigger Key</dt>
    <dd><kbd>{ui.app.trigger.label}</kbd></dd>
  </button>
  {#each glance as item (item.label)}
    <button type="button" class="tile" onclick={() => (ui.page = 'dictation')} title={item.title || item.value}>
      <dt>{item.label}</dt>
      <dd>{item.value}</dd>
    </button>
  {/each}
</dl>

<section class="card transcript" aria-labelledby="transcript-title">
  <div class="head">
    <div class="head-left">
      <h2 id="transcript-title">Last Transcript</h2>
      {#if ui.transcript}
        <span class="count mono">{wordCount} {wordCount === 1 ? 'word' : 'words'}</span>
      {/if}
    </div>
    <button type="button" class="pill" onclick={copyTranscript} disabled={!ui.transcript}>
      {copied ? '✓ Copied' : 'Copy'}
    </button>
  </div>
  <div class="transcript-body">
    {#if ui.transcript}
      <p class="text">{ui.transcript}</p>
    {:else}
      <p class="muted empty">Nothing yet — hold <kbd>{ui.app.trigger.label}</kbd> and say something.</p>
    {/if}
  </div>
</section>

<ErrorLine message={error} />

<style>
  .hero {
    --tone: var(--success);
    position: relative;
    display: flex;
    flex-direction: column;
    gap: 14px;
    padding: 20px 22px;
    margin-bottom: 16px;
    border-radius: var(--radius);
    background:
      radial-gradient(100% 140% at 92% 15%, color-mix(in srgb, var(--tone) 15%, transparent), transparent 62%),
      var(--surface-elevated);
    border: 1px solid color-mix(in srgb, var(--tone) 26%, var(--hairline));
    box-shadow: var(--shadow-med), inset 0 1px 0 rgba(255, 255, 255, 0.05);
    overflow: hidden;
  }
  .hero.recording {
    --tone: var(--accent);
  }
  .hero.processing {
    --tone: var(--processing);
  }
  .hero.failure {
    --tone: var(--failure);
  }
  .hero-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
  }
  .state-badge {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    padding: 3px 10px;
    border-radius: 999px;
    background: color-mix(in srgb, var(--tone) 12%, transparent);
    border: 1px solid color-mix(in srgb, var(--tone) 28%, transparent);
    font-size: 11.5px;
    font-weight: 700;
    letter-spacing: 0.04em;
    text-transform: uppercase;
    color: var(--tone);
  }
  .dot {
    flex: none;
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: var(--tone);
    box-shadow: 0 0 8px var(--tone);
  }
  .recording .dot {
    animation: pulse 1s ease-in-out infinite;
  }
  .timer {
    font-size: 14px;
    font-weight: 600;
    color: var(--tone);
    background: color-mix(in srgb, var(--tone) 12%, var(--surface));
    padding: 2px 10px;
    border-radius: 999px;
    font-variant-numeric: tabular-nums;
  }
  .hero-main {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 20px;
  }
  .hero-copy {
    display: flex;
    flex-direction: column;
    gap: 6px;
    min-width: 0;
  }
  h1 {
    font-size: 24px;
    font-weight: 700;
    letter-spacing: -0.03em;
  }
  .waveform {
    flex: none;
    display: flex;
    align-items: center;
    gap: 3.5px;
    height: 44px;
    padding: 0 4px;
  }
  .bar {
    width: 3px;
    height: calc(var(--h) * 0.45);
    border-radius: 999px;
    background: color-mix(in srgb, var(--tone) 55%, var(--text-2));
    opacity: 0.45;
    transition: height 0.25s ease, opacity 0.25s ease, background 0.25s ease;
  }
  .recording .bar {
    height: var(--h);
    background: var(--tone);
    opacity: 0.95;
    animation: eq 0.65s ease-in-out var(--d) infinite alternate;
  }
  .processing .bar {
    height: calc(var(--h) * 0.65);
    background: var(--processing);
    opacity: 0.85;
    animation: eq 0.9s ease-in-out var(--d) infinite alternate;
  }
  .failure .bar {
    height: 18%;
    opacity: 0.35;
  }
  @keyframes eq {
    from {
      transform: scaleY(0.45);
    }
    to {
      transform: scaleY(1.08);
    }
  }
  @keyframes pulse {
    50% {
      opacity: 0.35;
    }
  }
  @media (max-width: 560px) {
    .waveform {
      display: none;
    }
  }
  .hero + :global(.permissions) {
    margin-bottom: 16px;
  }
  .bento {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(125px, 1fr));
    gap: 10px;
    margin: 0 0 16px;
  }
  .tile {
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: 6px;
    min-width: 0;
    padding: 13px 15px;
    text-align: left;
    background: var(--surface-elevated);
    border: 1px solid var(--hairline);
    border-radius: var(--radius-sm);
    box-shadow: var(--shadow-low), inset 0 1px 0 rgba(255, 255, 255, 0.03);
    transition: border-color 0.15s ease, transform 0.14s ease, background 0.15s ease;
  }
  .tile:hover {
    border-color: color-mix(in srgb, var(--accent) 40%, var(--hairline));
    background: color-mix(in srgb, var(--surface-elevated) 92%, var(--accent) 8%);
    transform: translateY(-1px);
  }
  dt {
    font-size: 10.5px;
    font-weight: 700;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: var(--text-2);
  }
  dd {
    margin: 0;
    width: 100%;
    font-size: 13.5px;
    font-weight: 600;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  dd kbd {
    font-size: 12px;
  }
  .transcript {
    display: flex;
    flex-direction: column;
    gap: 12px;
  }
  .head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
  }
  .head-left {
    display: flex;
    align-items: center;
    gap: 10px;
  }
  h2 {
    font-size: 14.5px;
    font-weight: 700;
    letter-spacing: -0.01em;
  }
  .count {
    font-size: 11.5px;
    color: var(--text-2);
    background: var(--surface);
    border: 1px solid var(--hairline);
    padding: 1px 8px;
    border-radius: 999px;
  }
  .transcript-body {
    background: var(--surface);
    border: 1px solid var(--hairline);
    border-radius: var(--radius-sm);
    padding: 13px 15px;
  }
  .text {
    white-space: pre-wrap;
    user-select: text;
    max-height: 150px;
    overflow-y: auto;
    line-height: 1.6;
  }
  .empty {
    font-size: 13.5px;
  }
  .transcript + :global(.error) {
    margin-top: 12px;
  }
</style>
