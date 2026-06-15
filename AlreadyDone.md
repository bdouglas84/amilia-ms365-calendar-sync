# Server Configuration Summary: Amilia Sync Project

## 1. Hyper-V Infrastructure

- **Generation 2 VM:** Configured the VM to use modern UEFI architecture.
- **Secure Boot:** Changed the security template to **Microsoft UEFI Certificate Authority** so the Ubuntu ISO could boot properly.
- **Hardware Cleanup:** Ejected the virtual installation ISO (changing the DVD drive media to "None") to stop the kernel from spamming `sr0` I/O read errors in the terminal.

## 2. OS & Networking

- **OS Installed:** Ubuntu Server 22.04 LTS with OpenSSH enabled.
- **Static IP Configured:** Switched from DHCP to a static IP using Netplan. Successfully navigated the strict YAML spacing requirements (2 spaces, no tabs) and applied the `/24` CIDR prefix.

## 3. System Prep & Security

- **Package Updates:** Updated the base system and successfully cleared the `needrestart` prompts to ensure all background daemons are using the newest libraries.
- **Python 3.11 Integration:** Added the Deadsnakes PPA repository to safely install Python 3.11 alongside the system's default Python 3.10.
- **Service Account:** Created a dedicated, restricted `amilia` user account to run the sync job securely without `sudo` privileges.

## 4. Application Environment

- **Directory Structure:** Created the `/opt/amilia-sync` home directory, assigned ownership to the `amilia` user, and built out the `data`, `logs`, `amilia_calendar`, and `tests` subfolders.
- **Virtual Environment:** Created a fully isolated Python 3.11 `.venv`.
- **Dependencies:** Installed the core libraries defined in the plan (`pydantic`, `msal`, `requests`, `python-dotenv`) and development/testing tools (`pytest`, `pytest-mock`, `ruff`).
