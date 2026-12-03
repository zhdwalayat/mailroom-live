// PreToolUse hook for the email tools: hand the tool call to "mailroom guard"
// and use its answer. Claude Code blocks a call only on exit code 2, so any
// failure here ends that way too.
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";

function ask() {
  const answer = spawnSync("mailroom", ["guard"], {
    input: readFileSync(0),
    encoding: "utf8",
    timeout: 30_000,
  });
  if (answer.status === 0) return 0;
  const reason =
    answer.stderr?.trim() ||
    `Blocked: mailroom guard could not run: ${answer.error?.message ?? "no reason given"}.`;
  process.stderr.write(`${reason}\n`);
  return 2;
}

try {
  process.exitCode = ask();
} catch (error) {
  process.stderr.write(`Blocked: the send guard failed: ${error.message}.\n`);
  process.exitCode = 2;
}
