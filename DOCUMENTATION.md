# Documentation Rules

Rules that an agent **must** obey when it writes or changes documentation in this repository.

Documentation states facts about the system as it is. A sentence is a fact when it stays true until the code changes. Documentation does not record deliberation, history or plans.

## Steps

1. **Read the source.** Read the Terraform, Ansible, workflows and ADRs that the text describes. This step is complete when you can name the file behind each claim.
2. **Find the home.** Find the one home of each fact in [Homes](#homes). If another file already holds the fact, link to that file. This step is complete when each fact is in one file only.
3. **Write.** Obey [Values](#values), [Terms](#terms), [Style](#style) and [Commands](#commands).
4. **Check.** This step is complete when all of these are true:
   - Each claim matches the source. Read the source again for each number, name, path, order, and for each absolute word such as `only`, `every` or `never`.
   - No other document contradicts the changed text. Search the repository for each term and value that you changed.
   - `pre-commit run --files <changed files>` passes. The `lychee` hook checks the links and anchors in those files.
   - When you renamed or removed a file or a heading, `pre-commit run lychee --all-files` passes. The broken links are in files that you did not change.

## Homes

| Fact | Home |
| --- | --- |
| Prerequisites, the root module rules, and the rules for all stacks | `README.md` at the repository root |
| The contexts and the relations between contexts | `CONTEXT-MAP.md` |
| The terms of one context, with their `_Avoid_` lists | `CONTEXT.md` of that context |
| The roots of one environment, with stack component and state key. Workflows, provisioning, teardown, operation, environment rules. | `README.md` of the environment |
| The roots that serve a whole Provider scope, with stack component and state key | `README.md` of the scope directory |
| The resources, inputs, outputs and procedures of one Terraform root | `README.md` of the root |
| The playbooks of one Ansible directory, and how to run them | `README.md` of the Ansible directory |
| What one role does, its requirements and variables | `README.md` of the role |
| The reason for a decision | An ADR in `docs/adr/` |

A `CONTEXT.md` holds definitions only. Put procedures, root tables and commands in a README, and link to the README from the definition.

A relation inside one context belongs to that context's documents, not to `CONTEXT-MAP.md`.

## Values

The code is the source of truth. A document that copies a value from the code goes stale when the code changes.

- For a value that changes, such as a version, link to the file and key that hold it. Example: "the exact version in `version.constraint.require` of `atmos.yaml`".
- Write what the code cannot tell: the order, the constraint, the hidden dependency. For the reason of a decision, link to its ADR.
- Describe the system as it is. Leave out dates, plans, options that were rejected, "today", "earlier", "this replaces", and references to PRs or issues.

## Terms

- Use the terms in `CONTEXT.md` with their capital letters: Corpus, Sensor, Teardown.
- Give each word one meaning in the repository. Before you use a word in a new meaning, search the glossaries for it.
- Ask the user before you add a term to a glossary.

## Style

- Write in ASD-STE100 Simplified Technical English. Use short sentences and the active voice.
- Use plain text and Markdown. Never use emojis.
- Copy the section order of a sibling document of the same kind. An environment README has: Terraform roots, Workflows, Provisioning, Teardown, Operation, Rules, Decisions.
- Use a table for roots, workflows, outputs and ports.
- Give each heading in a file a unique text.
- Use relative links between files in the repository.

## Commands

- Show the Atmos workflow first, when one exists.
- Use `atmos terraform` for a root that has a stack entry. Use plain `terraform` only for a root that has no stack entry.
- Name the directory where the commands start.
- To put a Terraform output in a shell variable, run `atmos terraform init <component> -s <stack>` first. Then run `atmos terraform output <component> -s <stack> --skip-init -- -raw <output>`. Without `--skip-init`, Atmos initializes a root that is not initialized and writes the init text to stdout. The variable then captures that text, and an init prompt waits inside `$(...)`, where the operator cannot see it.

## ADRs

- An ADR is a record. Change only its links and its number. Record a changed decision in a new ADR.
- Give a new ADR the next free number. Each number occurs once in `docs/adr/`.

## Removal

When you remove or rename a document, update every reference to it in the same change.
