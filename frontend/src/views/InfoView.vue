<script setup>
// the info page: what the app is, and every hotkey — read-only, so its
// one event is the way back
const emit = defineEmits(['leave'])
</script>

<template>
  <div>
    <header class="top">
      <div class="actions">
        <button class="btn" title="back to where you came from" @click="emit('leave')">← back</button>
      </div>
      <span class="brand">info</span>
    </header>

    <h2 class="settings-title">what this is</h2>
    <p class="info-about">
      A simple home for your tasks and projects. Every note is a plain
      text file in a folder on your computer — sub-notes are just lines
      starting with “- ” inside a note's text, and a note can have a
      status such as todo, doing or done. View your notes as cards, or
      see them all at once in the tree map. And nothing is locked inside
      the app: the files stay yours, readable and editable in any text
      editor.
    </p>

    <h2 class="settings-title">everywhere</h2>
    <ul class="hotkeys">
      <li><kbd>esc</kbd><span>return from settings or info; on a node page, up to the parent</span></li>
      <li><kbd>v</kbd><span>flip classic | tree (home and tree); on a node page, show this node on the map</span></li>
      <li><kbd>F1</kbd><span>the same as v — the one key that keeps working while you type</span></li>
      <li><kbd>h</kbd><span>the classic home screen, from the map or a node page</span></li>
    </ul>

    <hr class="settings-sep" />

    <h2 class="settings-title">home</h2>
    <ul class="hotkeys">
      <li><kbd>↑</kbd> <kbd>↓</kbd> <kbd>←</kbd> <kbd>→</kbd><span>walk the cards; <kbd>⏎</kbd> opens the selected card</span></li>
      <li><kbd>⌫</kbd><span>the walked card's ✕ — a pinned card unpins, a root is deleted (with its confirm)</span></li>
      <li><kbd>+</kbd><span>name a new child of the walked card in a popup</span></li>
    </ul>

    <hr class="settings-sep" />

    <h2 class="settings-title">the node page</h2>
    <ul class="hotkeys">
      <li><kbd>p</kbd><span>pin or unpin the open note</span></li>
      <li><kbd>esc</kbd><span>up to the parent</span></li>
      <li><kbd>↓</kbd><span>open the family panel with the first child selected</span></li>
      <li><kbd>↑</kbd><span>up to the parent; inside the panel, walk upward and close it from the top row</span></li>
      <li><kbd>←</kbd> <kbd>→</kbd><span>walk the child cards</span></li>
      <li><kbd>s</kbd> <kbd>⇧s</kbd><span>rotate the selected child's status, like the chip's left / right click</span></li>
      <li><kbd>⌫</kbd><span>delete the selected child, like its ✕ — with no child selected, the displayed node (each with its confirm)</span></li>
      <li><kbd>+</kbd><span>name a new child of the selected child — or of the displayed node — in a popup</span></li>
      <li><kbd>⏎</kbd><span>open the selected child</span></li>
    </ul>

    <hr class="settings-sep" />

    <h2 class="settings-title">the tree map</h2>
    <ul class="hotkeys">
      <li><kbd>↑</kbd> <kbd>↓</kbd> <kbd>←</kbd> <kbd>→</kbd><span>walk the forest: parent, most x-aligned child, previous / next sibling (cyclic)</span></li>
      <li><kbd>⏎</kbd><span>select + expand the current card</span></li>
      <li><kbd>esc</kbd><span>collapse the open box — the selection stays; on a collapsed selection, clear it</span></li>
      <li><kbd>tab</kbd> <kbd>⇧tab</kbd><span>walk the pinned notes in map order, cyclic, always landing collapsed</span></li>
      <li><kbd>space</kbd><span>fit the selection's kin; again to fit the whole forest</span></li>
      <li><kbd>s</kbd> <kbd>⇧s</kbd><span>rotate the selected card's status, like the chip's left / right click</span></li>
      <li><kbd>⌫</kbd><span>delete the selected card, like its ✕ — the confirm says what goes</span></li>
      <li><kbd>+</kbd><span>expand the selected card and open its add-child input</span></li>
      <li><kbd>a</kbd><span>toggle hiding archived nodes</span></li>
    </ul>
    <p class="info-note">
      Typing always wins over navigation, and keys with Ctrl, ⌘ or Alt are
      never navigation.
    </p>
  </div>
</template>
