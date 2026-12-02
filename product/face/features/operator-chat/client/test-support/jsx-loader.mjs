// node --test 전용 로더: 이 앱의 .js(JSX)를 Next에 들어 있는 Babel로 바꾸고,
// 확장자 없는 상대 import를 .js로 찾고, CSS 모듈은 클래스 이름 그대로 돌려준다.
// 출시 코드에는 쓰지 않는다.
import { existsSync, readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { fileURLToPath, pathToFileURL } from "node:url";

const require = createRequire(import.meta.url);
const babel = require("next/dist/compiled/babel/core");
const presetReact = require("next/dist/compiled/babel/preset-react");
const APP_ROOT = fileURLToPath(new URL("../../../../", import.meta.url));

export async function resolve(specifier, context, nextResolve) {
  if ((specifier.startsWith("./") || specifier.startsWith("../")) && context.parentURL?.startsWith("file:")) {
    const base = new URL(specifier, context.parentURL);
    const path = fileURLToPath(base);
    if (!/\.[cm]?[jt]sx?$|\.css$|\.json$/.test(path) && existsSync(`${path}.js`)) {
      return { url: pathToFileURL(`${path}.js`).href, shortCircuit: true };
    }
    // A folder import ("../../components/ui") is its index.js, as the Next bundler reads it.
    if (!/\.[cm]?[jt]sx?$|\.css$|\.json$/.test(path) && existsSync(`${path}/index.js`)) {
      return { url: pathToFileURL(`${path}/index.js`).href, shortCircuit: true };
    }
  }
  if (/^next\/[a-z-]+$/.test(specifier)) {
    // next's CJS entries (next/link, next/navigation) have no "exports" map; Node ESM needs the .js name.
    try {
      return await nextResolve(specifier, context);
    } catch {
      return nextResolve(`${specifier}.js`, context);
    }
  }
  return nextResolve(specifier, context);
}

export async function load(url, context, nextLoad) {
  if (url.startsWith("file:") && url.endsWith(".module.css")) {
    return {
      format: "module",
      shortCircuit: true,
      source: "export default new Proxy({}, { get: (_, key) => (typeof key === 'string' ? key : undefined) });",
    };
  }
  if (url.startsWith("file:") && url.endsWith(".js")) {
    const path = fileURLToPath(url);
    if (path.startsWith(APP_ROOT) && !path.includes("/node_modules/")) {
      const source = readFileSync(path, "utf8");
      const out = babel.transformSync(source, {
        babelrc: false,
        configFile: false,
        filename: path,
        presets: [[presetReact, { runtime: "automatic" }]],
      });
      return { format: "module", shortCircuit: true, source: out.code };
    }
  }
  return nextLoad(url, context);
}
