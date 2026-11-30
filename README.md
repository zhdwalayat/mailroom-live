# mailroom-live-sparklett

A small Python program that checks a subscriber list stored in a CSV file and
counts the subscribers in each group.

It **does not send email**.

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
uv run mailroom-live
```

Then remove the setting. Otherwise, later runs in the same window keep checking
the sample:

```powershell
Remove-Item Env:MAILROOM_SUBSCRIBERS_FILE
```

macOS or Linux:

```bash
MAILROOM_SUBSCRIBERS_FILE=tests/data/subscribers.csv uv run mailroom-live
```

Output:

```text
Checked 24 subscribers. No problems found.
- daily-drinkers: 8
- gift-buyers: 8
- tea-curious: 8
```

## Use your own list

The program looks for the file in this order:

1. The path in the `MAILROOM_SUBSCRIBERS_FILE` environment variable.
2. Otherwise, `data/subscribers.csv` inside the folder you run the program from.

For real subscriber data, keep the file **outside the project folder** and set
the variable to its location:

```powershell
$env:MAILROOM_SUBSCRIBERS_FILE = "D:\private\subscribers.csv"
uv run mailroom-live
```

The PowerShell setting lasts until you close that window. To stop using it
sooner, run the `Remove-Item` command shown above.

## File format

A comma-separated file saved as UTF-8, with a header line and one subscriber on
each line:

```csv
first_name,last_name,email,group,joined_on,consent
Ayesha,Khan,ayesha.khan@example.com,tea-curious,2026-09-14,waitlist form
```

| Column | Meaning | Checked |
|---|---|---|
| `first_name` | First name | Column must exist |
| `last_name` | Last name | Column must exist |
| `email` | Email address | Filled, valid-looking and not repeated (capitals ignored) |
| `group` | Subscriber group | Not empty |
| `joined_on` | Date joined | A real date written as `YYYY-MM-DD` |
| `consent` | How the person agreed to be contacted | Not empty |

Each line must also have the same number of values as the header. Put double
quotes around a value that contains a comma. Blank lines are skipped.

Groups are taken from the file. Capital letters matter, so `gift-buyers` and
`Gift-buyers` are counted as separate groups, and so is a misspelled name. Check
the printed list.

A file with only the header line passes the checks and reports
`Checked 0 subscribers. No problems found.`

## Problems and errors

Example of a file with mistakes:

```text
Found 2 problem(s) in D:\private\subscribers.csv:
- Line 3: email repeats line 2
- Line 3: joined_on is not a YYYY-MM-DD date
```

If the file cannot be opened:

```text
Cannot read missing.csv: [Errno 2] No such file or directory: 'missing.csv'
```

## Development

| Task | Command |
|---|---|
| Install dependencies | `uv sync` |
| Run the program | `uv run mailroom-live` |
| Run the tests | `uv run pytest` |
| Type check (strict) | `uv run pyright` |

The tests are in `check.py` and can also be run with `uv run python check.py`.
They use only made-up data and never read `data/`.

Rules for AI coding agents are in [AGENTS.md](AGENTS.md).

## Project layout

```text
mailroom-live-sparklett/
├── src/mailroom_live/
│   ├── __init__.py          entry point for the mailroom-live command
│   └── mailroom.py          reads, checks and groups subscribers
├── tests/data/
│   └── subscribers.csv      made-up sample data
├── data/                    your local data (not in Git)
├── check.py                 tests
├── pyproject.toml           project, pytest and Pyright settings
├── uv.lock                  locked dependency versions
├── AGENTS.md                rules for AI coding agents
└── CLAUDE.md                imports AGENTS.md
```

## Privacy

- Never commit real subscriber data. This repository is public.
- Git ignores the `data/` folder at the top of the project. It does not protect
  real data saved elsewhere inside the project.
- The program's check results show line numbers and group names, not subscriber
  names or email addresses. Group names are printed exactly as written (apart
  from surrounding spaces), so check that the `group` column holds no personal
  details before sharing the output.
- Use only made-up data in tests, code, commit messages and issues.

## Limitations

- The email check looks at the format only, not whether the address exists.
- The consent check only confirms that the field is filled.

## How I learn

- Explain in simple words, define any new term, and give one short example.
