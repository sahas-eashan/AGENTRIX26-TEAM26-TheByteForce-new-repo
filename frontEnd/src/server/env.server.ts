import { existsSync, readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const envFilePaths = [
  resolve(here, "../../.env.local"),
  resolve(here, "../../.env"),
  resolve(here, "../../../.env.local"),
  resolve(here, "../../../.env"),
];

const parsedFiles = new Map<string, Record<string, string>>();

export function serverEnv(key: string): string | undefined {
  const runtime = configuredValue(process.env[key]);
  if (runtime) return runtime;

  for (const path of envFilePaths) {
    const value = configuredValue(readEnvFile(path)[key]);
    if (value) return value;
  }
  return undefined;
}

function readEnvFile(path: string) {
  const cached = parsedFiles.get(path);
  if (cached) return cached;
  if (!existsSync(path)) {
    parsedFiles.set(path, {});
    return {};
  }

  const values: Record<string, string> = {};
  for (const line of readFileSync(path, "utf8").split(/\r?\n/)) {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith("#")) continue;
    const normalized = trimmed.startsWith("export ")
      ? trimmed.slice("export ".length).trim()
      : trimmed;
    const equalsIndex = normalized.indexOf("=");
    if (equalsIndex <= 0) continue;
    const key = normalized.slice(0, equalsIndex).trim();
    values[key] = unquote(normalized.slice(equalsIndex + 1).trim());
  }
  parsedFiles.set(path, values);
  return values;
}

function unquote(value: string) {
  if (
    (value.startsWith('"') && value.endsWith('"')) ||
    (value.startsWith("'") && value.endsWith("'"))
  ) {
    return value.slice(1, -1);
  }
  return value;
}

function configuredValue(value: string | undefined) {
  const cleaned = value?.trim();
  if (!cleaned) return undefined;
  if (/replace-with|placeholder|changeme|your[-_]/i.test(cleaned)) {
    return undefined;
  }
  return cleaned;
}
