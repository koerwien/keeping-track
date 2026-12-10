<script setup>
// the settings page: the forest's location, every folder ever chosen,
// and the view preferences
import InfoTip from '../InfoTip.vue'
import SyncSettings from '../components/SyncSettings.vue'

defineProps({
  nodesDir: { type: String, required: true },
  forests: { type: Array, required: true },
  hideArchived: { type: Boolean, default: false },
  captureTodo: { type: Boolean, default: false },
  verboseMerge: { type: Boolean, default: false },
  childPanelAlwaysOpen: { type: Boolean, default: false },
  pinDraggedNodes: { type: Boolean, default: false },
  followLayout: { type: Boolean, default: true },
  mapTexture: { type: String, default: 'paper' },
  syncStatus: { type: Object, default: null },
  syncBusy: { type: Boolean, default: false },
  syncMessage: { type: String, default: '' },
  syncRemote: { type: String, default: '' },
  syncRemoteDirty: { type: Boolean, default: false },
  syncAuthRequired: { type: Object, default: null },
  autoSync: { type: Boolean, default: true },
})
const emit = defineEmits([
  'leave',
  'browse',
  'switch-forest',
  'remove-forest',
  'open-dir',
  'toggle-hide-archived',
  'toggle-capture-todo',
  'toggle-verbose-merge',
  'toggle-child-panel-always-open',
  'toggle-pin-dragged-nodes',
  'toggle-follow-layout',
  'set-map-texture',
  'update:sync-remote',
  'save-sync-remote',
  'reset-sync-remote',
  'sync-now',
  'save-sync-credential',
  'reset-notes',
  'toggle-auto-sync',
])
</script>

<template>
  <div>
    <header class="top">
      <div class="actions">
        <button class="btn" title="back to the forest" @click="emit('leave')">← back</button>
      </div>
      <span class="brand">settings</span>
    </header>
    <h2 class="settings-title">
      nodes folder
      <InfoTip>
        Every folder you have ever chosen, each remembering its own last
        position — pick one to switch. <b>choose</b> walks the real
        filesystem for anything new.
      </InfoTip>
    </h2>
    <div class="nodes-dir">
      <span class="path-text" :title="nodesDir">{{ nodesDir }}</span>
      <button class="btn" title="walk the filesystem and choose a folder" @click="emit('browse')">
        choose
      </button>
    </div>
    <ul v-if="forests.length" class="forest-list">
      <li v-for="f in forests" :key="f.nodes_dir">
        <div class="forest-row" :class="{ current: f.nodes_dir === nodesDir }">
          <button
            class="forest-go"
            :title="f.last_position ? `resume at ${f.last_position}` : 'no position saved'"
            @click="emit('switch-forest', f.nodes_dir)"
          >
            <span class="forest-path">{{ f.nodes_dir }}</span>
            <span v-if="f.last_position" class="forest-pos">{{ f.last_position }}</span>
            <span v-else-if="f.nodes_dir === nodesDir" class="forest-pos">in use</span>
          </button>
          <button
            class="row-open"
            title="open this folder in the file manager"
            @click="emit('open-dir', f.nodes_dir)"
          >
            📂
          </button>
          <button
            class="row-del"
            title="forget this folder — your files stay untouched"
            @click="emit('remove-forest', f.nodes_dir)"
          >
            ✕
          </button>
        </div>
      </li>
    </ul>

    <hr class="settings-sep" />

    <div class="setting-row">
      <span class="setting-text">
        Hide archived children
        <InfoTip>
          A view of the current forest: hidden children stay in their
          files, and <b>delete archived</b> on a node page still reaches
          them.
        </InfoTip>
      </span>
      <button
        class="switch"
        :class="{ active: hideArchived }"
        role="switch"
        :aria-checked="hideArchived"
        :title="hideArchived ? 'show archived children again' : 'hide archived children from the bullets and the cards'"
        @click="emit('toggle-hide-archived')"
      >
        <span class="knob"></span>
      </button>
    </div>
    <hr class="settings-sep" />

    <div class="setting-row">
      <span class="setting-text">
        New children are todo
        <InfoTip>
          The capture keys follow this: ⏎ creates the default child,
          ⇧⏎ the other kind. New roots always start without a status.
        </InfoTip>
      </span>
      <button
        class="switch"
        :class="{ active: captureTodo }"
        role="switch"
        :aria-checked="captureTodo"
        :title="captureTodo ? 'capturing creates a todo child — ⇧⏎ for an unwritten note' : 'capturing creates an unwritten child — ⇧⏎ for a todo'"
        @click="emit('toggle-capture-todo')"
      >
        <span class="knob"></span>
      </button>
    </div>
    <hr class="settings-sep" />

    <div class="setting-row">
      <span class="setting-text">
        Merges leave a labeled block
        <InfoTip>
          Merging a node into its parent leaves the prose as its own
          block: the node's name, a --- separator, then the prose — set
          off by blank lines. Off, the prose just joins the parent's.
        </InfoTip>
      </span>
      <button
        class="switch"
        :class="{ active: verboseMerge }"
        role="switch"
        :aria-checked="verboseMerge"
        title="merging leaves the prose as a labeled block — name, --- separator, prose"
        @click="emit('toggle-verbose-merge')"
      >
        <span class="knob"></span>
      </button>
    </div>
    <hr class="settings-sep" />

    <div class="setting-row">
      <span class="setting-text">
        Child panel always open
        <InfoTip>
          On a node page the subnodes stay visible instead of collapsing
          when the mouse leaves — and ↑ goes straight to the parent.
        </InfoTip>
      </span>
      <button
        class="switch"
        :class="{ active: childPanelAlwaysOpen }"
        role="switch"
        :aria-checked="childPanelAlwaysOpen"
        :title="childPanelAlwaysOpen ? 'the child panel stays open — use ↑ to go up' : 'the child panel opens on hover and closes when the mouse leaves'"
        @click="emit('toggle-child-panel-always-open')"
      >
        <span class="knob"></span>
      </button>
    </div>
    <hr class="settings-sep" />

    <div class="setting-row">
      <span class="setting-text">
        Dragged cards stay pinned
        <InfoTip>
          On the tree map, a card you drag keeps its new spot instead of
          drifting back toward its tree; the spot is saved for this
          forest. Off, the forces reclaim it when you let go; what was
          saved while it was on returns when it's on again.
        </InfoTip>
      </span>
      <button
        class="switch"
        :class="{ active: pinDraggedNodes }"
        role="switch"
        :aria-checked="pinDraggedNodes"
        :title="pinDraggedNodes ? 'a dropped card stays where you put it' : 'a dropped card rejoins the force layout'"
        @click="emit('toggle-pin-dragged-nodes')"
      >
        <span class="knob"></span>
      </button>
    </div>
    <hr class="settings-sep" />

    <div class="setting-row">
      <span class="setting-text">
        Camera follows keyboard navigation
        <InfoTip>
          On the tree map, walking with the arrows or Tab makes the camera
          follow the settling layout and land fitted on the selected
          node's neighbourhood — in kin-only mode and at the bubble stop
          alike. Off, the camera only nudges a walked-off target back into
          view.
        </InfoTip>
      </span>
      <button
        class="switch"
        :class="{ active: followLayout }"
        role="switch"
        :aria-checked="followLayout"
        :title="followLayout ? 'the camera follows the settling layout when you walk' : 'the camera only nudges a walked-off target back into view'"
        @click="emit('toggle-follow-layout')"
      >
        <span class="knob"></span>
      </button>
    </div>
    <hr class="settings-sep" />

    <div class="setting-row">
      <span class="setting-text">
        Map texture
        <InfoTip>
          The material under the tree map's forest: a photographic paper
          scan multiplied over the canvas, so the canvas tint shines
          through the paper's whites. None leaves the plain canvas.
        </InfoTip>
      </span>
      <div class="segmented" role="radiogroup" aria-label="map texture">
        <button
          v-for="t in ['none', 'paper', 'kraft']"
          :key="t"
          class="seg"
          :class="{ active: mapTexture === t }"
          :aria-pressed="mapTexture === t"
          @click="emit('set-map-texture', t)"
        >
          {{ t }}
        </button>
      </div>
    </div>

    <SyncSettings
      :status="syncStatus"
      :busy="syncBusy"
      :message="syncMessage"
      :remote="syncRemote"
      :remote-dirty="syncRemoteDirty"
      :auth-required="syncAuthRequired"
      :auto-sync="autoSync"
      @update:remote="emit('update:sync-remote', $event)"
      @save-remote="emit('save-sync-remote')"
      @reset-remote="emit('reset-sync-remote')"
      @sync-now="emit('sync-now')"
      @save-credential="(username, password) => emit('save-sync-credential', username, password)"
      @reset-notes="emit('reset-notes')"
      @toggle-auto-sync="emit('toggle-auto-sync')"
    />

    <div class="setting-row">
      <span class="setting-text">
        The notes as one zip
        <InfoTip>
          Every note in the current forest, orphans included — the
          browser downloads it, ready to archive or to attach to an
          email.
        </InfoTip>
      </span>
      <a
        class="btn"
        href="/api/zip"
        download
        title="every note in this forest as one zip — a backup copy, or a corpus to share"
      >⤓ zip</a>
    </div>
  </div>
</template>
