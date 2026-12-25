---
description: Review a Spendly feature for quality and security against its spec
argument-hint: "[step number or feature name] e.g. 5"
allowed-tools: Read, Glob, Grep, Agent, Bash(git status:*), Bash(git diff:*), Bash(git log:*), Bash(git branch --show-current)
---

Review one Spendly feature with two subagents, at the same time:

- `quality-reviewer` checks spec compliance, correctness and code
  quality.
- `security-reviewer` checks for vulnerabilities and privacy
  problems.

You coordinate. Do not review the code yourself in place of a
subagent, and do not change any files.

User input: $ARGUMENTS

## Step 1 — Parse the arguments
`feature` is all of $ARGUMENTS: a step number (`5` or `05`), a
feature name, or a spec path.

If it is empty, use the current git branch:
`feature/profile-backend-routes` → `profile-backend-routes`.

## Step 2 — Find the spec
Match `feature` to one file in `.claude/specs/`. Zero-pad step
numbers to 2 digits: 5 → `05-*.md`.

If there is no match, or more than one, stop, list the available
specs and say:
"Usage: /review-feature [step number or feature name]
Example: /review-feature 5"

Do not guess, and do not continue without a spec.

## Step 3 — Check the feature is implemented
Read the spec, then check that the routes, functions and templates
it names exist.

If a route it targets is still a stub ("coming in Step N"), or the
main parts are missing, stop and say:
"<feature> is not implemented yet. Implement it, then run
/review-feature again."

## Step 4 — Set the scope
Choose one scope, so both reviewers look at the same code:

- **On the feature's own branch:** `git diff main...HEAD`, plus
  uncommitted and untracked files.
- **On `main` with uncommitted work for this feature:** those
  changes, including untracked files.
- **Already merged:** the feature's commits, found with `git log`.
- **None of these isolates the feature:** the routes, functions,
  templates and styles that the spec names.

Leave out changes unrelated to the feature, such as files in
`.claude/`. Run `git status --short` and `git diff --stat`, and
keep the output to compare in Step 6.

## Step 5 — Start both reviewers
Start `quality-reviewer` and `security-reviewer` in the same
message so they run in parallel. Give each one only:
- the spec path
- the scope from Step 4, as a git range, commits or file list

Do not describe how the feature works, say what you expect them to
find, or pass one reviewer's findings to the other.

Wait for both. If one fails or gives no usable report, start it
once more. If it fails again, report the other review, and say
clearly which review is missing.

## Step 6 — Check nothing changed
Run `git status --short` and `git diff --stat` again and compare
with Step 4. The reviewers should not change any files. If
something changed, tell the user which files. Do not revert them.

## Step 7 — Combine the findings
- Merge findings that describe the same problem. Keep the higher
  severity and name both reviewers.
- Open the cited `file:line` for each "Must fix", Critical, High
  and Medium finding. If the code does not support the finding,
  keep it but mark it "Disputed" and say why. Never drop a finding
  silently.
- If the reviewers disagree, show both views.
- Keep findings labelled "Unconfirmed" separate from confirmed
  ones.

Work out the overall result:
- **READY:** quality is `APPROVED`, security is `PASS`, and there
  are no unconfirmed Critical, High or Medium findings.
- **NOT READY:** anything else, including a missing review.

Do not change either reviewer's verdict. A disputed finding still
counts until the user decides.

## Step 8 — Report to the user
Print a summary in this format:
```
Feature:   <spec title>
Spec file: <spec path>
Scope:     <git range, commits or files reviewed>
Spec:      <met> met, <partly> partly met, <missing> missing, <contradicted> contradicted
Quality:   <APPROVED | CHANGES NEEDED | NOT COMPLETED> — <one-line reason>
Security:  <PASS | FAIL | NOT COMPLETED> — <one-line reason>
Overall:   <READY | NOT READY>
```

Then list, leaving out any that are empty:
- **Fix before merging:** Critical, High, Medium, "Must fix" and
  "Should fix" findings, security first. For each, give the
  severity, `file:line`, what goes wrong, and the recommended fix.
- **Needs checking:** unconfirmed and disputed findings
- **Optional:** Low and "Minor" findings, one line each
- **Existing problems:** there before this feature
- **Questions about the spec**

If you stopped early, say at which step and why, and give no
overall result.

Finish with the next step:
- NOT READY with findings to fix: offer to fix them, and wait for
  the user to agree. After fixes, suggest running
  `/test-feature <step>` and `/review-feature <step>` again.
- NOT READY for another reason: say what must be settled first.
- READY: suggest `/test-feature <step> --full` if the full suite
  has not been run since the last code change. This review does
  not run tests.

Do not commit.
