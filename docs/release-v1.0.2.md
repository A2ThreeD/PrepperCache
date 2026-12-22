# PrepperCache v1.0.2

This release adds in-place software updates, clearer progress for large downloads, mobile connection help and a more consistent Kiwix experience.

## Upgrade from v1.0.0 or v1.0.1

Use this command once v1.0.2 is published. Your Pi needs internet access. Leave your content drives connected, finish all downloads and file operations, then close your PrepperCache tabs. Sign in over SSH as the user who installed PrepperCache. Paste this entire line into the Pi’s terminal.

```bash
cd ~/preppercache && git fetch --no-tags https://github.com/A2ThreeD/PrepperCache.git refs/tags/v1.0.2 && updater=$(git show FETCH_HEAD:scripts/upgrade.sh) && bash -c "$updater"
```

If you installed in a different folder, replace `~/preppercache` with that path. Use your Pi password for the sudo prompt. If you enabled the Settings password, enter it when prompted separately. Keep the Pi powered and the SSH window open until the updater finishes.

The command loads the updater from v1.0.2 and installs the **latest stable release**. It backs up the existing software and settings under `/var/backups/preppercache/`, briefly stops the portal and verifies the new version and password protection. A failed deployment triggers automatic rollback. The upgrade keeps Wi-Fi, storage, GPIO, passwords, ZIMs, partial downloads and maps. The backup excludes the large content files. Keep your own copy of irreplaceable data.

Refresh the dashboard, sign in again and check **Settings → About**. If you use the Wi-Fi hotspot, open **Settings → WiFi** and choose **Apply Config** once while connected to the Pi over Ethernet. This reserves the hotspot interface from NetworkManager and starts DHCP and DNS. Open an existing book and map, and check the Kiwix library and reader toolbar appearance. For later upgrades, use **Settings → System → Software Updates** or run `cd ~/preppercache && bash scripts/upgrade.sh` over SSH. See the [upgrade guide](https://github.com/A2ThreeD/PrepperCache#update-an-existing-installation) for SSH and troubleshooting help.

## What changed

- **Software Updates** in **Settings → System** shows the installed version, latest stable release, last successful check and release notes. Choose **Check for Updates**, then **Install Update** and confirm the version. The portal reconnects after installation. Sign back in if prompted. Optional daily checks are off by default and never install software automatically. If the Pi is offline, you can still read the last saved release notes.

- **Large downloads** now show bytes received, speed and estimated time remaining. Installation progress accounts for partial files. Earlier messages remain visible in the log during long transfers.
- **Recovery** retries stalled transfers after five minutes without progress. Network timeouts can trigger earlier retries. The downloader can switch catalog mirrors and checks the ZIM header, size, byte range and overlapping data before resuming.
- **Skip file** lets the remaining downloads finish. Use **Settings → Content → Resume Content Download** to try again later.
- **Connect a phone or tablet** in Settings displays an offline QR code. Choose the Pi’s LAN address, hostname or active hotspot. Join the network before scanning. The mobile troubleshooting guide is available offline at `/mobile.html`.
- **Kiwix appearance** follows the selected portal theme on the library, search and reader interface. Book pages retain the styles supplied by each book. PDF links open in the unsandboxed viewer window to avoid the browser PDF viewer failing inside Kiwix’s sandboxed frame.
- **Wi-Fi hotspot** setup keeps NetworkManager from taking over the AP interface after startup. Applying the configuration again fixes existing installations. The hotspot supplies DHCP and DNS, including `preppercache.local` resolution.
- **Home navigation** no longer repeats the phone and tablet connection panel. The full connection panel remains under Settings.

These changes help diagnose reports of stalled transfers and mobile access problems. Network isolation and device-specific connectivity issues may still require local troubleshooting.
