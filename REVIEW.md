# Reviewing Mailroom

What to check in a pull request. The rules come from [AGENTS.md](AGENTS.md); if
the two ever disagree, AGENTS.md wins.

Reviewers read this file, people and the `claude-review` workflow alike. That
review is advice: it does not block a merge or replace a person.

## 1. Only a reviewer can catch these

Tests do not enforce these rules; at most they cover a single case, such as one
test that bad rows are reported without subscriber details. A pull request can
break a rule and still pass.

### Email content

- [ ] An email issue must not promise a price.

### Privacy and secrets

- [ ] No real subscriber data is committed, opened or printed, and none is
      pasted into the files or the pull request text.
- [ ] No API key, `.env` file or other secret is committed.

### Tests and evidence

- [ ] No expected answer was changed to make a test pass. The project owner
      decides the test cases and their answers: read every changed or deleted
      line in `tests/`.
- [ ] No prediction in `notes/predictions.md` was written for the owner, changed or
      added after the step was run.
- [ ] Behaviors came first: the project owner gave the expected answers, and the
      tests were shown failing before the code was written.
- [ ] A new behavior has one test, named for the behavior it checks.
- [ ] A bad merge was undone with a revert pull request, and the test that would
      have caught it was added afterwards.
- [ ] Tests that need sample data read `tests/data/subscribers.csv`, which
      holds only made-up data.
- [ ] The evidence in the pull request template is the real output of the
      commands, run on this branch.
- [ ] If something broke along the way, the full error was shown before
      anything was changed.

### Design

- [ ] Nothing outside `commands.py` reads today's date. The run date is passed
      in. `pyright` does not report `date.today()`.
- [ ] Each module has one job, and only `commands.py` prints.
- [ ] `Subscriber` and `Issue` objects are passed around. Raw rows and raw file
      text are checked and turned into objects right after they are read.
- [ ] The model checks the shape of data, and our own rules check its meaning.
- [ ] Subject and preview length count what Python's `len()` counts.

### Types

- [ ] Every function has a type hint on its return value. Strict `pyright`
      reports a missing parameter hint, but not a missing return hint that it
      can work out by itself.
- [ ] A `pyright` error was fixed at the call. No hint was loosened, and no
      `Any`, `cast` or `# type: ignore` was added to hide it.

### Dependencies

- [ ] A new dependency was added with `uv add` (`uv add --dev` for a development
      tool), and `uv.lock` was not edited by hand.

## 2. Tests catch these only in part

The tests cover the code that exists today. New code can get around them.

- [ ] **Data from outside** goes through the model before any code uses it. A
      new source of data needs this checked, JSON read from a file included.
- [ ] **A user's mistake** is reported with its row, with no traceback. Try the
      new command or option with bad input.
- [ ] **Sending** works only against localhost, and the key and address come
      from the environment. `post_email` has no guard of its own, so every new
      path that sends must call `refuse_unsafe` first.
- [ ] **Each status** from the server is handled on purpose, and a 4xx other
      than 429 is never retried. The no-retry tests cover `send-one`, not every
      path.
- [ ] **Retries and keys:** only what can succeed later is retried, and every
      send has an idempotency key. A new way of sending needs both checked.
- [ ] **Sending many emails** has a limit on how many go at once. The test
      covers `send --at-once`, not a new way of sending.

## 3. GitHub checks these

`main` is protected: a change needs a branch, a pull request and a passing
`checks` workflow. The workflow runs:

- `uv sync --locked`
- `uv run pytest`
- `uv run pyright` (strict, 0 errors)
- `uv run mailroom check` on every file in `issues/`

It stops at the first step that fails, so later steps may not have run.

## 4. Extra checks, not rules in AGENTS.md

- [ ] `resend_sender.py` has no tests. Review any change to it by reading it.
- [ ] The pull request does not weaken the workflow, the tests it runs or the
      `pyright` settings: the checks run the version in the pull request.
