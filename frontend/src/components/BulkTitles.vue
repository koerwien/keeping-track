<script setup>
// the hover popup under a bulk action: the titles it would act on.
// Shared by the node page's status row and the map header's copy of it
defineProps({
  titles: { type: Array, default: () => [] },
})
</script>

<template>
  <span v-if="titles.length" class="bulk-titles" role="tooltip">
    <span v-for="t in titles" :key="t" class="bulk-titles-title">{{ t }}</span>
  </span>
</template>
