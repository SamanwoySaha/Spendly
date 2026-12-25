---
description: Write tests for a Spendly feature from its spec, then run and diagnose them
argument-hint: "[step number or feature name] [--full] e.g. 5 --full"
allowed-tools: Read, Glob, Grep, Agent, Bash(git status:*), Bash(git diff:*), Bash(git branch --show-current)
---

Test one Spendly feature with two subagents, in this order:

1. `code-tester` writes the tests from the spec.
2. `test-runner` runs them and gives a verdict.

You coordinate. Do not write, run or fix tests yourself, and do not
change application code.

User input: $ARGUMENTS

## Step 1 — Parse the arguments
From $ARGUMENTS extract:

1. `full_suite` — true if `--full` is present, otherwise false
2. `feature` — everything else: a step number (`5` or `05`), a
   feature name, or a spec path

If `feature` is empty, use the current git branch:
`feature/profile-backend-routes` → `profile-backend-routes`.

## Step 2 — Find the spec
Match `feature` to one file in `.claude/specs/`. Zero-pad step
numbers to 2 digits: 5 → `05-*.md`.

If there is no match, or more than one, stop, list the available
specs and say:
"Usage: /test-feature [step number or feature name] [--full]
Example: /test-feature 5 --full"

Do not guess, and do not continue without a spec.

## Step 3 — Check the feature is implemented
Read the spec, then check that the routes and functions it names
exist in `app.py` and `database/db.py`.

If a route it targets is still a stub ("coming in Step N"), or the
main functions are missing, stop and say:
"<feature> is not implemented yet. Implement it, then run
/test-feature again."

## Step 4 — Record the starting state
Run `git status --short` and `git diff --stat`. Keep the output to
compare in Step 6.

## Step 5 — Write the tests
Start the `code-tester` subagent. Give it:
- the spec path
- the instruction to add only the tests that are missing

Do not describe how the feature is implemented or what the code
currently does. The tests must come from the spec alone.

Wait for it to finish. Never start `test-runner` at the same time.
If it stops without a usable result, report why and stop.

If it reports that the spec is already fully covered, continue
with the existing tests.

## Step 6 — Check what changed
Run `git status --short` and `git diff --stat` again and compare
with Step 4. New changes should be only in `tests/` and
`.claude/agent-memory/code-tester/`.

If anything else changed, stop and tell the user which files. Do
not revert them.

## Step 7 — Run the tests
Start the `test-runner` subagent. Give it:
- the spec path
- every test file that covers the feature, both new and existing
- if `full_suite` is true, the instruction to run the whole suite
  as well as the feature's tests

Do not tell it what result to expect.

## Step 8 — Handle the result
- **Test faults:** send them to `code-tester` once, with the test
  name, the error and the spec item. Repeat Step 6, then run
  `test-runner` again. If faults remain, stop and report them.
  Do not start a third round.
- **Implementation bugs:** do not fix them. Leave the tests failing
  and report the bugs.
- **Unclear spec:** do not choose an answer. Put the question to
  the user in the report.
- **Environment problems:** report the exact error. Do not install
  packages.

Never ask either subagent to weaken, skip or delete a test to get
a pass.

## Step 9 — Report to the user
Use the results of the last run. Print a summary in this format:
```
Feature:   <spec title>
Spec file: <spec path>
Tests:     <files added or changed, and number of tests added>
Scope:     <feature tests only | feature tests and full suite>
Result:    <passed> passed, <failed> failed, <skipped> skipped, <errors> errors
Verdict:   <READY | NOT READY> — <one-line reason>
```

Then list, leaving out any that are empty:
- **Bugs found:** the spec item, expected and actual behaviour,
  `file:line`, and the recommended fix
- **Test faults not resolved**
- **Warnings:** `CLAUDE.md` violations, weak tests and spec items
  with no test
- **Questions about the spec**

Give the verdict exactly as `test-runner` reported it. If you
stopped early, say at which step and why, and give no verdict.

Finish with the next step:
- Bugs found: offer to fix them, and wait for the user to agree.
- READY without `--full`: suggest `/test-feature <step> --full`
  before merging, since other features were not tested.
- READY with `--full`: say the feature is ready to commit.

Do not commit.
