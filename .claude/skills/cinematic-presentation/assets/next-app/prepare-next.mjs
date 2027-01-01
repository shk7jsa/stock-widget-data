import { cpSync, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

// The generated public directory mirrors the portable deck's media and runtime.
const root = dirname(fileURLToPath(import.meta.url));
const publicDir = join(root, 'public');
mkdirSync(publicDir, { recursive: true });
const publicMedia = join(publicDir, 'media');
rmSync(publicMedia, { recursive: true, force: true });
if (existsSync(join(root, 'media'))) {
  cpSync(join(root, 'media'), publicMedia, { recursive: true });
}
const runtime = ['opening.js', 'deck.js'].map(name => readFileSync(join(root, name), 'utf8'));
writeFileSync(join(publicDir, 'presentation-runtime.js'), runtime.join('\n;\n'));
