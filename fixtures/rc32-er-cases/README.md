# ER branch paper-fit cases

These manuscripts verify that a horizontal ER diagram with one parent and two
leaf tables can fit an A5 text area while keeping readable type, table columns,
cardinality symbols, relationship captions and the authored direction.

The LR reproduction is the existing
`fixtures/er-paper-fit-cases/er-fit-branch-lr.mmd`. `branch-rl.mmd` mirrors that
source without changing its records. `branch-styled.mmd` adds author colors;
`branch-keys.mmd` exercises compound keys and dashed optional relationships.

The other manuscripts protect cases outside this bounded refinement: a thick
rule, an authored multiline heading, a vertical direction and an unbroken
identifier. The browser suite also retains existing chain, cycle, multilevel
branch and comment-bearing examples. Explicit padding and fixed layout must
retain their prior geometry.

Run the comparison against the immutable RC31 browser bundle:

```sh
python tests/inspect_er_branch_fit.py \
  --browser chromium \
  --previous-dist ../zugumi-baselines/rc31/dist \
  --dist dist \
  --output evidence/rc32/er-branch-fit-chromium
```

Run the same command with `--browser webkit` and a separate output directory.
The probe checks the physical dimensions and font sizes in saved SVGs, measures
cell and heading clearance after reopening those files, and independently
observes relationship markers and routes. Direct controls also verify that a
refused or failed refinement restores the SVG and namespace-aware attributes.
