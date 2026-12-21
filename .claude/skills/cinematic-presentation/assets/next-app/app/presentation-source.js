import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { cache } from 'react';
import { htmlToDOM } from 'html-react-parser';

// Keep a single editable slide source for the portable and Next.js versions.
export const getPresentation = cache(() => {
  const html = readFileSync(join(process.cwd(), 'index.html'), 'utf8');
  const root = htmlToDOM(html).find(node => node.name === 'html');
  const head = root.children.find(node => node.name === 'head');
  const title = head.children.find(node => node.name === 'title');
  const body = root.children.find(node => node.name === 'body');
  return {
    lang: root.attribs.lang || 'ko',
    theme: root.attribs['data-theme'] || 'dark',
    title: title?.children.map(node => node.data || '').join('') || 'Cinematic Presentation',
    body: body.children,
  };
});
