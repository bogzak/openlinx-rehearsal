# Troubleshoot your first Crawl

Start with `linx --version`. If a proxy is mandatory, check
[how Doctor chooses the route](doctor.md#network) before running Doctor.
From the intended Workspace, run `linx doctor --url URL`, replacing `URL`
with an address you have permission to test. In the JSON report, find each
check by its `id` in the `checks` array and read its `details`. Add
`--format table` for a short overview without those fields.

## Installation and Workspace

| Symptom | Check | Safe action and expected result |
|---|---|---|
| `linx` is missing or an older version runs | Use `command -v linx` in a Linux or macOS shell, `Get-Command linx -All` in PowerShell, or `where.exe linx` in Windows Command Prompt. | Use the PATH setup for the installer you used, then open a new terminal. `linx --version` should report the version you installed. See the [installation instructions](../README.md#install). |
| Doctor reports a `python` or `package` failure | In JSON, check the interpreter under `python` and the installation location under `package`. | Repair that installation with a supported Python and the intended OpenLinx version. Rerun Doctor and check that both rows pass. |
| The Workspace is unexpected or fails its check | In `workspace`, read `details.path`, `details.source` and the message. | Correct the named settings file or use `--workspace` to select the intended location. Use `linx init` in a new project folder to set it up. Rerun Doctor and verify the selected path. See [Workspace setup](workspace.md#creating-a-workspace-linx-init). |
| The `wal` check warns about a network location | Check `details.journal_mode` in `wal`. | If you need to query while a new Crawl writes, choose a Workspace on a local disk. Check the [WAL result](doctor.md#wal) in that Workspace before starting the Crawl. |

## Network and certificates

| Symptom | Check | Safe action and expected result |
|---|---|---|
| `network` warns that the check was skipped | In `network`, `details.proxy.source` is null. Read the `workspace` message. | Fix the settings error or select the intended Workspace. Rerun Doctor and check the reported proxy source. See [Doctor's network check](doctor.md#network). |
| `network` fails | In `network`, check `details.url`, `details.proxy.source` and `details.error`. | Verify the expected proxy and network permissions. In a sandbox, use the approval for this Command if available. Rerun and check that the expected peer is reachable. See [Doctor's network check](doctor.md#network). |
| `network` passes and `tls` fails | In `tls`, check `details.error_kind` and `details.trust_source`. | For a certificate error, have the server or proxy administrator verify the certificate and the trust source Doctor uses. Keep verification enabled. Rerun against the HTTPS URL to confirm `tls` passes. A TLS warning for an HTTP URL is expected. See [Doctor's TLS check](doctor.md#tls). |

## Background Crawls

| Symptom | Check | Safe action and expected result |
|---|---|---|
| `detach_unconfirmed` | The launch result has null `state` and `pid`. | Before starting another Crawl, run the Status Command from the result's top-level `hint`. Keep the same `--crawl` and any `--workspace` argument. Check `log_file` locally if the start is still uncertain. |
| `detach_failed` | Read the error's `hint` on stderr. | If the log exists at the indicated path, check it locally for the startup error. |
| Windows reports `job_may_end_crawl` | In PowerShell, run the Status Command from the launch result's top-level `hint`. | Monitor a running Crawl. If the session ends and Status reports `interrupted`, use Resume from a normal terminal. Future Crawls that need to survive the session can start there. |

See [Crawl control](crawl-control.md) for background admission, Status, Stop and Resume.
