<script lang="ts">
  import { prefersReducedMotion, watchVisible } from "#lib/visible.js";
  // A real run of the CLI on model 0.0.1 (Pisco 2007). Rerun the commands and
  // paste the output here when the model or the table layout changes.
  import transcript from "./cli-run.txt?raw";

  type Line = { command: boolean; text: string };

  const lines: Line[] = transcript
    .trimEnd()
    .split("\n")
    .map((text) => (text.startsWith("$ ") ? { command: true, text: text.slice(2) } : { command: false, text }));
  const commands = lines.filter((line) => line.command).map((line) => line.text);

  let shown = $state(0);
  let typed = $state(0);
  let copied = $state(false);
  let screen: HTMLDivElement;
  let timer: ReturnType<typeof setTimeout> | undefined;

  /** One beat of the session: a typed character, or a finished line. */
  function tick() {
    const line = lines[shown];
    if (!line) return;
    if (line.command && typed < line.text.length) {
      typed++;
      const pause = typed === line.text.length ? 380 : line.text.length > 60 ? 14 : 28;
      timer = setTimeout(tick, pause);
      return;
    }
    shown++;
    typed = 0;
    timer = setTimeout(tick, 18);
  }

  /** Plays the session: each command typed, then its output a line at a time. */
  function play() {
    clearTimeout(timer);
    shown = 0;
    typed = 0;
    timer = setTimeout(tick, 26);
  }

  function showAll() {
    clearTimeout(timer);
    shown = lines.length;
  }

  async function copy() {
    await navigator.clipboard.writeText(commands.join("\n"));
    copied = true;
    setTimeout(() => (copied = false), 1500);
  }

  // Box-drawing characters are the table's frame; they recede behind the values.
  const segments = (text: string) => text.split(/([─-╿]+)/u);

  $effect(() => {
    if (prefersReducedMotion()) {
      showAll();
      return;
    }
    const stop = watchVisible(
      screen,
      (visible) => {
        if (!visible) return;
        stop();
        play();
      },
      0.2,
    );
    return () => {
      stop();
      clearTimeout(timer);
    };
  });
</script>

{#snippet row(line: Line)}
  {#if line.command}
    <p class="command"><span class="prompt" aria-hidden="true">$</span> {line.text}</p>
  {:else}
    <p class="output">
      {#each segments(line.text) as part, part_index (part_index)}
        <span class:rule={part_index % 2 === 1}>{part}</span>
      {/each}
    </p>
  {/if}
{/snippet}

<figure class="terminal">
  <figcaption class="bar">
    <span class="lights" aria-hidden="true"><i></i><i></i><i></i></span>
    <span class="t-mono-xs title">~/tsunami</span>
    <span class="actions">
      <button type="button" class="t-label-xs action" onclick={play}>Repetir</button>
      <button type="button" class="t-label-xs action" onclick={copy}>
        {copied ? "Copiado ✓" : "Copiar"}
      </button>
    </span>
  </figcaption>
  <div class="screen t-mono-xs" bind:this={screen}>
    <!-- The whole run, unseen, holds the screen at its final size: nothing
         scrolls inside and the page below never moves while it plays. -->
    <div class="layer ghost" aria-hidden="true">
      {#each lines as line, index (index)}
        {@render row(line)}
      {/each}
    </div>
    <div class="layer" aria-label="Una corrida del cálculo en la terminal">
      {#each lines.slice(0, shown) as line, index (index)}
        {@render row(line)}
      {/each}
      {#if shown < lines.length && lines[shown].command}
        <p class="command">
          <span class="prompt" aria-hidden="true">$</span>
          {lines[shown].text.slice(0, typed)}<span class="caret" aria-hidden="true"></span>
        </p>
      {/if}
    </div>
  </div>
</figure>

<style>
  .terminal {
    overflow: hidden;
    width: 100%;
    max-width: 800px;
    border-radius: 16px;
    background: var(--surface);
    box-shadow: var(--float-shadow);
    text-align: left;
  }

  .bar {
    display: grid;
    grid-template-columns: 1fr auto 1fr;
    align-items: center;
    gap: 12px;
    padding: 8px 8px 8px 16px;
    border-bottom: 1px solid var(--border-faint);
    background: var(--ink-alpha-2);
  }

  .lights {
    display: flex;
    gap: 6px;
  }

  .lights i {
    width: 10px;
    height: 10px;
    border-radius: 50%;
    background: var(--ink-alpha-7);
  }

  .title {
    color: var(--ink-alpha-64);
  }

  .actions {
    display: flex;
    justify-self: end;
    gap: 6px;
  }

  .action {
    min-height: 32px;
    padding: 0 10px;
    border: 1px solid var(--border-faint);
    border-radius: 8px;
    transition:
      border-color 0.15s,
      transform 0.15s var(--ease-disclosure);
  }

  .action:hover {
    border-color: var(--ink-alpha-48);
  }

  .action:active {
    transform: scale(0.96);
  }

  /* On a phone the widest table rows still run past the edge; they pan
     sideways under a fade instead of showing a scrollbar. */
  .screen {
    display: grid;
    overflow: auto hidden;
    padding: 20px;
    line-height: 16px;
    scrollbar-width: none;
    mask-image: linear-gradient(to left, transparent, black 24px);
  }

  .screen::-webkit-scrollbar {
    display: none;
  }

  .layer {
    grid-area: 1 / 1;
  }

  .ghost {
    visibility: hidden;
  }

  @media (min-width: 768px) {
    .screen {
      mask-image: none;
    }
  }

  .screen p {
    white-space: pre;
  }

  .command {
    margin-top: 8px;
    white-space: pre-wrap !important;
    overflow-wrap: anywhere;
  }

  .command:first-child {
    margin-top: 0;
  }

  .prompt {
    color: var(--tide-ink);
    user-select: none;
  }

  .output {
    color: var(--ink-alpha-64);
  }

  .rule {
    color: var(--ink-alpha-48);
  }

  .caret {
    display: inline-block;
    width: 7px;
    height: 14px;
    margin-left: 1px;
    background: var(--tide-100);
    vertical-align: -2px;
    animation: blink 1s steps(1) infinite;
  }

  @keyframes blink {
    50% {
      opacity: 0;
    }
  }
</style>
