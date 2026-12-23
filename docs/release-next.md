# PrepperCache next release — draft

**Proposed version: v1.1.0. Not published.** The existing stable release is v1.0.3. This draft describes implemented changes, not a claim that every hardware workflow has passed.

## What's new

- **Settings redesign:** A consistent left navigation, direct section links, dedicated management workspaces for Content, Maps, Files, Storage, System and Wi-Fi, with a compact menu on phones.
- **Dashboard:** Offline readiness checks and actionable alerts with recognizable status symbols. Storage warning above 5% through 15% free; critical at 5% or less.
- **Content and maps:** Separate installed-content and add-content views, filters, selection baskets and download reviews with storage estimates. Browse the saved Kiwix download catalog and its categories without internet access; optionally check online again. The last successful check time is visible, failed checks preserve saved entries, and installed markers reflect the local library.
- **Files and storage:** Browse and manage local and attached-drive files and review drive capacity and download destinations.
- **System and Wi-Fi:** Organized service health, software updates, power controls, saved hotspot settings and connected clients. Date & Time includes RTC detection, device/client clock comparison, configurable NTP (enabled by default on new installations) and confirmed manual or client synchronization.
- **Mobile and accessibility:** Larger touch targets, responsive layouts, keyboard navigation and reduced-motion support. The floating job-status panel has separate progress and file rows and can be collapsed without stopping operations. The initial setup wizard uses matching rounded cards, clearer installation messages, aligned file progress, and an expandable technical log.
- **Activity logs:** Setup, Content, and Maps share a readable Activity view with operation headings, status indicators, and file results. The original recent technical output remains available via Technical Log and Copy Log.
- **Documentation:** A streamlined README and expanded user guide, plus a release validation checklist.

## Before upgrading

Finish active downloads, uploads, USB operations and software updates. Keep content drives attached and back up important data and configuration. Once the release is approved and published, use Settings → System → Software Updates on v1.0.2 or later, or follow the [existing installation guide](user-guide.md#update-an-existing-installation).

## Validation record

| Check | Result |
| --- | --- |
| Unit regression suite | 72 passed (Dec 23, 2026); includes simulated upgrade, rollback, recovery, offline catalog and activity-log formatter cases |
| Shell and JavaScript syntax | Passed |
| Web installer staging smoke test | Passed |
| Browser smoke suite | Blocked before execution by local Chromium Mach-port permission error; rerun on unrestricted development host or CI |
| Settings phases 1–6 | Deployed previously; user accepted mobile layout |
| Cache-first catalog on real Pi | Online refresh and offline browsing accepted by user; reboot persistence, failed refresh, and status-label retest not separately confirmed |
| Clean Raspberry Pi OS install | Pending spare-card or VM validation |
| Actual upgrade and rollback from stable release | Pending on disposable media |
| Live candidate smoke check, storage and Wi-Fi hardware regression | Pending |
| Public release and version update | Pending approval |

Follow the [release checklist](release-checklist.md) to complete remaining gates. Terrain maps and the other backlog items are not part of this candidate.
