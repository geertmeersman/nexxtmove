<img src="https://github.com/geertmeersman/nexxtmove/raw/main/custom_components/nexxtmove/brand/logo.png"
     alt="Nexxtmove"
     align="right"
     style="width: 200px; margin-right: 10px;" />

# Nexxtmove for Home Assistant

A Home Assistant integration to monitor your EV charging and manage your charging points via the Nexxtmove platform.

## Features

- ⚡ Charging device & point monitoring
- 📊 Monthly & yearly cost/energy history with built-in chart
- 🔄 Persistent charge session history
- 📍 Residential & work location sensors
- 👤 Profile & company info
- 🃏 Built-in Lovelace card with year chart

---

[![Maintainer](https://img.shields.io/badge/maintainer-Geert%20Meersman-green?style=for-the-badge&logo=github)](https://github.com/geertmeersman)
[![Buy me an Omer](https://img.shields.io/badge/Buy%20me%20an%20Omer-donate-yellow?style=for-the-badge&logo=buymeacoffee)](https://www.buymeacoffee.com/geertmeersman)
[![Discord](https://img.shields.io/discord/1094331679327408320?style=for-the-badge&logo=discord)](https://discord.gg/PTpExQJsWA)

[![MIT License](https://img.shields.io/github/license/geertmeersman/nexxtmove?style=flat-square)](https://github.com/geertmeersman/nexxtmove/blob/master/LICENSE)
[![HACS Default](https://img.shields.io/badge/HACS-Default-41BDF5.svg?style=flat-square)](https://github.com/hacs/integration)

[![Open in HACS](https://my.home-assistant.io/badges/hacs_repository.svg?style=flat-square)](https://my.home-assistant.io/redirect/hacs_repository/?owner=geertmeersman&repository=nexxtmove&category=integration)

[![GitHub Issues](https://img.shields.io/github/issues/geertmeersman/nexxtmove)](https://github.com/geertmeersman/nexxtmove/issues)
[![Resolve Time](http://isitmaintained.com/badge/resolution/geertmeersman/nexxtmove.svg)](http://isitmaintained.com/project/geertmeersman/nexxtmove)
[![Open Issues](http://isitmaintained.com/badge/open/geertmeersman/nexxtmove.svg)](http://isitmaintained.com/project/geertmeersman/nexxtmove)
[![PRs Welcome](https://img.shields.io/badge/PRs-Welcome-brightgreen.svg)](https://github.com/geertmeersman/nexxtmove/pulls)

[![Validation Status](https://github.com/geertmeersman/nexxtmove/actions/workflows/validate.yml/badge.svg)](https://github.com/geertmeersman/nexxtmove/actions/workflows/validate.yml)
[![Python](https://img.shields.io/badge/Python-FFD43B?logo=python)](https://github.com/geertmeersman/nexxtmove/search?l=python)
[![Latest Release](https://img.shields.io/github/v/release/geertmeersman/nexxtmove?logo=github)](https://github.com/geertmeersman/nexxtmove/releases)
[![Downloads (latest release)](https://img.shields.io/github/downloads/geertmeersman/nexxtmove/latest/total)](https://github.com/geertmeersman/nexxtmove/releases/latest)
[![Last Commit](https://img.shields.io/github/last-commit/geertmeersman/nexxtmove)](https://github.com/geertmeersman/nexxtmove/commits)

---

## Table of contents

- [Nexxtmove for Home Assistant](#nexxtmove-for-home-assistant)
  - [Features](#features)
  - [Table of contents](#table-of-contents)
  - [Sensors](#sensors)
  - [How it works](#how-it-works)
  - [Installation](#installation)
    - [Using the Home Assistant Marketplace (recommended)](#using-the-home-assistant-marketplace-recommended)
    - [Manual](#manual)
  - [Lovelace card](#lovelace-card)
  - [Contributions](#contributions)
  - [Troubleshooting](#troubleshooting)
  - [Code origin](#code-origin)
  - [License](#license)

## Sensors

| Platform | Entities |
| --- | --- |
| `sensor` | Profile, company, charging devices & points, monthly/yearly cost & energy history, charge session history, locations |
| `button` | Refresh (triggers immediate data update) |
| `switch` | _(reserved for future use)_ |

→ Full entity reference: [docs/entities.md](docs/entities.md)

## How it works

### Update cycle

The integration polls the Nexxtmove API every **2 hours**. When rate limited, it backs off to every **20 minutes** until the limit clears.

### What gets fetched each update

| Data | Frequency | Notes |
| --- | --- | --- |
| Profile, company, locations | Every update | |
| Charging devices & points | Every update | |
| Recent charge sessions | Every update | Last 20 sessions; merged into persistent store by `csid` |
| Monthly cost & energy | Every update | Derived from persistent charge session store |
| Year graph history (current year) | Once per day | Fetched from graph API; previous years are immutable once stored |
| Year graph history (full, from 2020) | Once, on first run | Only fetched when no history exists yet |

### Refresh button

The **Refresh** button (on the account device) triggers an immediate update outside the normal 2-hour cycle. It also forces a year graph refresh for the current year. Useful after a charging session completes or after a HA restart.

### API rate limit

The Nexxtmove API applies a rate limiter: **burst of 15 requests**, replenished at **1 request per minute**. Each full update uses approximately 8–12 requests depending on the number of devices and charging points. Avoid triggering the refresh button repeatedly in a short time — this will cause a 429 rate limit response and the integration will back off automatically.

→ See also: [docs/troubleshooting.md](docs/troubleshooting.md)

## Installation

### Using the [Home Assistant Marketplace](https://www.home-assistant.io/integrations/marketplace/) (recommended)

**Click on this button:**

[![Open your Home Assistant instance and open the repository inside the Home Assistant Marketplace.](https://my.home-assistant.io/badges/hacs_repository.svg?style=flat-square)](https://my.home-assistant.io/redirect/hacs_repository/?owner=geertmeersman&repository=nexxtmove&category=integration)

**or follow these steps:**

1. Simply search for `Nexxtmove` in the Home Assistant Marketplace and install it easily.
2. Restart Home Assistant
3. Go to **Settings > Devices & Services > Integrations** and add `Nexxtmove`.
4. Enter your Nexxtmove username and password.

### Manual Installation

1. Copy the `custom_components/nexxtmove` directory to `config/custom_components/nexxtmove` in your Home Assistant setup.
2. Restart Home Assistant.
3. Follow steps 3 and 4 from the Marketplace installation.

---

## Lovelace card

The integration ships a built-in Lovelace card that is automatically registered as a resource. No manual installation needed.

![Nexxtmove Device Card](https://raw.githubusercontent.com/geertmeersman/nexxtmove/main/images/screenshots/nexxtmove-device-card.png)

![Nexxtmove Year Card](https://raw.githubusercontent.com/geertmeersman/nexxtmove/main/images/screenshots/nexxtmove-year-card.png)

```yaml
type: custom:nexxtmove-device-card
device_id: <your_device_id>
```

→ Lovelace examples: [docs/lovelace.md](docs/lovelace.md)

→ Screenshots: [docs/screenshots.md](docs/screenshots.md)

---

## Contributions

Contributions are welcome! Please read the [Contribution Guidelines](CONTRIBUTING.md) before submitting a PR.

---

## Troubleshooting

[![Discord](https://img.shields.io/discord/1094331679327408320?style=for-the-badge&logo=discord)](https://discord.gg/PTpExQJsWA)

→ Full troubleshooting guide: [docs/troubleshooting.md](docs/troubleshooting.md)

---

## Code origin

The code of this integration has been written by analysing the calls made by the Nexxtmove mobile application to the Nexxtmove.me platform.

🚨 **Disclaimer:** This project is not affiliated with Nexxtmove.

---

## License

[MIT](LICENSE) © [Geert Meersman](https://github.com/geertmeersman)
