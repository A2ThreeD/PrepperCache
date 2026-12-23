# PrepperCache v1.1.0

A major usability update for managing an offline library, maps, storage and device readiness.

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

Finish active downloads, uploads, USB operations and software updates. Keep content drives attached and back up important data and configuration. Use Settings → System → Software Updates on v1.0.2 or later, or follow the [existing installation guide](https://github.com/A2ThreeD/PrepperCache/blob/v1.1.0/docs/user-guide.md#update-an-existing-installation).

## Testing and known limitations

The setup and download-to-dashboard transition were accepted on a clean Debian development VM. The redesigned Settings, mobile layout and cached catalog were also tested on the development Raspberry Pi. Full fresh Raspberry Pi OS installation, actual stable-version upgrade/rollback and additional hardware regression checks remain outstanding. See the [validation record](https://github.com/A2ThreeD/PrepperCache/blob/v1.1.0/docs/release-validation-v1.1.0.md).

Terrain maps are not included in this release.
