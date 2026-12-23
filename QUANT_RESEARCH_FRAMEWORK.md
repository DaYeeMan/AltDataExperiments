# Quantitative Research Framework

The goal is defensible quantitative research, not a sophisticated-looking implementation or profitable-looking backtest. Use this as an iterative framework, not a rigid sequence of deliverables.

In a fresh chat, read the experiment's research log and resume at the requested phase or the last open question. Carry forward agreed decisions and their rationale. Treat draft proposals as open decisions.

## 1. Observation and hypothesis

- Start with an observation, economic mechanism, mathematical limitation, or unanswered question. Review relevant literature and identify a meaningful contribution.
- Formulate a falsifiable hypothesis: why should it hold, when might it fail, and what evidence would contradict it?
- Define the target, universe, horizon, assumptions, benchmark, and criteria for meaningful improvement before evaluating results.
- In trading research, distinguish measurement of a fundamental, incremental financial predictability, and implementable profitability. Establishing one does not establish the next.

## 2. Data collection and feasibility

- Establish what the data actually measure, whether valid labels exist, and whether data access, cost, coverage, and granularity are compatible with the project.
- Explore sample data and run a small feasibility experiment before building a full pipeline. Assess the amount of independent information, not just the number of records.
- Check point-in-time availability, release delays, revisions, entity mapping, missingness, survivorship, and selection bias. A historical dataset is not necessarily usable as a historical trading signal.
- If an essential input is unavailable, justify a proxy, narrow the scope, or abandon the hypothesis rather than silently changing the question.

## 3. Experimentation

- Start with a meaningful simple baseline. Introduce complexity to address a demonstrated limitation, not merely to use ML.
- Isolate each proposed contribution through controlled comparisons or ablations, such as conventional versus alternative data or simpler methods versus ML.
- Use validation appropriate to the problem. For financial time series, respect chronological information boundaries and account for overlapping observations or labels. Reserve independent evaluation data where feasible.
- Record experimental specifications and assumptions so comparisons are fair and reproducible.

## 4. Analysis and evaluation

Evaluate the level at which the hypothesis operates:

- Model or pricing research: accuracy, uncertainty, numerical error, computational cost, and comparison with established methods.
- Signal research: incremental predictive information beyond conventional inputs or expectations, forward-return relationships, stability, and decay. A proxy for market expectations is not necessarily the market's actual expectation.
- Trading research: standalone net performance, risk-adjusted returns, drawdowns, factor exposures, turnover, costs, and capacity. Use a meaningful definition of return and required capital.

Choose hypothesis-aligned benchmarks rather than defaulting to a broad equity index. Evaluate standalone merit before portfolio contribution. Assess statistical and economic significance, robustness across relevant periods, regimes, assets, and parameters, and whether plausible alternative explanations or implementation constraints undermine the result.

## 5. Iteration

- Keep new and revised experiment files focused on the current phase. Detail later phases when the evidence warrants it or the researcher asks. When iterating, explain what changed and which hypothesis it tests.
- Log specifications, outcomes, and interpretations, including failures. When pausing, record the current phase, agreed decisions and why, links to key evidence, and the next open question.
- Distinguish exploratory from confirmatory analysis. Repeatedly consulting a holdout makes it part of the research process; walk-forward validation alone does not eliminate multiple-testing and selection bias.
- Revisit earlier stages when evidence is weak. Proceed to more costly experiments or strategy construction only when justified by preceding results.

## 6. Conclusion

State which hypotheses were supported, rejected, or remain inconclusive. Explain the contribution relative to the benchmark, strength of evidence, limitations, alternative explanations, and justified next steps. Distinguish predictive associations from causality and implementable alpha. A credible negative result is a valid research outcome.

## Research ownership and AI collaboration

- Before proposing a full design for a consequential experiment, ask the researcher for their initial judgment, their reasoning, and what evidence would change their mind. Use evidence and competing explanations to challenge the reasoning, then agree on the question and comparison.
- AI can gather evidence and handle routine implementation. Keep the work proportionate to the question and walk through a research-critical check together, such as when a data point becomes usable or how a return is calculated.
- Show the results and uncertainty, then ask for the researcher's interpretation. Discuss and log what the evidence supports and whether it warrants another experiment. The researcher should be able to independently explain and defend the methodology and conclusions.
