# Predictions

A prediction is what I expect to happen, written **before** a step is run.

**Honest note:** this file was started on 2026-12-04, after steps 0 to 22 and 24 to
26 had already been worked on. No predictions for those steps were saved here
beforehand, so they are marked "Not recorded" and none were made up afterwards.
The last column was written afterwards, with an AI assistant, and is not a
prediction. An empty cell means no note was added.

From now on: write the prediction first, commit it, then run the step. Do not
change a prediction after the run.

| Step | Topic | Prediction (before the run) | What happened (written afterwards) |
|---|---|---|---|
| 0 | The base | Not recorded |  |
| 1 | Count your subscribers | Not recorded |  |
| 2 | Who is new, and when do we send? | Not recorded |  |
| 3 | The 30th of February | Not recorded |  |
| 4 | Real tests | Not recorded |  |
| 5 | Is this subject line OK? | Not recorded |  |
| 6 | The rest of the rules | Not recorded |  |
| 7 | How long is an emoji? | Not recorded | `len("👍🏽 Thanks for joining")` is 21. Tests added later, in pull request 25. |
| 8 | One file per job | Not recorded |  |
| 9 | Types you write down | Not recorded |  |
| 10 | A subscriber is a thing | Not recorded |  |
| 11 | Marketing sent a messy file | Not recorded |  |
| 12 | What a schema lets through | Not recorded |  |
| 13 | One bad row, 999 good ones | Not recorded |  |
| 14 | See the send before it happens | Not recorded |  |
| 15 | Send one email | Not recorded |  |
| 16 | When the server says no | Not recorded |  |
| 17 | Twenty-four at once, five at a time | Not recorded |  |
| 18 | The vendor's own library | Not recorded |  |
| 19 | Your first pull request | Not recorded |  |
| 20 | Evidence, not "done" | Not recorded | Preview rule and pull request template added in pull request 12. |
| 21 | Checks that block | Not recorded | Workflow added in pull request 13. Pull request 15, with a 56-character subject, failed the checks and was closed. |
| 22 | A reviewer that reads your rules | Not recorded | The review worked on pull request 28 after fixing the app and token problems. It quoted the return type hint rule. Closed without merging. Later, pull request 41 broke the new price rule; the review quoted it, and it was closed without merging. |
| 23 | A person for risky changes |  | Partly done: no second reviewer, and nothing was made to wait. Owner file added in pull request 35. With the code owner rule briefly on and 0 approvals required, pull requests 36 (sending code) and 37 (issue only) both showed as ready to merge a few seconds later. Neither was merged; both were closed and the old settings restored. |
| 24 | After the merge | Not recorded | Releases v1.0 and v1.0.1 made. The https rule came first (pull request 20), so the later `http://` change (pull request 27) was blocked. The revert was practised later with a misspelled placeholder: merged in pull request 31, reverted in 32, then the test and rule in 33, released in v1.3. |
| 25 | A guard for Claude Code | Not recorded | Guard added in pull request 21 and released in v1.1. |
| 26 | Mailroom guards the studio | Not recorded | In the studio, Mailroom reported the 56-character subject. Studio commits 0e99912 and 5359516. Later the studio email became a Sparkletts one (abe3150) and the note on who checks what was added (c716ee2). |

## Reflections written afterwards

These are **not** predictions. They were written after the steps were done, in the
owner's own words.

| Step | Topic | What I learned (written afterwards) |
|---|---|---|
| 7 | How long is an emoji? | It looks like one character. |
