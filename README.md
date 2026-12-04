# mailroom-live-sparklett

A small Python program that checks a subscriber list stored in a CSV file,
counts the subscribers in each group and checks an email issue before it goes
out.

It **does not send real email**. It can send one practice email to a server on
your own computer.

## What it does

1. Reads the subscriber CSV file.
2. Checks it for mistakes.
3. If there are none, prints the number of subscribers and the size of each group.
4. If there are some, lists them, with line numbers for row mistakes, and stops
   with exit code 1.

## Requirements

- Python 3.15 or newer
- [uv](https://docs.astral.sh/uv/)

## Setup

```bash
git clone https://github.com/zhdwalayat/mailroom-live-sparklett.git
cd mailroom-live-sparklett
uv sync
```

## Try it with the sample data

The repository includes 24 made-up subscribers in `tests/data/subscribers.csv`.

PowerShell:

```powershell
$env:MAILROOM_SUBSCRIBERS_FILE = "tests/data/subscribers.csv"
uv run mailroom
```

Then remove the setting. Otherwise, later runs in the same window keep checking
the sample:

```powershell
Remove-Item Env:MAILROOM_SUBSCRIBERS_FILE
```

macOS or Linux:

```bash
MAILROOM_SUBSCRIBERS_FILE=tests/data/subscribers.csv uv run mailroom
```

Output:

```text
Checked 24 subscribers. No problems found.
- daily-drinkers: 8
- gift-buyers: 8
- water-curious: 8
Gave consent: 24
```

## Use your own list

The program looks for the file in this order:

1. The path given with `--subscribers <file>`.
2. The path in the `MAILROOM_SUBSCRIBERS_FILE` environment variable.
3. Otherwise, `data/subscribers.csv` inside the folder you run the program from.

`--subscribers` works with every command that reads the list: `mailroom` alone,
`subscribers`, `send` and `report`. For example:

```powershell
uv run mailroom report --subscribers tests/data/subscribers.csv
```

For real subscriber data, keep the file **outside the project folder** and set
the variable to its location:

```powershell
$env:MAILROOM_SUBSCRIBERS_FILE = "D:\private\subscribers.csv"
uv run mailroom
```

The PowerShell setting lasts until you close that window. To stop using it
sooner, run the `Remove-Item` command shown above.

## Date commands

The **run date** is the date the program treats as today. Both commands accept
`--run-date YYYY-MM-DD`. Without it, they use today's date.

### Count recent subscribers

```powershell
uv run mailroom subscribers --since-days 30 --run-date 2026-11-20
```

Output with the sample data:

```text
7 subscribers joined in the last 30 days (run date 2026-11-20).
```

- The count covers both end dates, here 2026-10-21 and 2026-11-20. People who
  joined after the run date are not counted.
- Give either `--since-days` (a whole number, 0 or more) or `--since` with a
  date, such as `--since 2026-10-01`. People who joined on that date count.
- The file is checked first. If it has mistakes, they are listed and nothing is
  counted.

### Show the next send date

```powershell
uv run mailroom next-send --run-date 2026-11-20
```

```text
Next send: 2026-12-07
```

The next send is the first Monday of the month after the run date's month. For
example, the run date 2026-12-01 gives 2027-01-04, not 2026-12-07. This command
does not read the subscriber file or send email.

## Plan a send (dry run)

```powershell
uv run mailroom send issues/issue-01.md --dry-run --run-date 2026-12-07
```

The command checks the issue, then the subscriber list, and writes
`outbox/plan.json`: the run date and one entry per subscriber with `to`,
`subject` and `text`. **With `--dry-run`, nothing is sent.** If a check fails or
a placeholder has no value, no new plan is written; a plan from an earlier run
stays where it is.

The offer and the delivery areas are filled with the marked samples
`[sample offer]` and `[sample areas]`. Replace them before any real send.

The plan holds subscriber addresses, so Git ignores `outbox/`.

## Send the whole plan to the practice server

```powershell
uv run mailroom send issues/issue-01.md --run-date 2026-12-07 --latency 0.3
```

```powershell
uv run mailroom send issues/issue-01.md --run-date 2026-12-07 --latency 0.3 --at-once 5
```

Without `--dry-run`, every email in the plan is sent to the practice server.
The first command sends them one by one; `--at-once 5` uses `asyncio` and has at
most five in progress. `--latency` waits that many seconds before each request.
Results are printed by their number in the plan, then the time taken.

Every recipient must pass the guards below before anything is sent. An email is
retried only as described under [Retries](#retries-and-idempotency-keys). If the
server still cannot be reached, sending stops and says how many had been
accepted.

### Send the saved plan

```powershell
uv run mailroom send --from-plan
```

This reads `outbox/plan.json` back through a model, checks each subject again
and sends the plan. A bad subject is listed by its entry number, and nothing
is sent. Other edits to the plan are not checked against the email rules.

## Report on the last send

```powershell
uv run mailroom report
```

Every send writes `outbox/sent.json` with each email's `id`, `recipient` and
`status`. `report` reads it and your subscriber list, and prints how many emails
the server accepted in each group:

```text
Accepted by the server, by group:
- daily-drinkers: 8
- gift-buyers: 8
- water-curious: 8
No failures.
```

Failures are listed by their number in the record and their group, and the
command then exits with 1. "Accepted" means the server took the email, not that
it reached anyone. `failed: not confirmed` means no answer came back, so the
email may or may not have gone. A new send replaces the record.

## Send one practice email

Start the practice email server in its own terminal:

```powershell
npx emulate start --service resend
```

Then, in another terminal:

```powershell
uv run mailroom send-one issues/issue-01.md --to delivered@resend.dev
```

The command checks the issue, fills the placeholders (the greeting is
`Hi there,`), posts it to `/emails`, prints the status code and id, then reads
the email back and prints its status.

| Setting | Meaning | Default |
|---|---|---|
| `RESEND_API_URL` | The practice server's address | `http://localhost:4000` |
| `RESEND_API_KEY` | The key, sent as a Bearer header | `re_practice` |

| What happens | What `send-one` says | Exit code |
|---|---|---|
| The server rejects the email (422) | The server's own message | 1 |
| The server does not know the id (404) | That the id is unknown | 1 |
| Any other refusal | The server's message | 1 |
| Nothing is listening | That the practice server is not running, and how to start it | 2 |

### Retries and idempotency keys

Each retry is shown, for example `Try 1 failed, waiting 0.5 s`.

| What happens to a send | Tried again? |
|---|---|
| No connection, or a timeout | Yes |
| 429 (too many requests) or any 5xx (the server's fault) | Yes |
| Any other 4xx, such as 422 or 409 | No |

An email is tried at most three times, waiting 0.5 and then 1 second. Reading an
email back is not retried.

Every email carries an **idempotency key**, made from the issue file's name
(without `.md`) and the recipient. While the server remembers the key, sending
the same email again does not send a second copy. If the same file name is sent
to the same person with changed words, the server refuses it with 409. So give
each new issue its own file name.

Two guards cannot be switched off: the address must be on this computer
(`localhost`, `127.0.0.1` or `::1`), and the recipient must be at
`@example.com` or `@resend.dev`.

## Guard a Claude Code tool call

`mailroom guard` is meant to run as a Claude Code **hook**: a command that
Claude Code runs before it uses a tool. It reads the tool call as JSON from
standard input. For the tools `send-email` and `send-batch-emails`, also when
named `mcp__<server>__send-email`, it checks every `to`, `cc` and `bcc` address:
each must be one plain address at `@example.com` or `@resend.dev`.

| What happens | Exit code |
|---|---|
| Every address is allowed, or it is another tool | 0 |
| An address is not allowed: the reason goes to standard error | 2 |
| A sending call, or the input itself, cannot be read | 2 |

Exit code 2 is what makes Claude Code block the call.

### The project's hooks

[.claude/settings.json](.claude/settings.json) switches on two hooks. Both are
small Node scripts that run the **installed** `mailroom` command, so install it
first (Node and a Unix-style shell, such as Git Bash on Windows, are needed too):

```powershell
uv tool install git+https://github.com/zhdwalayat/mailroom-live-sparklett@v1.1
```

| Hook | When it runs | What it does |
|---|---|---|
| `.claude/hooks/send-guard.mjs` | Before a tool whose name ends in `send-email` or `send-batch-emails` | Passes the call to `mailroom guard` and uses its answer. If the guard cannot run, the call is blocked. |
| `.claude/hooks/check-campaign.mjs` | After `Write` or `Edit` of a `.md` file under `campaigns/` | Runs `mailroom check`. Problems go to standard error with exit code 2, so Claude sees them. The file has already been written. |

The installed command stays at the version you installed: a later change to the
rules reaches the hooks only after you install a newer version.

## Check new sign-ups

```powershell
uv run mailroom import tests/data/new-signups.csv
```

Each row goes through the same rules as the subscriber list and is reported by
line number. First the `Subscriber` model checks its shape: an email address,
a known group, a real date and a consent value. Then our own rules apply: the
address ends in `@example.com` and the join date is not after the run date.
`--run-date YYYY-MM-DD` sets that date for `import`; without it, it is today.

```text
Line 2: accepted
Line 3: rejected: email is empty or not valid
Line 4: rejected: consent is empty
Line 5: rejected: unknown group
Line 6: rejected: joined_on is not a YYYY-MM-DD date
Line 7: rejected: email is not at @example.com
Line 8: rejected: joined_on is after today
Line 9: accepted
```

The command exits with code 1 if any row is rejected. It only reports: it does
not add anyone to your subscriber list, and it does not compare the file with
that list.

Add `--strict` to stop at the first rejected row.

## Check an email issue

```powershell
uv run mailroom check issues/issue-01.md
```

If the issue follows [the email rules](docs/email-rules.md), the command prints
this and exits with code 0:

```text
OK
```

Otherwise it prints each problem on its own line and exits with code 1. For
example, for an issue without a greeting or a footer:

```text
Greeting is missing: no body line starts with "Hi "
Footer needs both {{company_address}} and {{unsubscribe_url}}
```

If the file cannot be read, the command says why and exits with code 2.

`OK` means only that the rules passed. It does not mean the email is ready to
send: placeholders such as `{{offer}}` and example links are accepted. Every
`http://` or `https://` in the body counts as a link, so a link whose visible
text is also its address counts twice. The link must start `https://`; each
`http://` link is reported as a problem of its own.

## File format

A comma-separated file saved as UTF-8, with a header line and one subscriber on
each line:

```csv
first_name,last_name,email,group,joined_on,consent
Ayesha,Khan,ayesha.khan@example.com,water-curious,2026-09-14,waitlist form
```

| Column | Meaning | Checked |
|---|---|---|
| `first_name` | First name | Column must exist |
| `last_name` | Last name | Column must exist |
| `email` | Email address | Filled, valid-looking, ending in `@example.com` and not repeated (capitals ignored) |
| `group` | Subscriber group | One of `daily-drinkers`, `gift-buyers` or `water-curious` |
| `joined_on` | Date joined | A real date written as `YYYY-MM-DD`, not after today |
| `consent` | How the person agreed to be contacted | Not empty |

Each line must also have the same number of values as the header. Put double
quotes around a value that contains a comma. Blank lines are skipped.

Group names must be spelled exactly, including capital letters, so
`Gift-buyers` is reported as an unknown group. Spaces around a name are ignored.

The join date is always compared with today's real date. `--run-date` only
changes which period `subscribers` counts.

A file with only the header line passes the checks and reports
`Checked 0 subscribers. No problems found.`

## Problems and errors

Example of a file with mistakes:

```text
Found 2 problem(s) in D:\private\subscribers.csv:
- Line 3: email repeats line 2
- Line 3: joined_on is not a YYYY-MM-DD date
```

Every problem is listed with its line number and field, and the command exits
with code 1.

Two mistakes stop everything with one sentence and exit code 2: a file that
cannot be read, and a subscriber file without the right columns.

```text
Cannot read missing.csv: there is no such file.
```

## Development

| Task | Command |
|---|---|
| Install dependencies | `uv sync` |
| Run the program | `uv run mailroom` |
| Run the tests | `uv run pytest` |
| Type check (strict) | `uv run pyright` |

The tests are pytest tests in `tests/`, one for each behavior. They use made-up
subscriber data and their own copy of the first issue in `tests/data/`, and
never read `data/`.

GitHub runs the same checks on every pull request: `uv sync`, the tests, the type
check and `mailroom check` on every file in `issues/`. `main` accepts changes
only through a pull request whose checks pass.

Rules for AI coding agents are in [AGENTS.md](AGENTS.md).

## Project layout

```text
mailroom-live-sparklett/
├── src/mailroom/
│   ├── __init__.py          entry point for the mailroom command
│   ├── subscribers.py       the Subscriber model, the list and dates
│   ├── issue.py             the Issue object and its parts
│   ├── checks.py            the email rules
│   ├── guard.py             checks a tool call before it sends
│   ├── plan.py              builds the send plan
│   ├── report.py            the record of a send and the report
│   ├── sender.py            talks to the practice email server
│   └── commands.py          the command line; the only module that prints
├── tests/
│   ├── test_cli.py          tests for the command line
│   ├── test_mailroom.py     tests for the logic
│   └── data/
│       ├── issue-01.md      the tests' copy of the first issue
│       ├── new-signups.csv  made-up rows with mistakes
│       └── subscribers.csv  made-up sample data
├── data/                    your local data (not in Git)
├── docs/
│   └── email-rules.md       what an email issue must contain
├── .claude/
│   ├── settings.json        switches on the two hooks
│   └── hooks/               send guard and campaign email check
├── .github/
│   ├── pull_request_template.md
│   └── workflows/checks.yml
├── issues/
│   └── issue-01.md          the first email issue
├── outbox/                  send plans and records (not in Git)
├── pyproject.toml           project, pytest and Pyright settings
├── uv.lock                  locked dependency versions
├── AGENTS.md                rules for AI coding agents
├── REVIEW.md                what a reviewer checks
└── CLAUDE.md                imports AGENTS.md
```

## Privacy

- Never commit real subscriber data. This repository is public.
- Git ignores the `data/` folder at the top of the project. It does not protect
  real data saved elsewhere inside the project.
- The program's check results show line numbers and the known group names, not
  subscriber names or email addresses.
- Use only made-up data in tests, code, commit messages and issues.

## Limitations

- The email check looks at the format only, not whether the address exists.
- The consent check only confirms that the field is filled.

## How I learn

- Explain in simple words, define any new term, and give one short example.
