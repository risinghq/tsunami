<!-- The landing sets sections apart with an empty stretch, ruled across the
     whole window. Work pages keep their sections close. -->
<div class="spacer" aria-hidden="true"></div>

<style>
  .spacer {
    position: relative;
    height: 128px;
  }

  .spacer::before,
  .spacer::after {
    position: absolute;
    left: calc(50% - 50vw);
    width: 100vw;
    height: 1px;
    background: var(--border-faint);
    content: "";
  }

  .spacer::before {
    top: -1px;
  }

  .spacer::after {
    bottom: 0;
  }

  @media (min-width: 996px) {
    .spacer {
      height: 200px;
    }
  }
</style>
