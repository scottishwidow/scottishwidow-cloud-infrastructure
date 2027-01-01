---
name: prune-docs
description: "Prune the documentation of a repository: delete, merge and shorten documents with no loss of necessary facts. Use when the user wants existing docs simpler, shorter or less redundant, or asks to apply KISS to them."
---

# Prune docs

A document is a **cache** of the code. A line earns its place only when the reader needs it and the code cannot give it faster. Prune the rest, and prove that no necessary fact went with it.

The documentation rules of the project win over this skill. Where the project has no rule, use this skill.

## 1. Set the scope

1. Read the agent instructions of the project (`AGENTS.md`, `CLAUDE.md`), its documentation and contribution rules, and its lint configuration. Obey their rules for branches, worktrees, style and terms.
2. List every tracked document with its word count. Record the total.
3. Put each document in one group:

   | Group | Examples | Action |
   | --- | --- | --- |
   | Record | ADRs, changelogs, postmortems | Keep the text. |
   | Not owned here | Vendored or generated files, licences | Keep the file. |
   | Contract | Security and contribution policies, glossary, legal text, public API reference | Shorten the wording only. Keep each rule and definition. |
   | Living | READMEs, guides, runbooks, agent docs | Prune. |

Done when every document has a group.

## 2. Read the documents and their sources

Read each living document in full. Then read the code, configuration and scripts that it describes. Find out what documents itself: variable and output descriptions, `--help` text, comments, task names, schemas.

Also search the whole repository, code included, for references to each document and heading. Tools and skills can read a document by its path.

Done when you can name the source of each claim that you will cut, and each reference to each file that you will delete.

## 3. Sort each passage

| Passage | Action |
| --- | --- |
| Repeats the code: inventories, task lists, default values, directory trees | Cut it. Point to the file if it is hard to find. |
| Repeats another document | Keep it in one home. Link only where the reader needs it. |
| Gives a procedure | Keep each command, its order and its warnings. Cut the narration. |
| Gives what the code does not show: a reason, an order, a constraint between files, a manual step, a failure mode | Keep it. |
| Gives a link to a decision record | Keep the link, at the fact that the decision explains. |
| Is a detailed diagram of facts that tables or text also give | Reduce it to the main parts and flows. |

Delete a document when its other passages have a new home and nothing necessary stays in it. A missing README is better than one that repeats the code.

Before you cut a passage because "the code has it", open the code and find it.

## 4. Edit

Move each necessary fact to its new home first. Then cut or delete. Update each reference in the same change.

Shorten a sentence without a change to its scope. "Policy type X does not apply to account Y" must not become "no policy applies to account Y".

If the documentation rules of the project demand the text that you cut, for example a mandatory section, change that rule too and tell the user. Add a rule that stops the same growth, if the project has a file for such rules. Otherwise, propose it.

## 5. Audit the loss

A passing linter does not show a lost fact. Read every removed line, and include the list items:

```sh
git diff <base> -U0 -- <documents> | grep '^-' | grep -vE '^--- (a/|/dev/null)'
```

`<base>` is the commit before the first change, so the command also works after you commit.

Give each removed fact one verdict: **in the code** (name the file), **in another document** (name it), or **not necessary** (say why). Restore each fact that has no verdict.

Then check the text that stays:

- Each sentence that you wrote or changed agrees with the source. Look again at `only`, `every`, `all` and `never`.
- Each decision record that had a link before has one now, if its fact is still there.
- The documents agree with each other, and with the documentation rules, including the rules that you changed.
- Each procedure still works from its first step: prerequisites, working directory, variables.
- The linters and the link checker of the project pass on all documents, because a deleted file breaks links in files that you did not change. If the project has no link checker, search for each deleted path and each renamed heading.

Done when every removed fact has a verdict and every check passes. If a check finds a defect, fix it and do the audit again on the fix.

## 6. Report

Tell the user:

- The word count before and after.
- Each deleted document, and where its necessary facts are now.
- Each rule that changed.
- What you left out of scope, and why.
- Each problem that you found and did not fix.
