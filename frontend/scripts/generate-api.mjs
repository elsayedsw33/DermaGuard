import { existsSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import path from "node:path";

const frontendRoot = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  "..",
);
const projectRoot = path.resolve(frontendRoot, "..");
const backendRoot = path.join(projectRoot, "backend");
const pythonCandidates =
  process.platform === "win32"
    ? [path.join(backendRoot, ".venv", "Scripts", "python.exe")]
    : [path.join(backendRoot, ".venv", "bin", "python")];
const pythonPath =
  pythonCandidates.find(existsSync) ?? process.env.PYTHON ?? "python";
const apiTypesPath = path.join(frontendRoot, "src", "api", "generated.d.ts");
function run(command, args, cwd) {
  const result = spawnSync(command, args, { cwd, stdio: "inherit" });
  if (result.error) throw result.error;
  if (result.status !== 0) process.exit(result.status ?? 1);
}

run(pythonPath, ["-m", "app.openapi_export"], backendRoot);
run(
  process.execPath,
  [
    path.join(
      frontendRoot,
      "node_modules",
      "openapi-typescript",
      "bin",
      "cli.js",
    ),
    path.join(backendRoot, "openapi.json"),
    "-o",
    apiTypesPath,
  ],
  frontendRoot,
);
run(
  process.execPath,
  [
    path.join(frontendRoot, "node_modules", "prettier", "bin", "prettier.cjs"),
    apiTypesPath,
    "--write",
  ],
  frontendRoot,
);
