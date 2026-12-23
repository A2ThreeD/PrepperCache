# Release Checklist

Use this checklist when validating PrepperCache on a fresh Raspberry Pi or preparing a new release. Record candidate validation results separately from public release notes; see the [v1.1.0 validation record](release-validation-v1.1.0.md). Use a spare card or VM for destructive tests; do not run fresh installs, downgrade removals, formatting, clock changes, or deliberate rollback tests on the production Pi without a backup and explicit approval.

## Source Control

1. Push the latest commits from the main development machine.
2. Confirm the repository is clean before release:
   ```bash
   git status --short
   ```

## Automated Checks

GitHub Actions runs the unit, syntax, web installer, and browser smoke checks on pushes and pull requests. Run the same checks locally from the repository root. Use Bash, Node.js, and a Python virtual environment for test dependencies.

```bash
python3 -m pip install -r tests/requirements-unit.txt
bash scripts/check.sh
python3 -m pip install -r tests/requirements-smoke.txt
python3 -m playwright install chromium
bash scripts/check.sh --browser
```

The installer check stages web files in a temporary directory. The browser suite serves the checked-out pages locally and uses simulated API and map responses. It exercises setup, Settings links, download review, job progress, and missing-map feedback without starting downloads or changing a device. On Linux, install Chromium system dependencies if needed with `python3 -m playwright install --with-deps chromium`.

After a Pi deployment, check the live pages, assets, API responses, and library route with a read-only smoke test.

```bash
bash scripts/check.sh --live http://preppercache.local
```

Use the hardware checklist below to verify OS installation, access-point behavior, and real downloads on a Raspberry Pi.

## Existing Pi upgrade

Use a spare card and the tagged candidate before publication. Check v1.0.3, v1.0.2, and the legacy v1.0.0/v1.0.1 migration paths. The normal launcher resolves GitHub’s latest published release, so it cannot select an unpublished candidate.

1. Record the starting version, Wi-Fi and drive selections, GPIO settings, admin protection, existing ZIM and PMTiles sizes and an interrupted partial file. Confirm an active job blocks the upgrade.
2. With jobs idle, verify backup permissions, the version in Settings → About, login, hotspot, GPIO, a Kiwix article and a map. Check that the existing files and drive selections survived. Test the stock v1.0.0 Nginx migration separately.
3. Exercise a failed health check on a disposable installation. Verify the old checkout, Nginx site, settings, web files and portal return. Keep private backups off public issues.
4. Include the approved candidate release notes in the GitHub release. Once published, run the README command on a spare installation and confirm a second run reports the current version.

## Browser updates on v1.0.2 and later

On a spare Pi with an earlier browser-capable release, verify that **Settings → System → Software Updates** has daily checks off initially. Check once online, then offline. Confirm that the saved notes remain visible and a failed check prevents installation. Check again online, cancel once and verify the Pi still runs the earlier release. Confirm a running transfer blocks installation. With jobs idle, install the approved version and watch the independent service with `sudo journalctl -fu preppercache-software-update.service`. Confirm reconnection, admin login, the installed version, and retained content and settings. Repeat with password protection off. Check a failed deployment and a successful rollback on a disposable card.

## Fresh Pi Setup

1. Clone the repository on the Pi:
   ```bash
   git clone <repo-url> preppercache
   cd preppercache
   ```
2. Create the local runtime config:
   ```bash
   cp config/preppercache.env.example config/preppercache.env
   ```
3. Set the important values in `config/preppercache.env`:
   - `PREPPERCACHE_HOSTNAME`
   - `PREPPERCACHE_WIKIPEDIA_OPTION`
   - `PREPPERCACHE_ZIM_MODE`
   - `PREPPERCACHE_AP_ENABLED`
   - AP SSID/passphrase if AP mode will be tested

## Base Install

1. Run the installer:
   ```bash
   sudo ./scripts/install_preppercache.sh
   ```
2. Confirm core services are healthy:
   ```bash
   systemctl status preppercache-portal.service --no-pager
   systemctl status preppercache-kiwix.service --no-pager
   systemctl status nginx --no-pager
   ```

## Browser Validation

1. Open the main site:
   - `http://<pi-ip>/`
   - or `http://preppercache.local/` if mDNS resolves
2. Complete setup in the browser.
3. Click **Complete Setup**.
4. Confirm the dashboard becomes the default homepage after setup.

## Route Checks

Verify these locations:

- `/`
- `/admin/`
- `/maps/`
- `/kiwix/` serves Kiwix through the main site

## Kiwix Checks

1. Open Kiwix from the dashboard and check the topic filters against the installed archives.
   - On a fresh install, open **Settings → Content → Add Content → Browse Catalog** without internet. Confirm it shows the first-check instruction, and no automatic online request starts.
   - Connect to the internet, select **Check Online Catalog**, wait for results, and verify categories, search, paging, and the last successful check time. Download a small ZIM and confirm it is indexed.
   - Disconnect the WAN while keeping LAN access. Reopen the same page, reload the browser, and restart the Pi. The saved entries, categories, and timestamp should remain. A failed manual refresh must preserve the saved entries and timestamp.
   - Verify downloaded or newer installed editions are marked installed; after removal on a spare library, check the marker changes. Change mirrors and verify the old mirror's entries are not used. Check online again to populate the new mirror's cache.
   - Reconnect and confirm a successful manual refresh updates the timestamp and contents. **Check for Updates** should still explicitly check online for newer editions.
2. Confirm downloaded ZIM files exist:
   ```bash
   ls -lh /library/zims/content
   ```
3. Confirm the Kiwix service is using the expected bind address and port:
   ```bash
   systemctl status preppercache-kiwix.service --no-pager
   ```

## Redesigned Settings regression

- [ ] Open all eight Settings sections from desktop and mobile; check direct links, back/forward, menu Escape, keyboard focus, both themes, and overflow at 320, 390, 768 and 1280 px. Confirm job status collapses without pausing work.
- [ ] Compare dashboard readiness, service status, and storage banners: critical at 5% free or less, warning above 5% through 15%, normal above 15%.
- [ ] Verify both content and map destination choices, catalog download reviews, insufficient-space protection, progress, retry, cancellation, and subsequent offline reading/viewing.
- [ ] On a spare drive only, exercise USB attach/eject, preparation, file upload/download/move/delete, and ZIM import; confirm guarded operations are explicit and other drives are preserved.
- [ ] Check System Date & Time status on real hardware: RTC detection, NTP default enabled on clean install, confirmed manual/client sync with NTP restored to the prior setting. Restore correct time and NTP before proceeding with software-update tests.
- [ ] Test hotspot start/stop on a spare installation with Ethernet fallback, unsaved configuration, connected-client cards, and admin protection.
- [ ] Confirm all Settings links that jump to other sections use matching navigation icons.

## Release publication gate

- [ ] Unit, syntax, web-installer, and browser smoke tests pass.
- [ ] Clean install and supported upgrade/rollback paths pass on disposable media; live smoke checks pass on the candidate.
- [ ] Offline catalog and all redesigned Settings workflows accepted on actual Pi hardware.
- [ ] Agree release version. Update `VERSION`, README install tag and release summary, user-guide stable-release references, and rename or copy the approved notes to `docs/release-<version>.md`.
- [ ] Review intended changes and ensure no runtime files or credentials are committed. Commit, tag with matching VERSION, and run CI against the candidate. Publish only after approval.

## Status And API Checks

1. Confirm the dashboard/admin status areas show:
   - disk usage
   - temperature
   - uptime
   - service health
   - Kiwix target URL
2. Confirm the API endpoints respond:
   ```bash
   curl http://127.0.0.1/api/state
   curl http://127.0.0.1/api/status
   curl http://127.0.0.1/api/apply
   ```

## AP Mode Checks

If AP mode is disabled:

```bash
systemctl status hostapd --no-pager
systemctl status dnsmasq --no-pager
```

Expected result:
- `hostapd` inactive
- `dnsmasq` inactive

If AP mode is enabled:

1. Confirm the AP SSID is visible.
2. Join the Pi directly from another device.
3. Confirm the site and Kiwix are reachable over the AP network.

## Release Notes To Capture

Record these items for each release validation:

- Raspberry Pi model
- OS version
- storage size
- whether AP mode was tested
- whether quick-test or full content mode was used
- any manual recovery steps needed during validation

## Git Hygiene

Do not commit Pi-local runtime files:

- `config/preppercache.env`
- `config/install-profile.env`
- `config/kiwix-zim-urls.txt`

Before finishing:

```bash
git status --short
```

The working tree should be clean or only contain intentionally local runtime changes.
