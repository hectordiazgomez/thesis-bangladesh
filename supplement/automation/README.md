# Audit of residual public pushes

The historical Bangladesh cohort contributed 237 qualifying public GitHub events on July 19–22, 2024 UTC, including 180 pushes. Assisted review of the push heads found direct evidence of automated generation or publication in 113. Four heads had suggestive evidence. Forty-eight available heads had no identified automation, and evidence was unavailable for 15. The five categories of direct evidence in [audit_counts.csv](audit_counts.csv) partition the 113 heads. Independent agreement was not measured.

The reviewer used commit author and committer identity, messages, changed-file lists and workflows available at historical commit hashes. The direct category required corroborating evidence. A push-head classification describes the evidence at the head of that event. The evidence field can be incomplete, and one push can bundle commits of different origins. The audit does not adjust the main activity or author-date estimates.

## Verified PyUp example

GH Archive recorded 41 one-commit pushes from 21:24:07 through 21:24:29 UTC on July 22 to a scheduled dependency-update branch of one public repository. The repository owner's login appears as the publisher. The matching Git objects identify `pyup-bot` as both author and committer. The sequence consists of 39 changes to `requirements.txt` and two to `setup.cfg`. Thirty-one pushes appeared one second after the recorded Git author time and ten appeared two seconds after it. [GitHub comparison listing all 41 commits](https://api.github.com/repos/zobayer1/elastic-migrate/compare/c6b1edb7842b0d6350a68a3056e4bde20835b2c5...c9533c4a3b9940c9318ed4c0699454357473603a)

A separate public repository accounts for one additional PyUp push on July 20. The change updates Sphinx in `requirements_dev.txt`. The two examples are part of the same audit's dependency-update category and should not be added to its total. [GitHub commit for the Sphinx update](https://github.com/localboy/django-integer-enum/commit/64e496f75d543b317aaac75071fc1d14a1d08338)

[pyup-example.json](pyup-example.json) records the aggregate case evidence. The event times and pusher identities came from GH Archive's frozen core push extract. The author and committer links and changed-file counts came from the corresponding public GitHub objects and diffs.

`summarize.py` recomputes the category counts and the two case summaries from the audit inputs held with the frozen [eaae859 analysis](https://github.com/hectordiazgomez/thesis-bangladesh/tree/eaae859421f1730dfabeac447c8a21d396c40274). Run it with Python 3.12, pandas and PyArrow, giving it the historical workspace and a separate output directory.

```sh
python -B summarize.py --historical-repo /path/to/historical-repo --output reproduced
```

The required inputs are the core push register, the historical audit classifications, GitHub commit metadata and changed-file records. This release supplies the classification totals and the two explicitly documented public cases.
