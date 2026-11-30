<script setup>
// one info icon: the longer explanation hides behind it — hover or
// focus reveals a small panel; the slot keeps the formatting
</script>

<template>
  <span class="info" tabindex="0">
    <svg class="info-icon" viewBox="0 0 16 16" width="13" height="13" aria-hidden="true">
      <circle cx="8" cy="8" r="6.4" fill="none" stroke="currentColor" stroke-width="1.4" />
      <circle cx="8" cy="4.9" r="0.95" fill="currentColor" />
      <path d="M8 7.1 V11.1" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
    </svg>
    <span class="tip-wrap"><span class="tip"><slot /></span></span>
  </span>
</template>
