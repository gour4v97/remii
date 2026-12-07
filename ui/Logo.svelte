<script>
  // Acoustic studio mark: 4 asymmetric signal bars inside a subtle squircle frame.
  let { size = 24 } = $props();
</script>

<svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true" focusable="false">
  <rect x="1" y="1" width="30" height="30" rx="9" fill="color-mix(in srgb, var(--accent) 14%, var(--surface-elevated, #22252b))" stroke="color-mix(in srgb, var(--accent) 36%, transparent)" stroke-width="1.2" />
  <g fill="var(--accent)">
    <rect x="7.5" y="13" width="3" height="9" rx="1.5" opacity="0.72" />
    <rect x="12.5" y="8" width="3" height="16" rx="1.5" />
    <rect x="17.5" y="10.5" width="3" height="12.5" rx="1.5" opacity="0.9" />
    <rect x="22.5" y="14.5" width="3" height="6.5" rx="1.5" opacity="0.65" />
  </g>
</svg>

<style>
  svg {
    flex: none;
  }
</style>
