# PrepperCache

![PrepperCache](images/preppercache-blue.png)

PrepperCache turns a Raspberry Pi into an offline library and map server for a home, community, or field network. It serves downloaded reference material through Kiwix and provides offline maps from a local dashboard.

## What it does

- Browse offline reference books and encyclopedias in Kiwix.
- Install curated content sets or choose additional ZIM files.
- Download and manage offline country and U.S. regional maps.
- Manage storage, Wi-Fi access, software updates, and optional GPIO accessories in Settings.
- Connect over a local network or the Pi’s optional Wi-Fi hotspot.

## Current release

The latest stable release is **v1.1.0**. It introduces redesigned Settings, offline readiness checks, a saved content catalog, date and time controls, and a more cohesive setup and download experience. See the [v1.1.0 release notes](docs/release-v1.1.0.md) for the complete list.

## Install

You need a Raspberry Pi 4, Raspberry Pi OS Lite (64-bit), networking, and a microSD card. A 128 GB card is recommended for the base system and starter library.

1. Write Raspberry Pi OS Lite (64-bit) with [Raspberry Pi Imager](https://www.raspberrypi.com/software/). Set the hostname to `preppercache`, create a username and password, configure networking, and enable SSH.
2. Connect to the Pi over SSH:

   ```bash
   ssh <your-username>@preppercache.local
   ```

   Update the system and install Git on the Pi:

   ```bash
   sudo apt update && sudo apt full-upgrade -y && sudo apt install -y git
   ```

   Reboot if prompted, then reconnect over SSH.
3. Clone and install PrepperCache:

   ```bash
   git clone --branch v1.1.0 https://github.com/A2ThreeD/PrepperCache.git preppercache
   cd preppercache
   sudo bash scripts/install_preppercache.sh
   ```
4. Open [http://preppercache.local](http://preppercache.local) or the Pi’s IP address and complete setup.

## Update

Finish active downloads and map jobs first, and give the Pi internet access. From v1.0.2 onward, use **Settings → System → Software Updates**, or connect over SSH and run:

```bash
cd ~/preppercache && bash scripts/upgrade.sh
```

The updater installs the latest stable release and preserves downloaded ZIM files and maps. For v1.0.0 and v1.0.1, see the [detailed update instructions](docs/user-guide.md#update-an-existing-installation).

## More information

- [Expanded setup and user guide](docs/user-guide.md)
- [Architecture](docs/architecture.md)
- [GPIO accessories](docs/gpio.md)
- [Release checklist](docs/release-checklist.md)
- [Latest release](https://github.com/A2ThreeD/PrepperCache/releases/latest)
- [Report a problem or request an enhancement](https://github.com/A2ThreeD/PrepperCache/issues)

## License

PrepperCache’s original code and documentation are available under the [MIT License](LICENSE). Third-party software, datasets, and downloaded content retain their own licenses.
