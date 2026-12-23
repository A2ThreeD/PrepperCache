# PrepperCache v1.1.0 validation record

The owner approved stable publication after testing the setup-to-dashboard transition on the Debian VM. See the [release notes](release-v1.1.0.md) and [release checklist](release-checklist.md).

| Check | Result |
| --- | --- |
| Unit regression suite | 72 passed (Dec 23, 2026); includes simulated upgrade, rollback, recovery, offline catalog and activity-log formatter cases |
| Shell and JavaScript syntax | Passed |
| Web installer staging smoke test | Passed |
| Browser smoke suite | Initial testing run: 36 of 39 passed. First release candidate: 38 of 39 passed, with the remaining navigation test corrected to target the actual link and exercise back/forward history. Publication helper requires a successful CI run on the final release commit. Local Chromium launch was blocked by macOS sandbox permissions. |
| Settings phases 1–6 | Deployed on Pi; user accepted mobile layout |
| Cache-first catalog on real Pi | Online refresh and offline browsing accepted; reboot persistence, failed refresh and status-label retest not separately confirmed |
| Fresh Debian development VM | Setup wizard, downloading content and transition to dashboard accepted by owner |
| Clean Raspberry Pi OS install | Not separately validated |
| Actual upgrade and rollback from stable release | Not separately validated on disposable media |
| Live candidate smoke check, storage and Wi-Fi hardware regression | Not separately validated for final release |

Outstanding physical-hardware and real-upgrade checks are retained for follow-up. Simulated tests and the VM installation do not replace them.
