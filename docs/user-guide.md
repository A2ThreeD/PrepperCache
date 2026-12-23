# PrepperCache User Guide

![PrepperCache](../images/preppercache-blue.png)

PrepperCache is an offline-first Raspberry Pi project for serving emergency preparedness, medical, survival, and general reference material on a local network.

[PrepperCache](https://github.com/A2ThreeD/PrepperCache/releases/latest) serves an offline Kiwix library and maps from one local dashboard. The Settings page manages content, storage, Wi-Fi access, and optional GPIO accessories.

**Already running PrepperCache?** [Update an existing installation](#update-an-existing-installation) · [v1.1.0 release notes](release-v1.1.0.md)

## Current Repository Layout

- `instructions.md` - original project requirements
- `scripts/bootstrap_pi.sh` - prepares a clean Raspberry Pi OS Lite system
- `scripts/install_preppercache.sh` - top-level installer for PrepperCache
- `scripts/upgrade.sh` and `scripts/upgrade.py` - stable release discovery, in-place upgrade, backup and rollback
- `scripts/build_kiwix_zim_manifest.py` - generates the ZIM manifest from the PrepperCache curated catalog
- `scripts/download_kiwix_zims.sh` - curated Kiwix ZIM downloader
- `scripts/select_install_profile.sh` - records first-start install choices for optional education add-ons
- `scripts/install_optional_components.sh` - installs optional education components from the selected profile
- `scripts/install_kolibri.sh` - installs Kolibri from Learning Equality's package source
- `scripts/install_ka_lite_legacy.sh` - guarded legacy path for KA Lite requests
- `scripts/configure_access_point.sh` - configures the Pi as a wireless access point for direct client access
- `scripts/install_portal_service.sh` - installs the local portal API service for setup state and live status
- `scripts/install_kiwix_service.sh` - installs and enables the local `kiwix-serve` systemd service
- `scripts/rebuild_kiwix_library.sh` - rebuilds the Kiwix `library.xml` from downloaded ZIM files
- `scripts/run_kiwix_service.sh` - runtime wrapper that starts Kiwix or a placeholder page when the library is empty
- `scripts/install_nginx_site.sh` - installs the Nginx site that serves `/`, `/kiwix`, `/maps`, `/admin`, and `/api`
- `app/preppercache_portal.py` - lightweight API for persisted PrepperCache setup state and Raspberry Pi status
- `config/preppercache.env.example` - template for editable install settings
- `config/install-profile.env.example` - template for first-start install profile defaults
- `config/kiwix-zim-urls.quick-test.txt` - tiny starter manifest for fast Kiwix validation
- `catalog/wikipedia.yaml` - selectable Wikipedia ZIM options for the configuration flow
- `docs/architecture.md` - stack and design notes
- `docs/release-checklist.md` - step-by-step validation list for fresh Pi installs and release testing
- `docs/software-plan.md` - software checklist for the Pi
- `web/admin/index.html` - settings and maintenance interface
- `web/maps/index.html` - offline PMTiles maps viewer powered by MapLibre

## Settings on phones and tablets

On narrow screens, select **Menu** to navigate between Settings sections. Press **Escape** to close the menu with a keyboard. The **Skip to settings content** link is available when tabbing through the page.

During a download, transfer or other reported operation, the floating status panel can be collapsed to free up screen space. **Expand status** shows the details again. Collapsing the panel does not cancel or pause any operation.

## Understanding installation and download logs

Open **Installation log** during setup or **View Logs** under Advanced & Maintenance in Content or Maps. **Activity** is the default view: it groups recent installation stages and file events, and marks them completed (✓), downloading (↓), other work in progress (↻), needing attention (⚠), failed (×), or waiting (○). Status and progress come from the running job; the recent log is not a complete history.

Use **Technical Log** to see the original recent output, including lines not recognized by Activity. **Copy Log** copies that technical excerpt for troubleshooting; review it before sharing. For a larger troubleshooting report, use **Settings → System → Export Troubleshooting Logs**.

## Kiwix rebuild troubleshooting

Open **Details** on a content error to go straight to the Content Log. If Kiwix
rejects a ZIM, the log names the file. A rebuild indexes the readable archives
and leaves rejected files on disk so you can inspect or replace them. If Kiwix
cannot index any archives, PrepperCache keeps the previous library index.

## Intended Software Stack

- Raspberry Pi OS Lite
- Kiwix / `kiwix-serve`
- Nginx as the outer landing page / reverse proxy layer
- Avahi for local `.local` discovery on LAN
- Optional wireless AP mode for direct client access
- Custom admin and PMTiles-based maps components built in-repo

PrepperCache integrates the local portal, library, and offline map viewer into a single Raspberry Pi installation.

## Printable quick-start card

Use the [PrepperCache quick-start card](PrepperCache-Quick-Start-US-Letter.pdf) with an already configured unit. Print it on US Letter paper at **Actual Size (100%)** and trim along the outline for a 4 × 6 inch card.

## Update an existing installation

These steps update the PrepperCache software on a Raspberry Pi installed from an official Git release. Your downloaded books, Wikipedia archives and maps stay on their drives. You can keep your existing microSD card. **Check for Updates** in Settings → Content is for newer editions of books.

### Update in your browser (v1.0.2 and later)

1. Give the Pi internet access. If it normally runs an offline hotspot, connect it to your router with Ethernet. Keep your content drives attached.
2. Open **Settings → System → Software Updates**. On a phone, tap **Menu** to find **System**. Sign in if Settings is protected.
3. Choose **Check for Updates**. Compare the installed version with the latest stable release, then select **View Release Notes**. If GitHub is unreachable, the last successful check and its notes stay visible. Reconnect and check again before installing.
4. Finish any downloads, uploads, file transfers or drive operations. Choose **Install Update**, review the version and notes, then select **Install** followed by the version number. **Cancel** leaves the Pi unchanged.
5. Keep the Pi powered on. It backs up the software and settings, installs the release and checks the portal. The page reconnects after a brief interruption. Sign in again if prompted and check **Settings → About**. If verification fails, the updater attempts to restore the previous installation. Check the status in **Software Updates** before retrying.

**Check for software updates daily** is off by default. Enabling it allows the Pi to contact GitHub about once a day even when no browser is open. Each installation still needs your confirmation. The Pi checks that the version you approved is still the latest stable release before downloading it.

### 1. Get ready for the SSH upgrade

Use SSH once to upgrade from v1.0.0 or v1.0.1. SSH also remains available as an alternative on newer versions.

1. Check **Settings → About** for the installed version. The upgrade command requires the public v1.0.2 release or later.
2. Give the Pi internet access, using Ethernet if it normally provides an offline hotspot. Keep any external drives connected. Wait for downloads, uploads, file transfers, library rebuilds and drive operations to finish. Close your PrepperCache browser tabs.
3. On a Mac open Terminal. On Windows open PowerShell. Replace `your-username` with the Pi username used for the original installation and run the following command.

```bash
ssh your-username@preppercache.local
```

If you changed the hostname, use that name or the Pi’s numeric address. Enter your Pi password when asked. Password characters do not appear as you type.

### 2. Run one command on the Pi over SSH

**From v1.0.0 or v1.0.1**, paste this entire line. It gets the updater without changing the running checkout, then checks GitHub for the latest stable release.

```bash
cd ~/preppercache && git fetch --no-tags https://github.com/A2ThreeD/PrepperCache.git refs/tags/v1.0.2 && updater=$(git show FETCH_HEAD:scripts/upgrade.sh) && bash -c "$updater"
```

**From v1.0.2 onward**, you can also use this shorter SSH command.

```bash
cd ~/preppercache && bash scripts/upgrade.sh
```

If your installation is elsewhere, replace `~/preppercache` with the original folder. Run as the same user who cloned the repository. Enter your Pi password if sudo asks. If Settings is protected, the updater also asks for your PrepperCache admin password to check for active jobs.

The portal will be unavailable briefly. Keep power connected and leave the terminal open. The updater saves your configuration, Wi-Fi credentials, GPIO settings, admin password record, storage selections, library index and previous software in a private folder under `/var/backups/preppercache/`. It leaves ZIMs, partial downloads, PMTiles and offline map assets in place. These large files are excluded from the backup. Keep separate backups of important content.

### 3. Confirm the upgrade

Wait for the terminal to report the running version. Refresh [PrepperCache](http://preppercache.local/), sign back in if needed, and check **Settings → About** against the [latest stable release](https://github.com/A2ThreeD/PrepperCache/releases/latest). Open a book and a map you previously downloaded. Check **Settings → Wi-Fi** if you use the hotspot.

### If an update stops

- **Busy** — Let the current job finish, close browser tabs and run the same command again.
- **Cannot check releases** — Check the Pi’s internet connection. If GitHub reports a rate limit, try again later.
- **Local changes** — The updater stops to protect edits. Save the message and ask for help before replacing any files. Avoid forcing a checkout.
- **Restored** — A deployment or health check failed and the previous version was restored. Check that the old dashboard opens. Keep the error and backup folder path for troubleshooting.
- **The browser stopped reconnecting** — Open the dashboard again, sign in and check **Settings → System → Software Updates**. For the update service log, run `sudo journalctl -u preppercache-software-update.service -n 60 --no-pager` over SSH. Review the output before sharing it.
- **No restoration confirmation** — If the Pi lost power, the card filled up or rollback failed, keep the backup folder and [request help](https://github.com/A2ThreeD/PrepperCache/issues). Share the error and version only. Backups and environment files can contain passwords.

## Prepare a Raspberry Pi 4

You need a Raspberry Pi 4, a reliable power supply, an Ethernet connection or Wi-Fi credentials, and a quality microSD card. Use a **128 GB or larger** card for the base system and starter library; choose **256 GB or larger** if you plan to add larger Wikipedia editions, regional maps, or comprehensive ZIM collections.

### 1. Write the operating-system card

1. Install and open [Raspberry Pi Imager](https://www.raspberrypi.com/software/).
2. Select **Raspberry Pi 4**, then select **Raspberry Pi OS Lite (64-bit)** as the operating system.
3. Select the intended microSD card as storage. **Writing the image permanently erases all data on that card.** Confirm the selected capacity and name before continuing.
4. Open the Imager customization settings and set:
   - A username and strong password
   - Hostname: `preppercache`
   - Your Wi-Fi network, password, and wireless country (if not using Ethernet)
   - **Enable SSH** so the Pi can be configured remotely
5. Write the card, eject it cleanly, insert it into the Pi, connect networking, and power it on.

For the first installation, Ethernet is recommended: the installer downloads system packages and optional offline content.

### 2. Connect to the Pi

Wait a few minutes for the first boot, then from another computer on the same network run:

```bash
ssh <your-username>@preppercache.local
```

If `preppercache.local` does not resolve, find the Pi's address in your router's connected-device list and use `ssh <your-username>@<pi-ip>` instead.

### 3. Update the operating system

Before installing PrepperCache, update the newly installed operating system and reboot so any kernel or firmware update is active:

```bash
sudo apt update
sudo apt full-upgrade -y
sudo apt install -y git
sudo reboot
```

Reconnect with SSH after the Pi has restarted:

```bash
ssh <your-username>@preppercache.local
```

### 4. Clone and install PrepperCache

```bash
git clone --branch v1.1.0 https://github.com/A2ThreeD/PrepperCache.git preppercache
sudo ./preppercache/scripts/install_preppercache.sh
```

### 5. Complete setup

Open [PrepperCache](http://preppercache.local/) or use the Raspberry Pi's IP address. Select **Complete Setup** to download the offline library. After setup, open **Settings → Maps** to select and download maps.

### Connect a phone or tablet

Open **Settings → Dashboard** on a computer. Join the same local network on your phone, select **Local network** on the computer and scan the QR code. For the Pi’s own Wi-Fi, join the active hotspot first and select **Hotspot**. Scanning opens the selected portal URL. It does not join Wi-Fi or include a password.

The panel lists active LAN addresses, the Pi’s local hostname and the hotspot address. An inactive hotspot shows only its configured address. Sign in to Settings for the full list. The **[mobile troubleshooting guide](../web/mobile.html)** is also installed at `/mobile.html` for offline use. If your phone cannot reach the Pi, open the guide on the computer.

### Downloading content

The ZIM library is stored at `/library/zims/content`. Large libraries can take considerable time and storage; keep the Pi powered and connected to the network until the download finishes. If a download fails, PrepperCache reports the failed file, continues with the remaining content, and continues the installation. Run the download again to retry; incomplete downloads are kept in `.preppercache-download-tmp` in the destination directory. PrepperCache downloads up to three ZIM files at a time by default. Set `PREPPERCACHE_ZIM_DOWNLOAD_JOBS` to `1`, `2`, or `3` in `config/preppercache.env`. Existing ZIM files remain available during a refresh, which downloads a fresh copy before replacing them and therefore requires additional time and free space.

While setup runs, **Settings → Content** and the floating status panel show bytes received, transfer speed and estimated time remaining for each active file. The installation percentage includes partial downloads and weights each file equally within the download step. A large Wikipedia archive can take hours even when the overall percentage changes very little.

Starting with v1.0.2, use **Skip file** during setup or in **Settings → Content** to continue without waiting for a particular archive. Partial files stay on disk. After the job finishes, **Resume Content Download** retries skipped and failed files. If a transfer makes no progress for five minutes, PrepperCache stops that attempt and retries. Network timeouts may trigger a retry sooner. For catalog downloads, PrepperCache can try the other listed mirrors. It checks the ZIM header, size, byte range and overlapping data before resuming. A mismatched mirror cannot overwrite a partial download.

The installed library and disk usage appear automatically when setup finishes. A status panel at the bottom of PrepperCache pages follows active setup, content, and map jobs as you navigate. It links to job details and hides when there is nothing to show.

PrepperCache checks for interrupted content jobs at startup and once a minute. It resumes from the interrupted step and reuses partial downloads. Temporary network failures get up to three automatic retries. If a download still needs attention, use **Settings → Content → Resume Content Download** to retry it manually.

In **Settings → Content**, the highlighted button shows the current base set. Select another to review its contents and space requirements. Larger sets keep existing ZIMs. Switching to a smaller set requires explicit confirmation and permanently removes ZIMs outside that set from the local library and mounted PrepperCache library drives. PrepperCache verifies the smaller set is complete first.

**Check for Updates** checks the configured mirror for newer editions of installed, dated archives. Review the estimates before downloading. When confirmed, PrepperCache checks the mirror again and downloads the latest editions alongside existing files. Curated pack downloads resolve dated entries to the newest editions listed by the selected mirror. **Add Content** treats an installed newer edition as satisfying an older catalog entry, and downloads only the newest selected edition for each book. Use **Content Updates** to enable weekly updates while the Pi is on. The schedule is off by default. Failed downloads appear by filename in Content.

**Installed Content** opens expanded. Search by title or filename and filter by category or drive. Selections persist across filters. Check the filenames in the confirmation before removing files. **Advanced & Maintenance** contains the mirror selector, logs and Kiwix rebuild action.

Use **Add Content → Import from USB** to choose a connected drive and destination library. Upload existing `.zim` archives from **Settings → Content → Add Content → Upload Files** or **Settings → Files**. Drop the files into **Upload ZIM Files** or use **Choose ZIM Files**. In either section, review the destination and choose **Start Upload**. Keep the page open until copying finishes. Files go to the content drive selected in Content, and PrepperCache starts a Kiwix library rebuild after the batch. Existing files with the same name are kept.

**Settings → Files** opens the file browser. Choose a location, navigate with the breadcrumb or Up, and search within the current folder. Select an item to display Rename, Copy, Move and Delete. Select a ZIM archive and choose **Import to Library** to copy it to the selected library without deleting the original; keep the page open until the copy and Kiwix rebuild have started. If interrupted, use **Advanced & Maintenance → Rebuild Kiwix Library** after the transfer completes. **Import ZIMs from USB** asks you to review the source and destination even when there is only one choice.

**Settings → Storage** shows the system drive and groups USB volumes by physical drive. Each mounted volume shows used and free space, and identifies any selected library or map download destination. Mount a volume before browsing it; unmounting a drive can make its content unavailable. **Download Destinations** links to Content and Maps to change their respective destinations. **Manage Drive** contains device details and, where supported, the destructive preparation action. Preparation erases the entire physical drive, not just a selected partition. Advanced storage details show configured and resolved paths.

For troubleshooting, use **Settings → System → Maintenance & Power → Export Troubleshooting Logs** to download recent setup, content, and map logs. Review the file before sharing it.

To apply interface updates to an existing Pi checkout without restarting PrepperCache, run `sudo bash scripts/install_web_pages.sh` from the checkout. After any active content or map jobs finish, run `sudo ./scripts/install_portal_service.sh` to apply backend changes.

## Moving an existing offline library

For a fresh install, use the steps above. For an in-place cutover, back up the current configuration, library index, and service definitions first. Existing ZIM and PMTiles archives can be reused without downloading them again. Set their locations in `config/preppercache.env` before activating the new services. Rebuild the Kiwix index to regenerate category tags and verify that all map archives appear in Settings. The old stack and PrepperCache cannot serve the same ports at the same time; plan the cutover after all active jobs finish.

Settings opens to the dashboard. **Offline Readiness** checks initial setup, core services, installed library files, valid maps and the default map, available storage, selected download destinations and content/map jobs. Alerts link directly to the relevant settings. More than 5% and up to 15% free space is a warning; 5% or less is critical. Missing status is reported as incomplete, not as ready. A running job is displayed separately from failures. Checks use local APIs only and refresh automatically while the dashboard is open; choose **Refresh** to check immediately. Readiness reflects these local checks, not exhaustive validation of every archive or online connectivity. On phones, use **Menu** to open Settings navigation.

**Settings → System → Date & Time** displays the device clock, device time zone, browser time, detected hardware RTC, and network synchronization status. Automatic time synchronization (NTP) is enabled on fresh installs when supported and existing preferences are preserved. Without an internet or local time server, choose **Sync from This Browser** to copy the browser's current clock or enter a manual date and time in the browser's time zone. Confirm changes before applying them; a manual sync temporarily pauses NTP if necessary, then restores its previous setting. Finish downloads and transfers before adjusting the clock. Raspberry Pi 4 has no integrated battery-backed RTC, so time can be wrong after power loss. A detected RTC does not prove it has battery backup.

Admin password protection is off by default. To enable it, go to **Settings → System → Admin Access**, check **Require an admin password**, and save a password. Settings then asks for that password without a username. **Admin Access** also lets you change the password, disable protection, or sign out. Kiwix and maps remain available without signing in.

The standard local installation uses HTTP. Set or enter the password on a trusted connection, or use HTTPS if you have configured it. If you forget the password, an administrator with shell access to the Pi can remove `admin-password.json` from the configured data directory (by default `/srv/preppercache/data`) and restart `preppercache-portal.service`. This turns protection off until you set a new password.

Settings tabs have direct links such as `/admin/#content` and `/admin/#maps`. **Add Content** and **Add Maps** open their respective catalogs. Review the items, destination, and storage estimate before starting a selected download. Failed files from an extra content batch and failed country or regional maps can be retried from their job status.

**Settings → Maps** opens with installed map packages, storage totals and readiness. Search by name or filename, filter internal or external storage and valid or invalid packages, and select visible entries for removal. Selections remain selected when you change filters. Removing the default map causes PrepperCache to choose a remaining valid package if available. **Map Settings** selects the default map and light or dark map theme. **Map Storage** chooses where new downloads are installed.

**Add Maps** opens a dedicated workspace. Choose **U.S. Regions**, **Countries** (individual countries or regional bundles), or **Custom Maps**. The destination selector is shared with Map Storage. Review downloads to see the estimated size and remaining capacity. Downloads with known estimates exceeding available space cannot be started from the review. Custom Maps uses a lowercase name, west/east longitude, south/north latitude, and maximum zoom. Custom bounds cannot cross the date line, and the custom build size is unknown before extraction. Review the bounds before starting a build. Map job progress and cancellation/retry controls appear below the map overview (above the Add Maps workspace when open). Successful or cancelled jobs are shown for up to 24 hours unless dismissed sooner; dismissal is remembered in the same browser. Failed jobs remain visible for troubleshooting. **Advanced & Maintenance** refreshes package availability and catalogs and opens the map job log.


Under **Settings → Wi-Fi**, edit the SSID and passphrase, then use **Save Changes** to store the settings or **Save & Apply** to apply them. Use **Enable Hotspot**, **Disable Hotspot**, or **Retry Hotspot** according to the current status. Applying changes or disabling a running hotspot may disconnect its clients. Network and DHCP options are under **Advanced Settings**. The Wi-Fi Hotspot card shows operating status and the saved (configured) network name and address; Hotspot Settings shows pending edits. Discard Changes restores the saved settings. Enable/Disable/Retry uses saved configuration, not unsaved form edits. Use Connected Clients to inspect active devices and DHCP leases separately; Refresh Clients updates the list. Action results appear in the shared popup. The default network is `PrepperCache` with passphrase `prepperlocal`. Once connected, open `http://10.10.10.10`. The hotspot uses `10.10.10.0/24` and assigns addresses from `10.10.10.50` through `10.10.10.150`.

Kiwix’s library, search page and reader interface follow the selected PrepperCache appearance. The pages inside ZIM books keep their original publisher styling. Kiwix PDF links open in the unsandboxed viewer window to work around browsers blocking PDF display from its sandboxed frame.

Under **Settings → About**, you can find the installed version, web update date, license, and project credits.

## Appearance

PrepperCache defaults to **Charcoal / Blue**. Choose **Light** under **Appearance** at the top right of **Settings**. See the [branding guide](branding.md) for the artwork, palette, and styling conventions.

## Notes

- `catalog/kiwix-categories.yaml` is the source of truth for curated ZIM selection.
- The generated manifest in `config/kiwix-zim-urls.txt` is built from that YAML catalog using `PREPPERCACHE_ZIM_PROFILE`.
- The selected Wikipedia variant is controlled by `PREPPERCACHE_WIKIPEDIA_OPTION` and sourced from `catalog/wikipedia.yaml`.
- Supported profiles are `essential`, `standard`, and `comprehensive`. Standard adds Wikipedia Medicine without images, Appropedia, Post-Disaster Library, Sustainable Living Q&A, Hundred Rabbits, CD3WD, Low-tech Magazine, and Electronics Q&A. Comprehensive inherits those titles.
- **Settings → Content → Add Content → Browse Catalog** immediately loads the saved entries and categories for the selected ZIM mirror, even when the Pi is offline. The saved index survives browser refreshes and Pi restarts. **Check Online Catalog** is an optional background refresh; the first successful online check is required if this mirror has no saved catalog. The source and last successful check time appear above the list. A failed refresh leaves the saved results available. Installed markers reflect the current library, including newer editions. Debian is the default mirror; setup and **Settings → Content** also offer the official Kiwix mirror and Dotsrc. Changing mirrors does not automatically contact the new mirror or reuse the old mirror's entries. Browsing offline does not download new books, and old catalog entries may no longer be available upstream. **Review Download** shows estimated storage impact before any download starts.
- The home page is a vertical stack of cards. Project Gutenberg Library opens its Kiwix collection, and Medical & First Aid, Food and Water, Survival & Shelter, Repair, Communication, and Power and Energy open topic filters. Settings is the last card. Library rebuilds refresh the PrepperCache topic tags.
- Set `PREPPERCACHE_ZIM_MODE=quick-test` if you want a small validation download before pulling the full content set.
- The main page is now intended to be a first-start configuration screen with base install selected by default.
- The main page now switches automatically between first-start setup mode and the normal dashboard based on saved setup state.
- The setup page can now save preferences and trigger the backend apply workflow directly from the browser.
- Kiwix runs on a dedicated local port behind the main site's Nginx proxy.
- If no Kiwix library exists yet, the dedicated Kiwix port serves a placeholder page instead of crash-looping.
- `/maps` now expects a local PMTiles archive under the configured PMTiles root and renders it through MapLibre instead of a raster `z/x/y.png` tile tree.
- Optional education add-ons are tracked separately: `Kolibri` as a modern add-on, and `KA Lite` as a legacy add-on.
- `Kolibri` now has install automation in the repo. `KA Lite` requires an explicit legacy override and currently records the request rather than forcing a risky unattended install on modern Raspberry Pi OS.
- Wireless AP mode can be enabled through `config/preppercache.env` and applied by the installer or `scripts/configure_access_point.sh`.
- The installer now provisions `kiwix-serve`, the portal API, and an Nginx site so `/`, `/maps`, `/admin`, and `/api` are served on the main site, and Nginx proxies `/kiwix/` to the local Kiwix service.
- The interface uses the device's standard system font.
- Scrollable panels use white scrollbars on a dark track as a shared PrepperCache design rule. New scrollable boxes should keep that treatment for consistency.
- User-facing UI should describe upstream sources in generic terms like `regional map catalog` or `offline map packages` rather than adopting another project's branding as a primary label. Source attribution can still live in documentation or secondary status text when needed.

## Install offline maps

PrepperCache can extract a region from a larger Protomaps basemap and install it for offline use. MapLibre renders the resulting local archive through Nginx. In the viewer, **Choose a map** opens a region or individual map as soon as you select it. The viewer remembers your choice in the current browser. Expand **Go to coordinates** to enter a latitude, longitude, and zoom level.

1. The PrepperCache base installer installs the Protomaps CLI on 64-bit Raspberry Pi OS and Debian AMD64, checking the checksum before installing. For a manual install, download the [Protomaps `pmtiles` CLI](https://github.com/protomaps/go-pmtiles/releases) on the PrepperCache server. Choose the release for its OS and architecture (typically Linux ARM64 on a 64-bit Raspberry Pi OS install). Install the extracted binary with `sudo install -m 0755 pmtiles /usr/local/bin/pmtiles`.
2. PrepperCache finds a recent [Protomaps daily build](https://maps.protomaps.com/builds/) automatically. To use your own source or pin a build, set `PREPPERCACHE_MAP_BUILD_SOURCE` in `config/preppercache.env` to an absolute path to a local archive, such as `/library/sources/planet.pmtiles`, or copy a dated HTTPS URL from [Protomaps Builds](https://maps.protomaps.com/builds/). Keep the local source outside the installed maps folder so it stays out of the map picker. The source must be a clustered PMTiles v3 MVT archive with Protomaps basemap layers. The local source works offline. A remote source needs an internet connection and an HTTPS server that supports byte-range requests.

For country maps, open **Settings → Maps → Available Countries**. Filter by country name or ISO code, or use a quick-pick bundle. The picker shows estimated download size and free space on the selected destination. **Install Selected** extracts one country at a time through zoom 15, leaves existing maps in place, and skips countries already installed. Use **Map Jobs** to check progress or cancel the current extract and remaining queue. Any completed country maps stay installed and appear under **Country Maps** in the viewer. Country coverage uses bounding boxes, which can include neighboring areas.

For U.S. state bundles, open **Settings → Maps → U.S. Regions**. PrepperCache downloads the states in the selected regions directly from the same Protomaps source. It uses `pmtiles extract --region` with bundled [2025 Census Bureau cartographic state boundaries](https://www.census.gov/geographies/mapping-files/2025/geo/carto-boundary-file.html) at 1:5,000,000 scale. The job creates one archive per state and skips archives already extracted. Selecting a region in the viewer fits the combined bounds and displays every installed state in that region as you zoom. The size figures are rough planning estimates. Existing PMTiles remain available in the viewer and can be removed from **Manage Installed Maps**.

## Third-party credits

The offline QR codes use [uqr 0.1.2](https://github.com/antfu/uqr) by Anthony Fu and Project Nayuki. The [bundled script](../web/uqr.js) includes its MIT license.

The country bounds, bundles, and size estimates are based on the [PrepperPi catalog](https://github.com/jmarler/prepperpi/blob/998a8f1c0beed00975b539c16acfeddd90f61c3a/services/prepperpi-tiles/regions.json), published under [MIT-0](https://github.com/jmarler/prepperpi/blob/998a8f1c0beed00975b539c16acfeddd90f61c3a/LICENSE). PrepperCache bundles the catalog for offline access, clips Antarctica’s south bound to Web Mercator’s limit, and extends United States coverage beyond the continental archive.

This workflow extracts existing vector tiles. Generating tiles from raw OSM extracts, arbitrary GeoJSON, or imagery requires a separate tile-building tool and a compatible map style.

## Validation

Use [release checklist](release-checklist.md) when validating a fresh PrepperCache install or preparing a new release.


## Raspberry Pi accessories

Configure a physical shutdown button or a 0.91-inch OLED under **Settings → System → GPIO Accessories**. See the [wiring and setup guide](gpio.md).

## License

PrepperCache's original code and documentation are available under the [MIT License](../LICENSE). Third-party software, datasets, and downloaded content retain their own licenses.
