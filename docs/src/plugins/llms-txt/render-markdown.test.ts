import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

import {afterAll, beforeAll, describe, expect, it} from 'vitest';

import {renderMarkdown, type RenderContext} from './render-markdown';

let root: string;
let siteDir: string;
const warnings: string[] = [];

const render = (source: string, extra: Partial<RenderContext> = {}) =>
  renderMarkdown(source, {siteDir, baseUrl: '/docs/', warn: (m) => warnings.push(m), ...extra});

beforeAll(() => {
  root = fs.mkdtempSync(path.join(os.tmpdir(), 'llms-txt-test-'));
  siteDir = path.join(root, 'docs');
  fs.mkdirSync(path.join(siteDir, 'docs', 'partials'), {recursive: true});
  fs.mkdirSync(path.join(root, 'examples', 'snippets'), {recursive: true});
  fs.writeFileSync(
    path.join(root, 'examples', 'snippets', 'example.py'),
    [
      'import dagster as dg',
      '',
      '# start_here',
      'x = 1',
      'y = 2',
      '# end_here',
      '',
      "if __name__ == '__main__':",
      '    run()',
    ].join('\n'),
  );
  fs.writeFileSync(path.join(root, 'CHANGES.md'), '## 1.0.0\n\n### New\n\n- Added a thing\n');
  fs.writeFileSync(path.join(siteDir, 'docs', 'partials', '_Note.md'), ':::info\n\nPartial text.\n\n:::\n');
});

afterAll(() => {
  fs.rmSync(root, {recursive: true, force: true});
});

describe('renderMarkdown', () => {
  it('renders a CodeExample as a fenced block and trims the __main__ block', async () => {
    const out = await render('<CodeExample path="snippets/example.py" title="example.py" />');
    expect(out).toBe(
      '```python title="example.py"\nimport dagster as dg\n\n# start_here\nx = 1\ny = 2\n# end_here\n\n```',
    );
  });

  it('selects lines between startAfter and endBefore markers', async () => {
    const out = await render('<CodeExample path="snippets/example.py" startAfter="start_here" endBefore="end_here" />');
    expect(out).toBe('```python\nx = 1\ny = 2\n```');
  });

  it('renders Tabs containing a CodeExample as labeled sections', async () => {
    const out = await render(
      [
        '<Tabs>',
        '  <TabItem value="a" label="First">',
        '    Intro text.',
        '',
        '    <CodeExample path="snippets/example.py" startAfter="start_here" endBefore="end_here" />',
        '  </TabItem>',
        '  <TabItem value="b" label="Second">',
        '    Other text.',
        '  </TabItem>',
        '</Tabs>',
      ].join('\n'),
    );
    expect(out).toBe(
      [
        '**First**',
        '',
        'Intro text.',
        '',
        '```python',
        'x = 1',
        'y = 2',
        '```',
        '',
        '**Second**',
        '',
        'Other text.',
      ].join('\n'),
    );
  });

  it('renders PyObject as inline code', async () => {
    const out = await render(
      'See <PyObject section="assets" module="dagster" object="asset" decorator pluralize /> and <PyObject section="ops" module="dagster" object="Out" />.',
    );
    expect(out).toBe('See `@dg.assets` and `Out`.');
  });

  it('inlines imported partials and drops the import', async () => {
    const out = await render("import Note from '@site/docs/partials/_Note.md';\n\nBefore.\n\n<Note />\n\nAfter.");
    expect(out).toBe('Before.\n\n:::info\n\nPartial text.\n\n:::\n\nAfter.');
  });

  it('removes escaped and unescaped heading anchors', async () => {
    expect(await render('## One {#one}\n\n### Two \\{#two}')).toBe('## One\n\n### Two');
  });

  it('falls back to plain markdown for invalid MDX and warns', async () => {
    warnings.length = 0;
    const out = await render('Hello {unclosed\n\nSecond paragraph.');
    expect(out).toContain('Second paragraph.');
    expect(warnings.some((w) => w.includes('not valid MDX'))).toBe(true);
  });

  it('emits uv and pip commands for PackageInstallInstructions', async () => {
    const out = await render('<PackageInstallInstructions packageName="dagster-aws" />');
    expect(out).toBe(
      [
        '**uv**',
        '',
        '```shell',
        'uv add dagster-aws',
        '```',
        '',
        '**pip**',
        '',
        '```shell',
        'pip install dagster-aws',
        '```',
      ].join('\n'),
    );
  });

  it('prefixes root-relative JSX and markdown images with the base URL', async () => {
    const out = await render('<img src="/images/a.png" alt="A" />\n\n![B](/images/b.png)');
    expect(out).toBe('![A](/docs/images/a.png)\n\n![B](/docs/images/b.png)');
  });

  it('renders the Changelog component from CHANGES.md', async () => {
    const out = await render('<Changelog />');
    expect(out).toBe('## 1.0.0\n\n### New\n\n- Added a thing');
  });

  it('renders CodeReferenceLink and Link', async () => {
    const out = await render(
      '<CodeReferenceLink filePath="examples/foo/" />\n\nSee <Link to="/guides/x">the guide</Link>.',
    );
    expect(out).toBe(
      'You can find the code for this example on [GitHub](https://github.com/dagster-io/dagster/tree/master/examples/foo/).\n\nSee [the guide](/docs/guides/x).',
    );
  });

  it('renders ThemedImage as the light image', async () => {
    const out = await render(
      "<ThemedImage alt=\"Graph\" sources={{light: useBaseUrl('/img/a-light.jpg'), dark: useBaseUrl('/img/a-dark.jpg')}} />",
    );
    expect(out).toBe('![Graph](/docs/img/a-light.jpg)');
  });

  it('drops presentation-only components without a warning', async () => {
    warnings.length = 0;
    expect(await render('Text\n\n<TOCInline toc={[]} />\n\n<DocCardList />')).toBe('Text');
    expect(warnings).toEqual([]);
  });

  it('warns when it drops an unknown component that has no children', async () => {
    warnings.length = 0;
    expect(await render('Text\n\n<Mystery value="1" />')).toBe('Text');
    expect(warnings).toEqual(['dropped <Mystery /> (a component with no children and no markdown rendering)']);
  });

  describe('links to other docs files', () => {
    const context = {
      sourcePath: 'docs/api/dagster/assets.mdx',
      permalinksBySource: new Map([
        ['docs/api/dagster/internals.mdx', '/docs/api/dagster/internals'],
        ['docs/guides/intro.md', '/docs/guides/intro'],
      ]),
    };

    it('resolves .mdx links with a fragment to the page URL', async () => {
      const out = await render('[DagsterInstance](internals.mdx#dagster.DagsterInstance)', context);
      expect(out).toBe('[DagsterInstance](/docs/api/dagster/internals#dagster.DagsterInstance)');
    });

    it('resolves .md links relative to the source file', async () => {
      expect(await render('[Intro](../../guides/intro.md)', context)).toBe('[Intro](/docs/guides/intro)');
    });

    it('leaves links to files that are not published pages as they are', async () => {
      expect(await render('[Missing](missing.mdx#x)', context)).toBe('[Missing](missing.mdx#x)');
    });
  });
});
