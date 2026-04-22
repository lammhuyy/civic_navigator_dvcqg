const REDACTION_ID = "civic-nav-redaction-container"
const REDACTION_STYLE_ID = "civic-nav-redaction-style"

const PERSONAL_FIELD_RE =
  /(cccd|cmnd|c(ă|a)n c(ư|u)(ơ|o)c|ch(ư|u)ng minh|h(ọ|o)\s*v(à|a)\s*t(ê|e)n|ho\s*ten|ng(à|a)y\s*sinh|date\s*of\s*birth|đ(ị|i)a\s*ch(ỉ|i)|dia\s*chi|s(ố|o)\s*đi(ệ|e)n\s*tho(ạ|a)i|so\s*dien\s*thoai|email|m(ã|a)\s*s(ố|o)\s*thu(ế|e)|ma\s*so\s*thue|h(ộ|o)\s*kh(ẩ|a)u|ho\s*khau|passport|h(ộ|o)\s*chi(ế|e)u)/i

function ensureStyle() {
  if (document.getElementById(REDACTION_STYLE_ID)) return
  const style = document.createElement("style")
  style.id = REDACTION_STYLE_ID
  style.textContent = `
#${REDACTION_ID} {
  position: fixed;
  top: 0;
  left: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
  z-index: 2147483647;
}

.civic-nav-redact {
  position: absolute;
  background: rgba(0, 0, 0, 0.92);
  border-radius: 4px;
  pointer-events: none;
}
`
  document.documentElement.appendChild(style)
}

function fieldMeta(el: Element): string {
  const anyEl = el as any
  const id = (anyEl.id ?? "").toString()
  const name = (anyEl.name ?? "").toString()
  const placeholder = (anyEl.placeholder ?? "").toString()
  const ariaLabel = (anyEl.getAttribute?.("aria-label") ?? "").toString()
  const type = (anyEl.getAttribute?.("type") ?? "").toString()
  const label = id ? (document.querySelector(`label[for="${CSS.escape(id)}"]`)?.textContent ?? "") : ""
  return `${id} ${name} ${placeholder} ${ariaLabel} ${type} ${label}`.toLowerCase()
}

function shouldRedact(el: Element): boolean {
  // Never read input values (privacy constraint). We only inspect attributes + labels.
  const meta = fieldMeta(el)
  return PERSONAL_FIELD_RE.test(meta)
}

export function clearRedaction(): void {
  document.getElementById(REDACTION_ID)?.remove()
}

export function prepareRedaction(): void {
  clearRedaction()
  ensureStyle()

  const fields = Array.from(document.querySelectorAll("input, textarea, select"))
  const targets = fields.filter((el) => shouldRedact(el))
  if (targets.length === 0) return

  const container = document.createElement("div")
  container.id = REDACTION_ID

  for (const el of targets) {
    const r = (el as HTMLElement).getBoundingClientRect()
    if (!r.width || !r.height) continue
    const box = document.createElement("div")
    box.className = "civic-nav-redact"
    box.style.left = `${r.x}px`
    box.style.top = `${r.y}px`
    box.style.width = `${r.width}px`
    box.style.height = `${r.height}px`
    container.appendChild(box)
  }

  document.body.appendChild(container)
}
