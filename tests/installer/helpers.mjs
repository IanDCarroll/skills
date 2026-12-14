import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

export const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
export const OPTIONAL_TOOLS = path.join(ROOT, "skills", "tools", "optional-tools");
export const FIND_REUSE = path.join(ROOT, "skills", "engineering", "find-reuse");

export function readJson(file) {
  return JSON.parse(fs.readFileSync(file, "utf8"));
}
