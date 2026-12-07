/**
 * Plugin to generate /llms.txt, /llms-full.txt and a markdown copy of every docs page.
 *
 * For each docs page at `/docs/<path>` this writes `/docs/<path>.md`, a rendered markdown version of the page
 * (see render-markdown.ts). `/llms-full.txt` concatenates the same rendered pages and `/llms.txt` links to them.
 *
 * Pages come from the docs plugin's loaded content rather than from a walk of the `docs` directory, so every
 * page Docusaurus publishes is included, whether its source is `.md` or `.mdx`, and partials (files whose name
 * starts with `_`) are not.
 *
 * Heavily inspired by the Prisma documentation (thank you!):
 *
 * - https://github.com/prisma/docs/blob/22208d52e4168028dbbe8b020b10682e6b526e50/docusaurus.config.ts
 *
 */

import path from 'node:path';
import fs from 'node:fs';

import {renderMarkdown} from './render-markdown';

type DocMetadata = {
  id: string;
  title: string;
  description?: string;
  permalink: string;
  source: string;
  frontMatter?: Record<string, unknown>;
};

type RenderedDoc = DocMetadata & {
  /** Markdown body, without front matter. */
  body: string;
  /** Path of the markdown copy relative to the build output directory, e.g. `api/rest-api.md`. */
  outputPath: string;
};

const DOCS_PLUGIN_NAME = 'docusaurus-plugin-content-docs';

/**
 * Maps `/docs/guides/build/` to `guides/build.md`. The site root becomes `index.md`.
 */
function markdownOutputPath(permalink: string, baseUrl: string): string {
  const relative = permalink.startsWith(baseUrl) ? permalink.slice(baseUrl.length) : permalink.replace(/^\//, '');
  const trimmed = relative.replace(/\/+$/, '');
  return `${trimmed || 'index'}.md`;
}

function yamlString(value: string): string {
  return JSON.stringify(value.replace(/\s+/g, ' ').trim());
}

/**
 * Pages whose body already starts with a level 1 heading (the Sphinx API pages) do not need another one.
 */
function withTitle(doc: RenderedDoc): string {
  return /^#\s/.test(doc.body) ? doc.body : `# ${doc.title}\n\n${doc.body}`;
}

function pageMarkdown(doc: RenderedDoc): string {
  const frontMatter = [`title: ${yamlString(doc.title)}`];
  if (doc.description) {
    frontMatter.push(`description: ${yamlString(doc.description)}`);
  }
  return `---\n${frontMatter.join('\n')}\n---\n\n${withTitle(doc)}\n`;
}

module.exports = function (context, options) {
  // Docusaurus hands every plugin the content of all plugins in `allContentLoaded`, but not in `postBuild`.
  let allContent: Record<string, Record<string, unknown>> | undefined;

  return {
    name: 'llms-txt-plugin',
    allContentLoaded: async ({allContent: loaded}) => {
      allContent = loaded;
    },
    postBuild: async ({outDir}) => {
      const {siteDir, baseUrl, siteConfig} = context;
      const siteUrl = `${siteConfig.url}`.replace(/\/$/, '');

      const docsContent = allContent?.[DOCS_PLUGIN_NAME]?.default as
        | {loadedVersions: {docs: DocMetadata[]}[]}
        | undefined;
      const docs = docsContent?.loadedVersions?.[0]?.docs;
      if (!docs?.length) {
        return;
      }

      const sourceOf = (doc: DocMetadata) => doc.source.replace(/^@site\//, '');
      const permalinksBySource = new Map(docs.map((doc) => [sourceOf(doc), doc.permalink]));

      const warnings: string[] = [];
      const renderContext = {siteDir, baseUrl, warn: (message: string) => warnings.push(message)};

      const rendered: RenderedDoc[] = [];
      for (const doc of [...docs].sort((a, b) => a.permalink.localeCompare(b.permalink))) {
        const sourcePath = path.join(siteDir, sourceOf(doc));
        const source = await fs.promises.readFile(sourcePath, 'utf8');
        try {
          const body = await renderMarkdown(source, {
            ...renderContext,
            sourcePath: sourceOf(doc),
            frontMatter: doc.frontMatter,
            permalinksBySource,
            warn: (message) => warnings.push(`${doc.source}: ${message}`),
          });
          rendered.push({...doc, body, outputPath: markdownOutputPath(doc.permalink, baseUrl)});
        } catch (err) {
          warnings.push(`${doc.source}: could not render markdown copy (${(err as Error).message})`);
        }
      }

      // One markdown file per page: <outDir>/<page path>.md
      await Promise.all(
        rendered.map(async (doc) => {
          const target = path.join(outDir, doc.outputPath);
          await fs.promises.mkdir(path.dirname(target), {recursive: true});
          await fs.promises.writeFile(target, pageMarkdown(doc));
        }),
      );

      // llms-full.txt: every rendered page, each with a title and URL header.
      const full = rendered
        .map((doc) => `# ${doc.title}\n\nURL: ${siteUrl}${doc.permalink}\n\n${doc.body}`)
        .join('\n\n---\n\n');
      await fs.promises.writeFile(path.join(outDir, 'llms-full.txt'), `${full}\n`);

      // llms.txt: one entry per page, linking the page and its markdown copy.
      const entries = rendered.map((doc) => {
        const description = doc.description ? `: ${doc.description.replace(/\s+/g, ' ').trim()}` : '';
        return `- [${doc.title}](${siteUrl}${doc.permalink})${description} ([markdown](${siteUrl}${baseUrl}${doc.outputPath}))`;
      });
      const llmsTxt = `# ${siteConfig.title}\n\n## Docs\n\n${entries.join('\n')}\n`;
      await fs.promises.writeFile(path.join(outDir, 'llms.txt'), llmsTxt);

      console.log(`[llms-txt] wrote ${rendered.length} markdown pages`);
      for (const warning of warnings) {
        console.warn(`[llms-txt] ${warning}`);
      }
    },
  };
};
