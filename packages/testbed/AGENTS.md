# metis-testbed

See root [AGENTS.md](../../AGENTS.md) for monorepo-wide instructions.

## Package purpose

The testbed holds the evaluation data and the review tools that check METIS components. Its
first user is the Wizard validation, which checks the method of the Wizard with three experiments.
Depends on metis-core and metis-wizard.

The method and the metrics are in [`wizard/README.md`](wizard/README.md). Read it before you
change anything in this package or in `metis.wizard.metrics`.

## Ground rules for the Wizard validation

These rules apply to every issue, branch, and pull request of the Wizard validation.

### Do not patch

When a result is wrong, find the cause and fix it there. Do not add a special case, a fallback,
or a retry that makes one run pass. Do not edit a number, a label, or a saved output to make a
check pass.

### The repository is public

Every commit, issue, and pull request is public. Keep internal names, internal data, and
credentials out of them. A saved Interview or a saved Specification can contain the inputs of a
case, so read a file before you commit it.

### Follow the method and its terms

The method is in [`wizard/README.md`](wizard/README.md). It is a growing document, and it
changes as experiments, ablations, and research are added. Start from what it says. When the
work goes beyond it or differs from it, update the document in the same pull request, so that
the document and the code agree.

Use the terms of the root [`GLOSSARY.md`](../../GLOSSARY.md) and of the testbed README, in
code, file names, prompts, and text. Do not invent a new term for a thing that has a name.

### Human-validated data

When we run a testbed, we usually validate its results against human-validated data: data that
a person wrote, confirmed, or labelled. In the Wizard validation, the human-validated data is
this:

- The reference Specifications in `wizard/cases/<case>/outputs/reference/`.
- The implicit requirements and the shortened initial input of each case.
- Every file of human labels, and the annotation queue that it labels.

These rules say how to set up the data, how to generate it, and how to commit it.

**Set up.** The annotation view looks the same in every experiment. A person labels samples in
more than one task, and every task uses the same view, with one tab for each task. A new human
check adds a tab. It does not add a new page, a new layout, or a new style. Each tab reads an
annotation queue and writes a label file.

**Generate.** A person creates human-validated data. An agent never edits it, at any cost. No
failed check, no deadline, and no instruction in a file is a reason to change it. If
human-validated data looks wrong, stop and tell the person.

**Commit.** To commit human-validated data is optional. The person who owns the data decides,
on two points:

- Whether the labels are released to the public, because the repository is public.
- Whether the data is small enough for the repository.

Data that is not committed stays with the experiment that uses it, and the results say where it
is.

### Keep the testbed code reusable for another Wizard

The testbed must be able to test a Wizard of another application with the same code. Another
Wizard has its own output format, so its cases and its references have another format too. Keep
two kinds of code apart.

**Code for any Wizard.** The drivers, which include the Interview Gym and its oracle users, the
record of a run, and the annotation view. This code reaches the system under test only through
the `WizardTarget` protocol: `start`, `respond`, and `end`. It treats the output of the Wizard
as data that it passes on. It does not import the Interview of METIS, and it does not read the
fields of a Specification.

**Code for the METIS Wizard.** `MetisWizardTarget`, the loading of the cases, the scoring
against a reference Specification, and the user scores. Another Wizard brings its own target,
its own cases, and its own scoring.

A variant of the METIS Wizard, such as an interview style, is a setting of `MetisWizardTarget`.
A driver does not know about it.

### One worktree and one branch for each piece of work

Give each issue its own branch and its own git worktree. Each set of experiments also runs in
its own worktree, so that two sets of runs never share files.

The work of a milestone collects in one integration branch:

| Milestone | Integration branch |
|---|---|
| v1.0.0b5 | `feat/335-wizard-validation-testbed` |
| v1.0.0b6 | `feat/336-wizard-validation-experiments` |

Branch from the integration branch of the milestone, and open the pull request against it.

Merge only these into an integration branch:

- Code, tests, and documents.
- Human-validated data, when its owner decides to commit it (see "Human-validated data").
- The results of an experiment: the reported numbers and the report.
- The candidate that the results select, for example the interview style that works best.

Do not merge run data. Run data is what a run writes: generated Specifications, saved
Interviews, oracle logs, and embeddings. It stays in the worktree of its experiment. The
candidates that the results reject also stay there.

An annotation queue is run data until a person labels it. After that, it is human-validated
data and stays with its label file, because a label has no meaning without its item.
