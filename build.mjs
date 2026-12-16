import { build } from 'esbuild';
import { mkdir, copyFile } from 'node:fs/promises';
await mkdir('dist', { recursive: true });
await build({entryPoints:['frontend/main.jsx'],bundle:true,minify:true,outdir:'dist',entryNames:'app',define:{'process.env.NODE_ENV':'"production"'},legalComments:'linked'});
await copyFile('frontend/index.html','dist/index.html');
