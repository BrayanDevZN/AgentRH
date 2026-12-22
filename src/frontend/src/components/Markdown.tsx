import { Fragment, type ReactNode } from "react"
import { cn } from "cn"

/**
 * Markdown das respostas do assistente, sem dependência e sem HTML cru: tudo vira elemento React, então nada que a IA
 * escreva (nem o que veio de um arquivo) executa. Aceita títulos, **negrito**, *itálico*, ~~riscado~~, `código`, blocos
 * de código, listas (com recuo), citações, tabelas, linhas e links http(s) ou mailto.
 */

const INLINE =
  /(`+)([^`]+?)\1|\[([^\]]+)\]\(([^)\s]+)\)|\*\*(.+?)\*\*|__(.+?)__|~~(.+?)~~|\*([^\s*][^*]*?)\*|(?<![\w])_([^\s_][^_]*?)_(?![\w])|(https?:\/\/[^\s<]+[^\s<.,;:!?)\]'"])/g

const SAFE_URL = /^(https?:|mailto:)/i
const FENCE = /^\s*(```|~~~)\s*([\w+-]*)\s*$/
const HEADING = /^(#{1,6})\s+(.*?)\s*#*\s*$/
const RULE = /^\s*([-*_])(\s*\1){2,}\s*$/
const QUOTE = /^\s*>\s?(.*)$/
const LIST = /^(\s*)([-*+•]|\d+[.)])\s+(.*)$/
const TABLE_SEPARATOR = /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/

function Link({ href, children }: { href: string; children: ReactNode }) {
  if (!SAFE_URL.test(href)) return <>{children}</>
  return (
    <a href={href} target="_blank" rel="noreferrer noopener" className="underline underline-offset-2 hover:text-primary">
      {children}
    </a>
  )
}

function inline(text: string): ReactNode[] {
  const out: ReactNode[] = []
  let last = 0
  for (const m of text.matchAll(INLINE)) {
    const at = m.index ?? 0
    if (at > last) out.push(text.slice(last, at))
    const key = `i${at}`
    if (m[2] !== undefined) {
      out.push(
        <code key={key} className="rounded bg-muted px-1 py-0.5 font-mono text-[0.85em]">
          {m[2]}
        </code>,
      )
    } else if (m[3] !== undefined) {
      out.push(
        <Link key={key} href={m[4]}>
          {inline(m[3])}
        </Link>,
      )
    } else if (m[5] !== undefined || m[6] !== undefined) {
      out.push(<strong key={key}>{inline(m[5] ?? m[6])}</strong>)
    } else if (m[7] !== undefined) {
      out.push(<del key={key}>{inline(m[7])}</del>)
    } else if (m[8] !== undefined || m[9] !== undefined) {
      out.push(<em key={key}>{inline(m[8] ?? m[9])}</em>)
    } else if (m[10] !== undefined) {
      out.push(
        <Link key={key} href={m[10]}>
          {m[10]}
        </Link>,
      )
    }
    last = at + m[0].length
  }
  if (last < text.length) out.push(text.slice(last))
  return out
}

/** Linhas seguidas de um parágrafo: a quebra de linha da IA é respeitada. */
function lines(text: string[]): ReactNode[] {
  return text.map((line, i) => (
    <Fragment key={i}>
      {i > 0 && <br />}
      {inline(line)}
    </Fragment>
  ))
}

function cells(row: string): string[] {
  return row.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim())
}

const startsBlock = (line: string, next?: string): boolean =>
  FENCE.test(line) ||
  HEADING.test(line) ||
  RULE.test(line) ||
  QUOTE.test(line) ||
  LIST.test(line) ||
  (line.includes("|") && next !== undefined && TABLE_SEPARATOR.test(next) && next.includes("-"))

function blocks(source: string): ReactNode[] {
  const rows = source.replace(/\r\n?/g, "\n").split("\n")
  const out: ReactNode[] = []
  let i = 0
  while (i < rows.length) {
    const line = rows[i]
    const key = `b${i}`
    if (!line.trim()) {
      i++
      continue
    }

    const fence = FENCE.exec(line)
    if (fence) {
      const code: string[] = []
      i++
      while (i < rows.length && !rows[i].trim().startsWith(fence[1])) code.push(rows[i++])
      i++ // a cerca de fechamento (ou o fim do texto, se a resposta foi cortada)
      out.push(
        <pre key={key} className="overflow-x-auto rounded-lg bg-muted p-3 font-mono text-xs leading-relaxed">
          <code>{code.join("\n")}</code>
        </pre>,
      )
      continue
    }

    const heading = HEADING.exec(line)
    if (heading) {
      const level = heading[1].length
      out.push(
        <p key={key} className={cn("font-semibold", level <= 2 ? "text-base" : "text-sm")}>
          {inline(heading[2])}
        </p>,
      )
      i++
      continue
    }

    if (RULE.test(line)) {
      out.push(<hr key={key} className="border-border" />)
      i++
      continue
    }

    if (QUOTE.test(line)) {
      const quote: string[] = []
      while (i < rows.length && QUOTE.test(rows[i])) quote.push(rows[i++].replace(QUOTE, "$1"))
      out.push(
        <blockquote key={key} className="flex flex-col gap-2 border-l-2 pl-3 text-muted-foreground">
          {blocks(quote.join("\n"))}
        </blockquote>,
      )
      continue
    }

    if (LIST.test(line)) {
      const items: { depth: number; ordered: boolean; text: string }[] = []
      while (i < rows.length) {
        const item = LIST.exec(rows[i])
        if (item) {
          items.push({ depth: Math.min(3, Math.floor(item[1].replace(/\t/g, "  ").length / 2)), ordered: /\d/.test(item[2]), text: item[3] })
        } else if (rows[i].trim() && /^\s{2,}\S/.test(rows[i]) && items.length > 0) {
          items[items.length - 1].text += `\n${rows[i].trim()}` // continuação do item
        } else break
        i++
      }
      const ordered = items[0].ordered
      const List = ordered ? "ol" : "ul"
      out.push(
        <List key={key} className={cn("flex flex-col gap-1 pl-5 marker:text-muted-foreground", ordered ? "list-decimal" : "list-disc")}>
          {items.map((item, n) => (
            <li key={n} style={{ marginLeft: `${item.depth * 1.25}rem` }}>
              {lines(item.text.split("\n"))}
            </li>
          ))}
        </List>,
      )
      continue
    }

    if (startsBlock(line, rows[i + 1]) && line.includes("|")) {
      const head = cells(line)
      const body: string[][] = []
      i += 2
      while (i < rows.length && rows[i].includes("|") && rows[i].trim()) body.push(cells(rows[i++]))
      out.push(
        <div key={key} className="overflow-x-auto">
          <table className="w-full border-collapse text-left text-xs">
            <thead>
              <tr>
                {head.map((c, n) => (
                  <th key={n} className="border-b px-2 py-1.5 font-semibold">
                    {inline(c)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {body.map((row, r) => (
                <tr key={r} className="border-b last:border-0">
                  {row.map((c, n) => (
                    <td key={n} className="px-2 py-1.5 align-top">
                      {inline(c)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>,
      )
      continue
    }

    const paragraph: string[] = []
    while (i < rows.length && rows[i].trim() && (paragraph.length === 0 || !startsBlock(rows[i], rows[i + 1]))) {
      paragraph.push(rows[i++])
    }
    out.push(<p key={key}>{lines(paragraph)}</p>)
  }
  return out
}

export function Markdown({ text, className }: { text: string; className?: string }) {
  return <div className={cn("flex flex-col gap-2.5 text-sm leading-relaxed break-words", className)}>{blocks(text)}</div>
}
