# Offline verification and optional data fetch

Run from a fresh copy of projects/trial. Use Python 3.10 or newer, with assertions enabled. No model service is required. This directory contains original audit code, derived tables and references. Data, paper PDFs and third-party software stay with their respective hosts.

The folders under Replay/reference/results have different roles. The two 64-seed cohorts, gate and holdout, are the planned main and replication comparisons. Both pools these 128 seeds. The expanded coverage adds 271 seeds under extension and one pilot seed, 9000, under calibration. All combines the four disjoint sets for a descriptive analysis of the historical 400 seeds. Reusing these observations cannot supply a second holdout.

## Label detector

```text
python -IBS -X utf8 SplitAudit/fetch_inputs.py
python -IBS -X utf8 SplitAudit/check_nb201.py --require-valid
python -IBS -X utf8 SplitAudit/check_nb201.py --out SplitAudit/evidence --repair
python -IBS -X utf8 SplitAudit/check_nb201.py --zc SplitAudit/evidence/zc_nasbench201.validation.json --require-valid
python -IBS -X utf8 SplitAudit/impact.py --evidence SplitAudit/evidence
```

The second command returns 2 for the pinned original, as intended. The fourth returns 0. Expect 46,875 test matches in the original and 46,875 validation matches in the repaired file. The last command runs 72 brute-force checks and computes 57 exact finite-population effects. These are fixed-pool comparisons, separate from the paper's adaptive trajectories. Use a fresh output directory on every run.

Only fetch_inputs.py in this block contacts the network. It checks the manifest and file hashes before accepting local files or downloading missing ones. For a local-only verification append `--offline`. Copy the files as listed in SplitAudit/sources.tsv under nas_data. The detector also recognizes the native names of the full training curves when using `--data`. The reader checks hashes before decoding numeric data. Never point a general-purpose pickle loader at untrusted archives.

## Minimal API tests

```text
python -IBS -X utf8 SplitAudit/fetch_inputs.py --group patch
python -IBS -X utf8 SplitAudit/build_patch.py
python -IBS -X utf8 nas_audit/query_contract.py
python -IBS -X utf8 nas_audit/patch_integration.py
```

Git is required. The patch is applied in a temporary directory. The integration script uses the pinned query and conversion functions on graph stubs. The expected result appears in reference/patch-check.json. To test an installed NASLib environment, also run `python nas_audit/query_contract.py --upstream` from that installation using the full path to the script.

## Figure 2, Figure 5 and Supplementary Figure 18

Run the label detector and generate the repair file first. These additional commands require SciPy and PyMuPDF in the active Python environment for the numerical and PDF checks.

```text
python -IBS -X utf8 SplitAudit/fetch_inputs.py --group paper
python -B -X utf8 literature/nas/replay_fig2.py
python -B -X utf8 SplitAudit/recheck_figure2.py --evidence SplitAudit/evidence
python -B -X utf8 literature/nas/audit_search.py
python -B -X utf8 literature/nas/audit_records.py
python -B -X utf8 literature/nas/initial_contrast.py
```

The four-proxy recovery and independent all-proxy recovery identify each sampled architecture without using the target label. The scripts check agreement with the archived scores. For search, they read fixed-format numeric literals from the authors' released plotting tables and compare them against coordinates in the paper. The comparison uses the same ten random initial candidates under the old and corrected scoring rules. Later candidate identities depend on the assumed pseudorandom stream. No corrected full adaptive trajectory is inferred from historical maxima.



## Check the recorded search without training any model

After running the label detector with --repair and fetching the paper group, these commands regenerate the numerical input tables. Preparation requires PyMuPDF in the host environment. The score checks use the standard library. On a fresh copy, keep the relative paths as shown.

~~~text
python -B -X utf8 Replay/prepare.py
python -IBS -X utf8 Replay/verify.py --archive gate holdout extension calibration both all
python -IBS -X utf8 Replay/logs32.py --archive gate holdout extension calibration both all
~~~

Each ID in Replay/reference/runs is a zero-based position in the historical JSON key order. These records are our reconstructions. The source drawing arrays give historical running maxima. The verifier checks the candidate streams, the logged numerical inputs, the final winners, every stored running maximum through step 200, the decomposition, paired means, medians and raw sign tests. It does not retrain a predictor or regenerate bootstrap intervals. The 32-seed check additionally uses the original run logs, all available for seeds 9000 to 9031. Verification covers only the logged values. A nonrecord proposal is not identified by the historical maximum.

## Retrain the predictor for every batch

The pinned wheels target 64-bit Windows and CPython 3.10. The reference run used Python 3.10.11 with XGBoost 1.6.1, NumPy 1.22.4, SciPy 1.8.1 and setuptools 62.3.2. Other platforms may yield different trees or sort ties differently. The original author environment was not fully pinned. Use separate directories to compare versions. One thread is used for fitting each model.

~~~text
python -m pip install --isolated --only-binary :all: --no-deps --require-hashes --target Replay/vendor -r Replay/requirements-win-py310.txt
python -IBS -X utf8 Replay/search.py 9000 19
python -IBS -X utf8 Replay/run.py gate clean
python -IBS -X utf8 Replay/run.py gate pub
python -IBS -X utf8 Replay/inference.py gate
python -IBS -X utf8 Replay/diagnostics.py gate
python -IBS -X utf8 Replay/tie_policy.py test gate
python -IBS -X utf8 Replay/verify.py gate
python -IBS -X utf8 Replay/logs32.py gate
~~~

The commands above repeat the main 64 seeds. For a quick functional check, use calibration in place of gate. To run all scheduled cohorts, call run.py without cohort arguments. This evaluates 400 seeds with two independent processes per cohort, one for validation feedback and the other for published feedback. It can take several hours of single-core CPU time. After all cohorts finish, use the following commands for analysis.

~~~text
python -IBS -X utf8 Replay/inference.py gate holdout both extension calibration all
python -IBS -X utf8 Replay/diagnostics.py gate holdout both extension calibration all
python -IBS -X utf8 Replay/tie_policy.py gate holdout both extension calibration all
python -IBS -X utf8 Replay/verify.py gate holdout both extension calibration all
python -IBS -X utf8 Replay/logs32.py gate holdout both extension calibration all
~~~

Fresh outputs are written under Replay/runs and Replay/results. They are separate from Replay/reference. The sequence digests ignore runtime information. Differences in proposals should be reported even if the running maxima match. To regenerate the two optional figures after the relevant analyses, run the following commands in an environment with Matplotlib and Chinese fonts.

~~~text
python -B -X utf8 SplitAudit/figure2.py
python -B -X utf8 Replay/figure.py gate holdout both extension all
~~~

The manifest at the project root covers the distributed artifacts except itself. Keep exact line endings for sources, input manifests and registration files. The files are checked by digest before any replay. The original work can be traced through [the upstream manifest](SplitAudit/sources.tsv) and [source-level references](METHODS.md).

## Fixed-pool tie bounds

After the validation repair creates the two integer-count files in SplitAudit/evidence, run the following command. It independently checks all 57 sampling conditions in reference/tie_bounds.csv. Both decision rules must use the same deterministic tie priority. See the proof in [Methods](METHODS.md).

~~~text
python -IBS -X utf8 SplitAudit/recheck_ties.py
~~~
