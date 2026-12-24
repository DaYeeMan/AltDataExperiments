# Repository guidance

For research work, read the [research framework](QUANT_RESEARCH_FRAMEWORK.md) and the relevant experiment notes linked from [PROJECTS.md](PROJECTS.md). When asked to resume without a named experiment, use the one marked **Current**. Resume from its open question unless the user specifies a phase.

Use Jupyter notebooks for exploratory analysis, tables, and figures. Keep notebook Markdown cells brief and put longer rationale in the experiment notes. Save key cell outputs and link the notebook from the experiment notes so a fresh chat can review the evidence. Put script-only helpers in a `scripts/` directory within the relevant experiment.

For multi-site experiments, keep each site's notebooks, footprints, review images, and small result tables together under `sites/<site>/` or the experiment's documented status subfolders. Use an ignored `data/` directory for cached source files.

Update the project index when the current experiment or its phase changes. Record research decisions and evidence in the experiment notes.
