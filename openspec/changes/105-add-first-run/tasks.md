Use [focused checks](../../../CONTRIBUTING.md#checks) and the existing
[seams](../../../docs/testing.md#seams). Each behaviour starts with a failing
example, then the smallest change that passes. Prove an already green guard
with a failing mutation. Share results and group related scenarios in one
commit per outcome. The CLI and two installer scripts can proceed in parallel.

## 1. Root help in a terminal

On Linux the guide fits both script names in 22 lines at 80 columns and
21 lines at 40. Redirected output matches the previous full help. The
[Windows console case](../../../tests/cli/test_help_windows.py) passed
with Python 3.12, 3.13 and 3.14 on source `ea85c11e` in
[CI run 52042882507](https://github.com/openlinx/openlinx/actions/runs/52042882507).
The run also covered the 40-column guide on Linux and macOS.

- [x] 1.1 Drive “Wide guide” at CLI seam 1. Use a real terminal and check the version, examples, groups, line lengths and equal output with no arguments and `--help`. Keep “Help starts light” green on the guide path.
- [x] 1.2 Drive “Narrow guide with the longer script name” and “Windows console” at seam 1. Measure the 40-column output of each script, including wrapped usage. Record native Windows evidence separately.
- [x] 1.3 Drive “Simple terminal”, “Colour disabled on a terminal” and “Terminal signals leave agent output alone” at seam 1. Check the plain name, absence of escape bytes where required and identical `linx commands` output.
- [x] 1.4 Protect “Redirected help is complete”, “Usage names the script that ran” and “Nested help stays complete” at seam 1. Compare file and pipe bytes to full help captured before the change at the same width. Verify nested help still starts with usage.
- [x] 1.5 Document the guide and full help in `docs/cli.md`. Match the examples and script names against the seam 1 results.
- [x] 1.6 Review the group commits for Standards and Spec. Confirm the guide has no input, network or Workspace side effects and preserves the existing help and version paths. Refactor with affected checks green.

## 2. Final message in both installers

One block covers sh and PowerShell. Task 2.6 closes it. Reuse existing
isolated profiles and local-wheel scenarios, adding assertions to those
runs wherever possible. Collect native evidence together with the planned
installer checks. Closing the block alone does not trigger a matrix.

- [x] 2.1 Drive “Successful local wheel on Linux or macOS” and “No Skill requested” in sh at install seam 8. Verify the checked version, Doctor result, PATH ordering, four examples and absence of a Crawl.
- [x] 2.2 Drive “Windows keeps a newer version” and “No Skill requested” in PowerShell at seam 8. Check the retained version, examples, PATH order and caller status on Windows PowerShell 5.1 and PowerShell 7.
- [x] 2.3 Drive “One Skill installed and another preserved”, “Existing destination only”, “Offer deferred” and “No agent found” for sh at seam 8. Verify per-agent outcomes and exactly when the sample request appears.
- [x] 2.4 Drive the same four Skill scenarios from 2.3 for PowerShell at seam 8. Check the final text against the actual destinations and preserve the deferred command.
- [x] 2.5 Protect “Preview”, “Doctor failure” and “Requested Skill fails” in both installers at seam 8. Check the plan or diagnostics, statuses 0, 10 and 1 and absence of success text. Keep help and invalid-option paths outside the final message.
- [x] 2.6 Update the README and `docs/installation.md` for the successful install and the first Crawl. Compare the examples to both seam 8 results and verify that the guide never starts a Crawl. This closes the block.
- [x] 2.7 Review the group commits for Standards and Spec. Check result ordering, unchanged consent, failure and shell behaviour, and parity with the CLI examples. Refactor with affected checks green. Follow the shared check schedule before PR or candidate qualification.

The same run checked the [four examples](../../../docs/installation.md#after-installation)
and [shared assertions](../../../tests/install/first_run.py) on Linux
and macOS with sh and on Windows with both PowerShell 5.1 and 7. Both
Windows hosts passed with uv 0.12.24 and 0.13.4. These results cover
`ea85c11e` only. Check the final bundle under
[change 100](../100-add-installers/tasks.md#6-native-installer-checks).
