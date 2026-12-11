<template>
  <div class="answer-content" v-html="rendered"></div>
</template>

<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{ text: string }>()

// Lightweight line-by-line parser — no external deps, no XSS risk because
// we escape all user-supplied text before inserting it as HTML.
function escape(s: string): string {
  return s
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
}

// Inline formatting: **bold**, *italic*, `code`
function inlineFormat(s: string): string {
  return escape(s)
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .replace(/\*(.+?)\*/g, '<em>$1</em>')
    .replace(/`(.+?)`/g, '<code>$1</code>')
}

const rendered = computed(() => {
  const lines = props.text.split('\n')
  const out: string[] = []
  let inOl = false
  let inUl = false

  function closeList() {
    if (inOl) { out.push('</ol>'); inOl = false }
    if (inUl) { out.push('</ul>'); inUl = false }
  }

  function renderTable(block: string[]) {
    const rows = block
      .map((line) => line.trim())
      .filter((line) => line.startsWith('|'))
      .map((line) => line.replace(/^\|/, '').replace(/\|$/, '').split('|').map((cell) => cell.trim()))
      .filter((cells) => !cells.every((cell) => /^:?-{3,}:?$/.test(cell)))
    if (!rows.length) return
    const [head, ...body] = rows
    out.push('<div class="table-wrap"><table><thead><tr>')
    head.forEach((cell) => out.push(`<th>${inlineFormat(cell)}</th>`))
    out.push('</tr></thead><tbody>')
    body.forEach((row) => {
      out.push('<tr>')
      row.forEach((cell) => out.push(`<td>${inlineFormat(cell)}</td>`))
      out.push('</tr>')
    })
    out.push('</tbody></table></div>')
  }

  let index = 0
  while (index < lines.length) {
    const line = lines[index].trimEnd()

    if (line.trim().startsWith('|')) {
      closeList()
      const tableLines: string[] = []
      while (index < lines.length && lines[index].trim().startsWith('|')) {
        tableLines.push(lines[index])
        index += 1
      }
      renderTable(tableLines)
      continue
    }

    if (line.startsWith('## ')) {
      closeList()
      out.push(`<h2>${inlineFormat(line.slice(3))}</h2>`)
    } else if (line.startsWith('### ')) {
      closeList()
      out.push(`<h3>${inlineFormat(line.slice(4))}</h3>`)
    } else if (line.startsWith('#### ')) {
      closeList()
      out.push(`<h4>${inlineFormat(line.slice(5))}</h4>`)
    } else if (/^\d+\.\s/.test(line)) {
      if (inUl) { out.push('</ul>'); inUl = false }
      if (!inOl) { out.push('<ol>'); inOl = true }
      out.push(`<li>${inlineFormat(line.replace(/^\d+\.\s/, ''))}</li>`)
    } else if (/^[-*]\s/.test(line)) {
      if (inOl) { out.push('</ol>'); inOl = false }
      if (!inUl) { out.push('<ul>'); inUl = true }
      out.push(`<li>${inlineFormat(line.slice(2))}</li>`)
    } else if (line === '') {
      closeList()
      // Markdown block elements already carry spacing; avoid converting every
      // blank line into an extra visual gap.
    } else {
      closeList()
      out.push(`<p>${inlineFormat(line)}</p>`)
    }
    index += 1
  }

  closeList()
  return out.join('')
})
</script>

<style scoped>
.answer-content {
  font-size: 14.5px;
  line-height: 1.68;
  color: var(--text-main);
  word-break: break-word;
}

.answer-content :deep(h2) {
  margin: 16px 0 7px;
  font-size: 17px;
  font-weight: 700;
  color: var(--text-main);
  padding-bottom: 4px;
  border-bottom: 1px solid var(--border);
}

.answer-content :deep(h3) {
  margin: 12px 0 5px;
  font-size: 15px;
  font-weight: 700;
  color: var(--text-main);
}

.answer-content :deep(h4) {
  margin: 10px 0 4px;
  font-size: 13.5px;
  font-weight: 700;
  color: var(--text-sub);
}

.answer-content :deep(p) {
  margin: 4px 0;
}

.answer-content :deep(ol),
.answer-content :deep(ul) {
  margin: 4px 0 8px 20px;
  padding: 0;
}

.answer-content :deep(li) {
  margin: 2px 0;
  line-height: 1.55;
}

.answer-content :deep(strong) {
  font-weight: 700;
  color: var(--text-main);
}

.answer-content :deep(em) {
  font-style: italic;
  color: var(--text-sub);
}

.answer-content :deep(code) {
  font-family: 'SF Mono', 'Fira Code', monospace;
  font-size: 13px;
  background: var(--border-soft);
  padding: 1px 5px;
  border-radius: 4px;
  color: var(--primary);
}

.answer-content :deep(.table-wrap) {
  overflow-x: auto;
  margin: 8px 0 10px;
  border: 1px solid var(--border-strong);
  border-radius: 12px;
  background: var(--card-bg);
  box-shadow: var(--shadow-card);
}

.answer-content :deep(table) {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}

.answer-content :deep(th),
.answer-content :deep(td) {
  padding: 7px 9px;
  border-bottom: 1px solid var(--border-strong);
  text-align: left;
  vertical-align: top;
  line-height: 1.5;
}

.answer-content :deep(th) {
  background: var(--info-panel-bg);
  color: var(--text-main);
  font-weight: 700;
}

.answer-content :deep(td) {
  color: var(--text-sub);
}
</style>
