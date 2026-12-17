import { cpSync, existsSync, mkdirSync, rmSync } from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const webRoot = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  "..",
);
const sourceRoot = path.join(webRoot, "node_modules", "pdfjs-dist");
const targetRoot = path.join(webRoot, "public", "pdfjs");

const ASSET_DIRS = ["wasm", "cmaps"];

export function copyPdfjsAssets() {
  for (const assetDir of ASSET_DIRS) {
    const sourceDir = path.join(sourceRoot, assetDir);
    if (!existsSync(sourceDir)) {
      throw new Error(
        `Missing PDF.js assets at ${sourceDir}. Run npm install first.`,
      );
    }

    const targetDir = path.join(targetRoot, assetDir);
    rmSync(targetDir, { recursive: true, force: true });
    mkdirSync(targetDir, { recursive: true });
    cpSync(sourceDir, targetDir, { recursive: true });
  }
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? "").href) {
  copyPdfjsAssets();
}
