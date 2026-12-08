import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { compile, optimize } from "@tailwindcss/node";
import { Scanner } from "@tailwindcss/oxide";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const rootDir = path.resolve(__dirname, "..");
const outPath = path.join(rootDir, "app", "tailwind.css");

const cssInput = `@import "tailwindcss";\n`;

const compiler = await compile(cssInput, {
  from: path.join(rootDir, "app", "globals.css"),
  base: path.join(rootDir, "app"),
  shouldRewriteUrls: true,
  onDependency: () => {},
});

const scanner = new Scanner({
  sources: [
    { base: path.join(rootDir, "app"), pattern: "**/*", negated: false },
    { base: path.join(rootDir, "components"), pattern: "**/*", negated: false },
    { base: path.join(rootDir, "context"), pattern: "**/*", negated: false },
  ],
});

const candidates = Array.from(scanner.scan());
const built = compiler.build(candidates);
const optimized = optimize(built, { minify: true }).code;

fs.writeFileSync(outPath, optimized, "utf8");
console.log(`Built ${path.relative(rootDir, outPath)} (${candidates.length} classes, ${(optimized.length / 1024).toFixed(1)} KB)`);
