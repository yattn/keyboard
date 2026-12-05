import { readFile } from "node:fs/promises";
import { build } from "esbuild";

const license = await readFile(new URL("./node_modules/three/LICENSE", import.meta.url), "utf8");
await build({
  entryPoints: ["engine.mjs"],
  outfile: "../generated/shape-engine.js",
  bundle: true,
  minify: true,
  format: "iife",
  globalName: "Shape3D",
  banner: { js: `/* Three.js, OrbitControls and STLLoader\n${license.trim()}\n*/` },
});
