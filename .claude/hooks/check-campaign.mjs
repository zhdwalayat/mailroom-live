// PostToolUse hook for Write and Edit: when the file is an email (a .md file)
// under campaigns/, run "mailroom check" on it. Problems go to standard error
// with exit code 2, so Claude sees them.
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import path from "node:path";

const project =
  process.env.CLAUDE_PROJECT_DIR ||
  path.resolve(import.meta.dirname, "..", "..");

// The full path of the email that was written, or null for any other file.
function campaignEmail(call) {
  const file = call?.tool_input?.file_path;
  if (typeof file !== "string") return null;
  const full = path.resolve(call.cwd || project, file);
  const inside = path.relative(path.join(project, "campaigns"), full);
  const outside =
    inside === ".." ||
    inside.startsWith(`..${path.sep}`) ||
    path.isAbsolute(inside);
  return !outside && full.toLowerCase().endsWith(".md") ? full : null;
}

function check() {
  const email = campaignEmail(JSON.parse(readFileSync(0, "utf8")));
  if (email === null) return 0;
  const result = spawnSync("mailroom", ["check", email], {
    encoding: "utf8",
    timeout: 30_000,
  });
  if (result.status === 0) return 0;
  const found =
    `${result.stdout ?? ""}${result.stderr ?? ""}`.trim() ||
    `mailroom check could not run: ${result.error?.message ?? "no reason given"}`;
  const name = path.relative(project, email);
  process.stderr.write(`mailroom check failed for ${name}:\n${found}\n`);
  return 2;
}

try {
  process.exitCode = check();
} catch (error) {
  process.stderr.write(`The campaign check failed: ${error.message}\n`);
  process.exitCode = 2;
}
