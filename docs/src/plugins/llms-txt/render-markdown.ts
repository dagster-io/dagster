/**
 * Renders a Docusaurus docs source file (.md or .mdx) as plain markdown.
 *
 * The source files contain MDX: imports, JSX components (`<CodeExample>`, `<PyObject>`, `<Tabs>`, ...) and the
 * wrapper elements that Sphinx emits for API pages. None of that is useful to a reader that only sees markdown,
 * so we parse the source into an mdast tree, rewrite every JSX node into plain markdown nodes, and serialize the
 * result again. The rewrite works on the AST (not on the raw text) because components nest.
 */

import fs from 'node:fs';
import path from 'node:path';

import {dedentLines, filterComments, trimMainBlock} from '../../utils/codeExampleUtils';

type Node = {type: string; [key: string]: any};

const PHRASING_TYPES = new Set([
  'text',
  'emphasis',
  'strong',
  'delete',
  'inlineCode',
  'link',
  'linkReference',
  'image',
  'imageReference',
  'break',
  'footnoteReference',
]);

const MAX_PARTIAL_DEPTH = 5;

const HEADING_ANCHOR = /^(#{1,6}\s.*?)\s*\\?\{#[\w-]+\}[ \t]*$/gm;

type Processor = {
  parse: (source: string) => Node;
  stringify: (tree: Node) => string;
};

let processorPromise: Promise<{mdx: Processor; plain: Processor}> | undefined;

/**
 * The unified ecosystem is ESM only, so it has to be loaded with a dynamic import.
 */
function getProcessors() {
  if (!processorPromise) {
    processorPromise = (async () => {
      const {unified} = await import('unified');
      const {default: remarkParse} = await import('remark-parse');
      const {default: remarkStringify} = await import('remark-stringify');
      const {default: remarkFrontmatter} = await import('remark-frontmatter');
      const {default: remarkGfm} = await import('remark-gfm');
      const {default: remarkMdx} = await import('remark-mdx');

      const stringifier = unified()
        .use(remarkGfm)
        .use(remarkStringify, {bullet: '-', rule: '-', fences: true, listItemIndent: 'one'});
      const stringify = (tree: Node) => stringifier.stringify(tree as any);

      const mdxParser = unified().use(remarkParse).use(remarkFrontmatter, ['yaml']).use(remarkGfm).use(remarkMdx);
      const plainParser = unified().use(remarkParse).use(remarkFrontmatter, ['yaml']).use(remarkGfm);
      return {
        mdx: {parse: (source: string) => mdxParser.parse(source) as Node, stringify},
        plain: {parse: (source: string) => plainParser.parse(source) as Node, stringify},
      };
    })();
  }
  return processorPromise;
}

export type RenderContext = {
  /** Absolute path of the Docusaurus site (the `docs` directory that holds `docusaurus.config.ts`). */
  siteDir: string;
  /** Site base URL, e.g. `/docs/`. Used to make root-relative links resolvable from a markdown copy. */
  baseUrl: string;
  /** Source path of the page being rendered, relative to `siteDir` (e.g. `docs/api/dagster/assets.mdx`). */
  sourcePath?: string;
  /** Front matter of the page, used to resolve `{frontMatter.description}` expressions. */
  frontMatter?: Record<string, unknown>;
  /** Maps the source path of every published page (relative to `siteDir`) to its permalink. */
  permalinksBySource?: Map<string, string>;
  warn: (message: string) => void;
};

function attributeValue(node: Node, name: string): string | undefined {
  const attribute = (node.attributes ?? []).find((a: Node) => a.type === 'mdxJsxAttribute' && a.name === name);
  if (!attribute || attribute.value == null) {
    return undefined;
  }
  if (typeof attribute.value === 'string') {
    return attribute.value;
  }
  // `{...}` expression: keep only simple literals such as {5}, {false} or {'text'}.
  const raw = String(attribute.value.value ?? '').trim();
  const literal = raw.match(/^(['"`])([\s\S]*)\1$/);
  return literal ? literal[2] : raw;
}

function flagValue(node: Node, name: string): boolean {
  const attribute = (node.attributes ?? []).find((a: Node) => a.type === 'mdxJsxAttribute' && a.name === name);
  if (!attribute) {
    return false;
  }
  // `<PyObject decorator />` has a null value; `decorator={false}` is an expression.
  return attribute.value == null || String(attribute.value.value ?? attribute.value).trim() !== 'false';
}

function numberValue(node: Node, name: string): number | undefined {
  const value = attributeValue(node, name);
  const parsed = value === undefined ? NaN : parseInt(value, 10);
  return Number.isNaN(parsed) ? undefined : parsed;
}

/**
 * Collects `import X from '@site/docs/partials/_X.md'` declarations so that `<X />` can be inlined.
 */
function collectPartialImports(tree: Node): Map<string, string> {
  const partials = new Map<string, string>();
  for (const node of tree.children ?? []) {
    if (node.type !== 'mdxjsEsm') {
      continue;
    }
    for (const statement of node.data?.estree?.body ?? []) {
      if (statement.type !== 'ImportDeclaration') {
        continue;
      }
      const source = String(statement.source.value);
      if (!/\.mdx?$/.test(source)) {
        continue;
      }
      for (const specifier of statement.specifiers) {
        if (specifier.type === 'ImportDefaultSpecifier') {
          partials.set(specifier.local.name, source);
        }
      }
    }
  }
  return partials;
}

/**
 * Applies the same line selection the `<CodeExample>` component applies in the browser.
 * Keep in sync with `processModule` in src/components/CodeExample.tsx.
 */
function selectLines(content: string, node: Node, defaults: {trimMain: boolean}, options: {dedent: boolean}): string {
  let lines = content.split('\n');

  const lineStart = numberValue(node, 'lineStart');
  const lineEnd = numberValue(node, 'lineEnd');
  const startAfter = attributeValue(node, 'startAfter');
  const endBefore = attributeValue(node, 'endBefore');

  const lineStartIndex = lineStart && lineStart > 0 ? lineStart : 0;
  const lineEndIndex = lineEnd && lineEnd <= lines.length ? lineEnd : lines.length;
  const startAfterIndex = startAfter ? lines.findIndex((line) => line.includes(startAfter)) + 1 : 0;
  const endBeforeIndex = endBefore ? lines.findIndex((line) => line.includes(endBefore)) : lines.length;

  lines = lines.slice(Math.max(lineStartIndex, startAfterIndex), Math.min(lineEndIndex, endBeforeIndex));
  lines = filterComments(lines);

  const trimMainAttr = attributeValue(node, 'trimMain');
  const trimMain = trimMainAttr === undefined ? defaults.trimMain : trimMainAttr !== 'false';
  if (trimMain) {
    lines = trimMainBlock(lines);
  }

  const dedent = numberValue(node, 'dedent');
  if (options.dedent && dedent && dedent > 0) {
    lines = dedentLines(lines, dedent);
  }
  return lines.join('\n');
}

function readExample(ctx: RenderContext, node: Node): string | undefined {
  const examplePath = attributeValue(node, 'path');
  if (!examplePath) {
    return undefined;
  }
  // `yarn generate-code-imports` maps `path` to `<repo>/examples/<path>` (see scripts/generate-code-imports.js).
  const filePath = path.resolve(ctx.siteDir, '..', 'examples', examplePath);
  try {
    return fs.readFileSync(filePath, 'utf8');
  } catch {
    ctx.warn(`Could not read code example ${examplePath}`);
    return undefined;
  }
}

function codeNode(value: string, lang: string | null, title?: string): Node {
  return {type: 'code', lang, meta: title ? `title="${title}"` : null, value};
}

function labelNode(label: string): Node {
  return {type: 'paragraph', children: [{type: 'strong', children: [{type: 'text', value: label}]}]};
}

function pyObjectText(node: Node): string {
  const object = attributeValue(node, 'object') ?? '';
  const module = attributeValue(node, 'module') ?? 'dagster';
  let text = attributeValue(node, 'displayText') || object;
  if (flagValue(node, 'pluralize')) {
    text += 's';
  }
  if (flagValue(node, 'decorator')) {
    text = module === 'dagster' ? `@dg.${text}` : `@${module}.${text}`;
  }
  return text;
}

/**
 * Wraps loose runs of phrasing nodes in paragraphs. Needed when a JSX element that contained inline text
 * (for example the `<dt>` elements Sphinx emits) is replaced by its children in a block context.
 */
function toFlowContent(nodes: Node[]): Node[] {
  const result: Node[] = [];
  let run: Node[] = [];
  const flush = () => {
    if (run.length) {
      result.push({type: 'paragraph', children: run});
      run = [];
    }
  };
  for (const node of nodes) {
    if (PHRASING_TYPES.has(node.type)) {
      run.push(node);
    } else {
      flush();
      result.push(node);
    }
  }
  flush();
  return result;
}

/**
 * Child elements of a JSX element. MDX wraps inline elements that sit alone on a line (`<td>` inside `<tr>`) in
 * paragraphs, so look through those.
 */
function childElements(node: Node): Node[] {
  const result: Node[] = [];
  for (const child of node.children ?? []) {
    if (child.type === 'paragraph') {
      result.push(...childElements(child));
    } else if (child.type === 'mdxJsxFlowElement' || child.type === 'mdxJsxTextElement') {
      result.push(child);
    }
  }
  return result;
}

class Renderer {
  constructor(
    private ctx: RenderContext,
    private partials: Map<string, string>,
    private depth: number,
    private processors: {mdx: Processor; plain: Processor},
    private sourcePath: string | undefined = ctx.sourcePath,
    /** True while rendering the content of a table cell, where lists are written inline. */
    private inCell = false,
  ) {}

  /** Rewrites a list of child nodes. `flow` tells whether the list sits in a block context. */
  children(nodes: Node[], flow: boolean): Node[] {
    const result: Node[] = [];
    for (const node of nodes) {
      result.push(...this.node(node, flow));
    }
    return flow ? toFlowContent(result) : result;
  }

  node(node: Node, flow: boolean): Node[] {
    switch (node.type) {
      case 'yaml':
      case 'mdxjsEsm':
      case 'html':
        return [];
      case 'mdxFlowExpression':
      case 'mdxTextExpression':
        return this.expression(node, flow);
      case 'mdxJsxFlowElement':
      case 'mdxJsxTextElement':
        return this.element(node, node.type === 'mdxJsxFlowElement' || flow);
      case 'link':
        return [{...node, url: this.resolveUrl(node.url), children: this.children(node.children ?? [], false)}];
      case 'image':
        return [{...node, url: this.resolveUrl(node.url)}];
      default:
        if (node.children) {
          const isFlowContainer =
            !PHRASING_TYPES.has(node.type) && node.type !== 'heading' && node.type !== 'paragraph';
          const children = this.children(node.children, isFlowContainer && node.type !== 'tableCell');
          return [{...node, children}];
        }
        return [node];
    }
  }

  /**
   * Links to other docs files (`assets.mdx#dagster.AssetKey`, `../guide.md`) point at source files. Turn them into
   * the page's `/docs/...` URL, like every other internal link. Links to files that are not published pages are
   * left as they are.
   */
  /**
   * Resolves the few expressions that carry content: `{frontMatter.description}` and string literals such as
   * `{' '}`. Everything else (comments, computed values) is dropped.
   */
  expression(node: Node, flow: boolean): Node[] {
    const value = String(node.value ?? '').trim();
    let text: string | undefined;
    const frontMatterKey = value.match(/^frontMatter\.([A-Za-z_][\w]*)$/);
    if (frontMatterKey) {
      const resolved = this.ctx.frontMatter?.[frontMatterKey[1]];
      text = typeof resolved === 'string' || typeof resolved === 'number' ? String(resolved) : undefined;
    } else {
      const literal = value.match(/^(['"`])([^'"`]*)\1$/);
      text = literal ? literal[2] : undefined;
    }
    if (text === undefined || (!text.trim() && flow)) {
      return [];
    }
    return [{type: 'text', value: text}];
  }

  resolveDocLink(url: string): string {
    const match = url.match(/^([^#?]*\.mdx?)(#.*)?$/);
    const map = this.ctx.permalinksBySource;
    if (!match || !this.sourcePath || !map || /^([a-z][a-z0-9+.-]*:|\/\/|\/)/i.test(url)) {
      return url;
    }
    const resolved = path.posix.normalize(path.posix.join(path.posix.dirname(this.sourcePath), match[1]));
    const permalink = map.get(resolved);
    return permalink ? `${permalink}${match[2] ?? ''}` : url;
  }

  resolveUrl(url: string): string {
    url = this.resolveDocLink(url);
    // Root-relative links are relative to the docs site, so add the base URL to keep them valid in a copy.
    if (url.startsWith('/') && !url.startsWith('//') && !url.startsWith(this.ctx.baseUrl)) {
      return `${this.ctx.baseUrl.replace(/\/$/, '')}${url}`;
    }
    return url;
  }

  element(node: Node, flow: boolean): Node[] {
    const name: string | null = node.name;
    switch (name) {
      case 'CodeExample': {
        const content = readExample(this.ctx, node);
        if (content === undefined) {
          return [];
        }
        const value = selectLines(content, node, {trimMain: true}, {dedent: true});
        return [codeNode(value, attributeValue(node, 'language') ?? 'python', attributeValue(node, 'title'))];
      }
      case 'CliInvocationExample': {
        const inline = attributeValue(node, 'contents');
        const content = inline ?? readExample(this.ctx, node);
        if (content === undefined) {
          return [];
        }
        const value = inline ?? selectLines(content, node, {trimMain: false}, {dedent: false});
        const [command, ...rest] = value.split('\n\n');
        const blocks = [codeNode(command, 'text')];
        if (rest.length) {
          blocks.push(codeNode(rest.join('\n\n'), 'text'));
        }
        return blocks;
      }
      case 'PyObject':
        return [{type: 'inlineCode', value: pyObjectText(node)}];
      case 'Tabs':
        return this.children(node.children ?? [], true);
      case 'TabItem': {
        const label = attributeValue(node, 'label') ?? attributeValue(node, 'value') ?? 'Tab';
        return [labelNode(label), ...this.children(node.children ?? [], true)];
      }
      case 'PackageInstallInstructions': {
        // Mirrors src/components/PackageInstall.tsx: a uv tab and a pip tab built from `packageName`.
        const packageName = attributeValue(node, 'packageName') ?? '';
        return [
          labelNode('uv'),
          codeNode(`uv add ${packageName}`, 'shell'),
          labelNode('pip'),
          codeNode(`pip install ${packageName}`, 'shell'),
        ];
      }
      case 'Changelog':
        // The component renders CHANGES.md, which lives one level above the docs site.
        return this.renderFile(path.join(this.ctx.siteDir, '..', 'CHANGES.md'), 'CHANGES.md', true);
      case 'CodeReferenceLink': {
        const filePath = attributeValue(node, 'filePath') ?? '';
        const url = `https://github.com/dagster-io/dagster/tree/master/${filePath}`;
        if (flagValue(node, 'isInline')) {
          return [{type: 'link', url, children: this.children(node.children ?? [], false)}];
        }
        return [
          {
            type: 'paragraph',
            children: [
              {type: 'text', value: 'You can find the code for this example on '},
              {type: 'link', url, children: [{type: 'text', value: 'GitHub'}]},
              {type: 'text', value: '.'},
            ],
          },
        ];
      }
      case 'Link': {
        const href = attributeValue(node, 'to') ?? attributeValue(node, 'href');
        const children = this.children(node.children ?? [], false);
        return href ? [{type: 'link', url: this.resolveUrl(href), children}] : children;
      }
      case 'ThemedImage': {
        // `sources={{light: useBaseUrl('/img/a.jpg'), dark: ...}}`: use the light image.
        const sources = attributeValue(node, 'sources') ?? '';
        const light = sources.match(/light:\s*(?:useBaseUrl\()?\s*['"`]([^'"`]+)['"`]/);
        return light ? [{type: 'image', url: this.resolveUrl(light[1]), alt: attributeValue(node, 'alt') ?? ''}] : [];
      }
      // Presentation only: navigation widgets that carry no content of their own.
      case 'DocCardList':
      case 'Card':
      case 'TOCInline':
        return [];
      case 'table':
        return [this.table(node)];
      case 'ul':
      case 'ol':
        return this.list(node);
      case 'li':
        return this.children(node.children ?? [], flow);
      case 'a': {
        const href = attributeValue(node, 'href');
        const children = this.children(node.children ?? [], false);
        return href ? [{type: 'link', url: this.resolveUrl(href), children}] : children;
      }
      case 'em':
      case 'i':
        return [{type: 'emphasis', children: this.children(node.children ?? [], false)}];
      case 'strong':
      case 'b':
        return [{type: 'strong', children: this.children(node.children ?? [], false)}];
      case 'code':
        return [{type: 'inlineCode', value: this.plainText(node)}];
      case 'br':
        return [{type: 'break'}];
      case 'img': {
        const src = attributeValue(node, 'src');
        return src ? [{type: 'image', url: this.resolveUrl(src), alt: attributeValue(node, 'alt') ?? ''}] : [];
      }
      default: {
        if (name && this.partials.has(name)) {
          return this.partial(this.partials.get(name) as string, flow);
        }
        // Unknown component or HTML wrapper (`<div>`, `<WideContent>`, `<dl>`, ...): keep what it wraps.
        const children = this.children(node.children ?? [], flow);
        if (name && /^[A-Z]/.test(name) && !(node.children ?? []).length) {
          this.ctx.warn(`dropped <${name} /> (a component with no children and no markdown rendering)`);
        }
        return children;
      }
    }
  }

  /** `<ul>`/`<ol>`: a markdown list, or `- a<br>- b` inside a table cell (GFM cells cannot hold blocks). */
  list(node: Node): Node[] {
    const items = childElements(node).filter((child: Node) => child.name === 'li');
    const ordered = node.name === 'ol';
    if (this.inCell) {
      const result: Node[] = [];
      items.forEach((item: Node, index: number) => {
        result.push({type: 'html', value: '<br>'}, {type: 'text', value: ordered ? `${index + 1}. ` : '- '});
        result.push(...this.children(item.children ?? [], false));
      });
      return result;
    }
    return [
      {
        type: 'list',
        ordered,
        start: ordered ? 1 : null,
        spread: false,
        children: items.map((item: Node) => ({
          type: 'listItem',
          spread: false,
          children: this.children(item.children ?? [], true),
        })),
      },
    ];
  }

  /** `<table>` (with optional `<thead>`/`<tbody>`) as a GFM table. */
  table(node: Node): Node {
    const rows: Node[] = [];
    const collect = (parent: Node) => {
      for (const child of childElements(parent)) {
        if (child.name === 'tr') {
          rows.push(child);
        } else {
          collect(child);
        }
      }
    };
    collect(node);

    const cellsOf = (row: Node) => childElements(row).filter((child) => child.name === 'th' || child.name === 'td');
    const width = Math.max(1, ...rows.map((row) => cellsOf(row).length));
    const toRow = (row: Node): Node => ({
      type: 'tableRow',
      children: Array.from({length: width}, (_, index) => {
        const cell = cellsOf(row)[index];
        return {type: 'tableCell', children: cell ? this.cellContent(cell) : []};
      }),
    });

    const hasHeader = rows.length > 0 && cellsOf(rows[0]).some((cell) => cell.name === 'th');
    const header: Node = hasHeader
      ? toRow(rows[0])
      : {type: 'tableRow', children: Array.from({length: width}, () => ({type: 'tableCell', children: []}))};
    const body = (hasHeader ? rows.slice(1) : rows).map(toRow);
    return {type: 'table', align: Array.from({length: width}, () => null), children: [header, ...body]};
  }

  /** Inline content of a table cell: whitespace collapsed, no leading or trailing line break. */
  cellContent(cell: Node): Node[] {
    const renderer = new Renderer(this.ctx, this.partials, this.depth, this.processors, this.sourcePath, true);
    const nodes = renderer.children(cell.children ?? [], false);
    const collapse = (list: Node[]): Node[] =>
      list.map((child) => {
        if (child.type === 'text') {
          return {...child, value: child.value.replace(/\s+/g, ' ')};
        }
        return child.children ? {...child, children: collapse(child.children)} : child;
      });
    const isBreak = (child: Node) => child.type === 'html' && child.value === '<br>';
    const collapsed = collapse(nodes);
    while (collapsed.length && isBreak(collapsed[0])) {
      collapsed.shift();
    }
    // Collapsing whitespace can leave a space right before a `<br>`; drop it.
    return collapsed.map((child, index) =>
      child.type === 'text' && collapsed[index + 1] && isBreak(collapsed[index + 1])
        ? {...child, value: child.value.replace(/\s+$/, '')}
        : child,
    );
  }

  plainText(node: Node): string {
    if (typeof node.value === 'string') {
      return node.value;
    }
    return (node.children ?? []).map((child: Node) => this.plainText(child)).join('');
  }

  partial(source: string, flow: boolean): Node[] {
    if (this.depth >= MAX_PARTIAL_DEPTH) {
      this.ctx.warn(`Partial ${source} is nested too deeply`);
      return [];
    }
    const relative = source.replace(/^@site\//, '');
    const blocks = this.renderFile(path.join(this.ctx.siteDir, relative), relative, true);
    // A partial used inline (for example inside a sentence) contributes its text without the paragraph wrapper.
    if (!flow && blocks.length === 1 && blocks[0].type === 'paragraph') {
      return blocks[0].children;
    }
    return blocks;
  }

  /** Renders another markdown file (a partial or the changelog) into mdast nodes. */
  renderFile(filePath: string, sourcePath: string, flow: boolean): Node[] {
    if (this.depth >= MAX_PARTIAL_DEPTH) {
      this.ctx.warn(`${sourcePath} is nested too deeply`);
      return [];
    }
    let text: string;
    try {
      text = fs.readFileSync(filePath, 'utf8');
    } catch {
      this.ctx.warn(`Could not read ${sourcePath}`);
      return [];
    }
    const tree = this.processors.mdx.parse(text.replace(HEADING_ANCHOR, '$1'));
    const renderer = new Renderer(this.ctx, collectPartialImports(tree), this.depth + 1, this.processors, sourcePath);
    return renderer.children(tree.children ?? [], flow);
  }
}

/**
 * Renders `source` (the text of a .md or .mdx docs file) as markdown, without front matter.
 */
export async function renderMarkdown(source: string, ctx: RenderContext): Promise<string> {
  const processors = await getProcessors();
  // Docusaurus lets headings carry an explicit anchor (`## Title {#anchor}`), which is not valid MDX.
  const mdxSource = source.replace(HEADING_ANCHOR, '$1');
  let tree: Node;
  try {
    tree = processors.mdx.parse(mdxSource);
  } catch (err) {
    // Fall back to plain markdown for the odd file that is not valid MDX. JSX is dropped in that mode.
    ctx.warn(`not valid MDX, rendered as plain markdown (${(err as Error).message})`);
    tree = processors.plain.parse(source);
  }
  const renderer = new Renderer(ctx, collectPartialImports(tree), 0, processors);
  const root = {type: 'root', children: renderer.children(tree.children ?? [], true)};
  return processors.mdx.stringify(root).trim();
}
