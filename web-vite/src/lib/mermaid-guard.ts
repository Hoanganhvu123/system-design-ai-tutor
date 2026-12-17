/**
 * Deterministic Mermaid syntax guard, auto-repair, and structured fallback parser.
 *
 * Eliminates common LLM-generated Mermaid syntax crashes (unquoted parentheses,
 * colons, slashes, smart quotes, markdown formatting inside labels, missing
 * headers) so diagrams render reliably instead of showing a red error banner.
 */

export interface MermaidSanitizeResult {
  chart: string;
  repaired: boolean;
  fixes: string[];
}

export interface MermaidFallbackNode {
  id: string;
  label: string;
}

export interface MermaidFallbackEdge {
  from: string;
  to: string;
  label?: string;
}

export interface MermaidFallbackSummary {
  diagramType: string;
  nodes: MermaidFallbackNode[];
  edges: MermaidFallbackEdge[];
}

const VALID_HEADER_RE =
  /^\s*(?:flowchart|graph|sequenceDiagram|classDiagram|stateDiagram(?:-v2)?|erDiagram|journey|gantt|pie|quadrantChart|requirementDiagram|gitGraph|mindmap|timeline|sankey-beta|xychart-beta|block-beta|C4Context|C4Container|C4Component|C4Dynamic|C4Deployment)\b/i;

const SPECIAL_LABEL_CHARS_RE = /[():,;\/\\@#&<>%+\-=|]/;

function cleanLabelInner(raw: string): string {
  return raw
    .replace(/\*\*([^*]+)\*\*/g, "$1")
    .replace(/`([^`]+)`/g, "$1")
    .replace(/<br\s*\/?>/gi, "<br/>")
    .replace(/"/g, "'")
    .trim();
}

function isAlreadyQuoted(text: string): boolean {
  const t = text.trim();
  return t.length >= 2 && t.startsWith('"') && t.endsWith('"') && !t.slice(1, -1).includes('"');
}

/**
 * Quote round node labels `Id(Label (Nested): x)` using balanced parenthesis
 * scanning so nested `(...)` inside a round label never truncates early or
 * leaves a stray closing parenthesis.
 */
function quoteBalancedRoundLabels(line: string, fixes: Set<string>): string {
  let out = "";
  let i = 0;
  const n = line.length;

  while (i < n) {
    // Skip quoted strings so we never touch inside "..."
    if (line[i] === '"') {
      const endQ = line.indexOf('"', i + 1);
      if (endQ === -1) {
        out += line.slice(i);
        break;
      }
      out += line.slice(i, endQ + 1);
      i = endQ + 1;
      continue;
    }

    // Look for an identifier immediately followed by a single `(` (not `((`, `([`, `("`)
    const rest = line.slice(i);
    const idMatch = rest.match(/^([A-Za-z_][A-Za-z0-9_-]*)\(/);
    const prevChar = i > 0 ? line[i - 1] : " ";
    if (
      idMatch &&
      !/[A-Za-z0-9_.\-\[\(]/.test(prevChar) &&
      rest[idMatch[0].length] !== "(" &&
      rest[idMatch[0].length] !== "["
    ) {
      const id = idMatch[1];
      const openIdx = i + id.length;
      let depth = 0;
      let closeIdx = -1;
      let inQuotes = false;
      for (let j = openIdx; j < n; j++) {
        const ch = line[j];
        if (ch === '"') {
          inQuotes = !inQuotes;
          continue;
        }
        if (inQuotes) continue;
        if (ch === "(") depth++;
        else if (ch === ")") {
          depth--;
          if (depth === 0) {
            closeIdx = j;
            break;
          }
        }
      }
      if (closeIdx !== -1) {
        const inner = line.slice(openIdx + 1, closeIdx);
        const trimmed = inner.trim();
        if (
          trimmed &&
          !isAlreadyQuoted(trimmed) &&
          (SPECIAL_LABEL_CHARS_RE.test(trimmed) || trimmed.includes("**") || trimmed.includes("`"))
        ) {
          fixes.add("quoted_round_label");
          out += `${id}("${cleanLabelInner(trimmed)}")`;
        } else {
          out += line.slice(i, closeIdx + 1);
        }
        i = closeIdx + 1;
        continue;
      }
    }

    out += line[i];
    i++;
  }

  return out;
}

function sanitizeFlowchartLine(line: string, fixes: Set<string>): string {
  const trimmed = line.trim();
  if (
    !trimmed ||
    trimmed.startsWith("%%") ||
    /^(?:classDef|class|style|linkStyle|click|direction|end)\b/i.test(trimmed)
  ) {
    return line;
  }

  let out = line;

  // Fix subgraph titles with unquoted special chars:
  // - `subgraph Cache Layer (L1/L2)` -> `subgraph Cache_Layer_L1_L2["Cache Layer (L1/L2)"]`
  // - `subgraph cache[Cache Layer (L1/L2)]` -> falls through to rect label quoting below
  const subMatch = out.match(/^(\s*subgraph\s+)(.+)$/i);
  if (subMatch) {
    const [, prefix, rest] = subMatch;
    const trimmedRest = rest.trim();
    if (
      !trimmedRest.includes("[") &&
      !trimmedRest.startsWith('"') &&
      SPECIAL_LABEL_CHARS_RE.test(trimmedRest)
    ) {
      const safeId =
        trimmedRest
          .replace(/[^A-Za-z0-9_]+/g, "_")
          .replace(/^_+|_+$/g, "")
          .slice(0, 28) || "group";
      const safeTitle = cleanLabelInner(trimmedRest);
      fixes.add("quoted_subgraph_title");
      return `${prefix}${safeId}["${safeTitle}"]`;
    }
    if (!trimmedRest.includes("[")) {
      return out;
    }
  }

  // Quote edge labels anchored to an edge operator ONLY (never match `|` inside node labels):
  // e.g. -->|Miss: 10% (DB)|, ==>|Retry (3x)|, -.->|Async: Kafka|
  out = out.replace(
    /(-->|==>|-\.->|---|<-->|o--o|x--x|--o|--x|\.-+->)\s*\|([^|\n]+)\|/g,
    (full, arrow: string, inner: string) => {
      const t = inner.trim();
      if (!t || isAlreadyQuoted(t)) return full;
      if (SPECIAL_LABEL_CHARS_RE.test(t) || t.includes("**") || t.includes("`")) {
        fixes.add("quoted_edge_label");
        return `${arrow}|"${cleanLabelInner(t)}"|`;
      }
      return full;
    },
  );

  // Quote cylinder node labels: DB[(PostgreSQL (Primary): 5432)]
  out = out.replace(
    /(\b[A-Za-z_][A-Za-z0-9_-]*)\[\(([^\n]+?)\)\]/g,
    (full, id: string, inner: string) => {
      const t = inner.trim();
      if (!t || isAlreadyQuoted(t)) return full;
      if (SPECIAL_LABEL_CHARS_RE.test(t) || t.includes("**") || t.includes("`")) {
        fixes.add("quoted_cylinder_label");
        return `${id}[("${cleanLabelInner(t)}")]`;
      }
      return full;
    },
  );

  // Quote subroutine node labels: Sub[[Async Worker (v2): Retry]]
  out = out.replace(
    /(\b[A-Za-z_][A-Za-z0-9_-]*)\[\[([^\]\n]+)\]\]/g,
    (full, id: string, inner: string) => {
      const t = inner.trim();
      if (!t || isAlreadyQuoted(t)) return full;
      if (SPECIAL_LABEL_CHARS_RE.test(t) || t.includes("**") || t.includes("`")) {
        fixes.add("quoted_subroutine_label");
        return `${id}[["${cleanLabelInner(t)}"]]`;
      }
      return full;
    },
  );

  // Quote single-bracket node labels: NodeId[Cache (Redis: 10k QPS)]
  // Avoid matching double-bracket shapes like [[subroutine]], [(db)], [/io/]
  out = out.replace(
    /(\b[A-Za-z_][A-Za-z0-9_-]*)\[(?![\[(\/\\])([^\]\n]+)\]/g,
    (full, id: string, inner: string) => {
      const t = inner.trim();
      if (!t || isAlreadyQuoted(t)) return full;
      if (SPECIAL_LABEL_CHARS_RE.test(t) || t.includes("**") || t.includes("`")) {
        fixes.add("quoted_rect_label");
        return `${id}["${cleanLabelInner(t)}"]`;
      }
      return full;
    },
  );

  // Quote diamond decision labels: Dec{p99 > 200ms (alert)?}
  out = out.replace(
    /(\b[A-Za-z_][A-Za-z0-9_-]*)\{(?!\{)([^\}\n]+)\}/g,
    (full, id: string, inner: string) => {
      const t = inner.trim();
      if (!t || isAlreadyQuoted(t)) return full;
      if (SPECIAL_LABEL_CHARS_RE.test(t) || t.includes("**") || t.includes("`")) {
        fixes.add("quoted_decision_label");
        return `${id}{"${cleanLabelInner(t)}"}`;
      }
      return full;
    },
  );

  // Quote round labels with balanced parenthesis matching: Node(Cache (Redis): 10k)
  out = quoteBalancedRoundLabels(out, fixes);

  return out;
}

export function sanitizeMermaidChart(raw: string): MermaidSanitizeResult {
  const fixes = new Set<string>();
  let text = (raw || "").replace(/\r\n/g, "\n").trim();

  // Unwrap accidental nested ```mermaid fence
  const nestedFence = text.match(/^```(?:mermaid)?\s*\n([\s\S]*?)\n```$/i);
  if (nestedFence) {
    text = nestedFence[1].trim();
    fixes.add("unwrapped_nested_fence");
  }

  // Normalize smart quotes and unicode arrows
  const normalizedPunct = text
    .replace(/[“”]/g, '"')
    .replace(/[‘’]/g, "'")
    .replace(/[—–]+>/g, "-->")
    .replace(/→/g, "-->")
    .replace(/⇒/g, "==>");
  if (normalizedPunct !== text) {
    text = normalizedPunct;
    fixes.add("normalized_unicode_punctuation");
  }

  // Auto-prepend header if LLM emitted bare flowchart edges
  const firstNonComment = text
    .split("\n")
    .map((l) => l.trim())
    .find((l) => l && !l.startsWith("%%"));

  if (
    firstNonComment &&
    !VALID_HEADER_RE.test(firstNonComment) &&
    /(?:-->|==>|-\.->|---)/.test(text)
  ) {
    text = `flowchart TD\n${text}`;
    fixes.add("prepended_flowchart_header");
  }

  const headerLine = text
    .split("\n")
    .map((l) => l.trim())
    .find((l) => l && !l.startsWith("%%")) || "";

  const isFlowchart = /^(?:flowchart|graph)\b/i.test(headerLine);
  if (isFlowchart) {
    const lines = text.split("\n").map((line, idx) =>
      idx === 0 && VALID_HEADER_RE.test(line)
        ? line
        : sanitizeFlowchartLine(line, fixes),
    );
    text = lines.join("\n");
  }

  return {
    chart: text,
    repaired: fixes.size > 0,
    fixes: Array.from(fixes),
  };
}

/**
 * Second-pass aggressive repair when Mermaid still rejects the diagram.
 * Strips problematic characters inside quoted strings, removes HTML tags other
 * than `<br/>`, and normalizes stray semicolons/backticks.
 */
export function simplifyMermaidFallback(raw: string): string {
  const firstPass = sanitizeMermaidChart(raw).chart;
  return firstPass
    .split("\n")
    .map((line) => {
      if (VALID_HEADER_RE.test(line.trim())) return line.trim();
      return line
        .replace(/;\s*$/g, "")
        .replace(/`+/g, "")
        .replace(/\*\*([^*]+)\*\*/g, "$1")
        .replace(/"([^"]*)"/g, (_m, inner: string) => {
          const safe = inner
            .replace(/<br\s*\/?>/gi, " / ")
            .replace(/<[^>]+>/g, "")
            .replace(/[\[\]{}()]/g, " ")
            .replace(/\s+/g, " ")
            .trim();
          return `"${safe}"`;
        });
    })
    .join("\n");
}

/**
 * Third-pass graceful degradation: extracts structured nodes and edges so
 * the UI can render a clean visual flow card instead of a red error banner.
 */
export function parseMermaidFallbackSummary(raw: string): MermaidFallbackSummary {
  const lines = (raw || "").replace(/\r\n/g, "\n").split("\n");
  let diagramType = "Architecture Diagram";
  const nodeMap = new Map<string, string>();
  const edges: MermaidFallbackEdge[] = [];

  for (const rawLine of lines) {
    const line = rawLine.trim();
    if (!line || line.startsWith("%%")) continue;
    if (VALID_HEADER_RE.test(line)) {
      diagramType = line.split(/\s+/)[0] || diagramType;
      continue;
    }

    // Collect labeled nodes
    const nodeMatches = line.matchAll(
      /\b([A-Za-z_][A-Za-z0-9_-]*)\s*(?:\["?([^"\]\n]+)"?\]|\("?([^")\n]+)"?\)|\{"?([^"\}\n]+)"?\})/g,
    );
    for (const m of nodeMatches) {
      const id = m[1];
      const label = cleanLabelInner(m[2] || m[3] || m[4] || id);
      if (!nodeMap.has(id)) nodeMap.set(id, label);
    }

    // Collect edges: A -->|"label"| B  or  A --> B
    const edgeMatch = line.match(
      /\b([A-Za-z_][A-Za-z0-9_-]*)(?:\[[^\]]*\]|\([^)]*\)|\{[^}]*\})?\s*(?:-->|==>|-\.->|->>|-->>|->)\s*(?:\|"?([^"|\n]+)"?\|\s*)?([A-Za-z_][A-Za-z0-9_-]*)/,
    );
    if (edgeMatch) {
      const from = edgeMatch[1];
      const label = edgeMatch[2] ? cleanLabelInner(edgeMatch[2]) : undefined;
      const to = edgeMatch[3];
      if (!nodeMap.has(from)) nodeMap.set(from, from);
      if (!nodeMap.has(to)) nodeMap.set(to, to);
      edges.push({ from, to, label });
    }
  }

  return {
    diagramType,
    nodes: Array.from(nodeMap.entries()).map(([id, label]) => ({ id, label })),
    edges,
  };
}
