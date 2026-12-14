# Ansible Infrastructure Collection

Ansible collection for multi-cloud infrastructure management, server provisioning, configuration, and automation.

## Overview

`skoval67.infrastructure` is a collection of Ansible plugins, modules, and roles designed to simplify infrastructure management across multiple cloud providers and server environments.

The collection provides a unified approach to discovering infrastructure resources, managing cloud instances, provisioning servers, installing software, and automating common system administration tasks.

It is designed to support infrastructure automation in heterogeneous environments where resources may be distributed across different cloud providers.

## Features

- **Multi-cloud dynamic inventory** — discover and inventory virtual machines across supported cloud providers.
- **Unified inventory interface** — manage hosts from different providers through a consistent Ansible inventory structure.
- **Server provisioning** — automate initial server configuration and preparation.
- **Software installation** — reusable roles for installing and configuring common infrastructure components.
- **Database management** — tools for installing and configuring database management systems.
- **System administration** — automate routine maintenance and operating system upgrade tasks.

## Collection Contents

### Inventory plugins

Dynamic inventory plugins retrieve virtual machines from supported cloud providers and make them available to Ansible.

| Plugin | Description |
|---|---|
| `selectel` | Dynamic inventory for Selectel cloud infrastructure |
| `yandex_cloud` | Dynamic inventory for Yandex Cloud infrastructure |

The inventory plugins are intended to provide a consistent inventory structure regardless of the underlying cloud provider.

### Modules

| Module | Description |
|---|---|
| `dbms_install` | Installs and configures supported database management systems |

### Roles

| Role | Description |
|---|---|
| `dbms_install` | Database management system installation and configuration |
| `docker_install` | Docker Engine installation and configuration |
| `system_upgrade` | Operating system package updates and upgrades |

The collection may be extended with additional plugins, modules, and roles as infrastructure automation requirements evolve.

## Requirements

- Ansible Core
- Python 3
- Python SDKs required by the corresponding cloud provider inventory plugins

Cloud provider integrations may require additional Python dependencies.

For example:

- Selectel inventory: `openstacksdk`
- Yandex Cloud inventory: `yandexcloud` and its required dependencies

Install the dependencies required by the integrations you intend to use.

## Installation

Install the collection from Ansible Galaxy:

```bash
ansible-galaxy collection install skoval67.infrastructure
```

To install a specific version:

```bash
ansible-galaxy collection install skoval67.infrastructure:1.0.0
```

## Usage

### Dynamic inventory

Use the fully qualified collection name (FQCN) when specifying inventory plugins.

Example inventory source for Selectel:

```yaml
# inventory/selectel.yml
plugin: skoval67.infrastructure.selectel
```

Example inventory source for Yandex Cloud:

```yaml
# inventory/yandex_cloud.yml
plugin: skoval67.infrastructure.yandex_cloud
```

The exact configuration options depend on the selected provider. Refer to the individual plugin documentation for authentication, filtering, and host variable configuration.

List discovered hosts:

```bash
ansible-inventory -i inventory/selectel.yml --list
```

Display the inventory graph:

```bash
ansible-inventory -i inventory/selectel.yml --graph
```

### Using roles

Reference collection roles using their fully qualified names:

```yaml
---
- name: Configure infrastructure servers
  hosts: all
  become: true

  roles:
    - skoval67.infrastructure.system_upgrade
    - skoval67.infrastructure.docker_install
```

Example database installation:

```yaml
---
- name: Install database management system
  hosts: database
  become: true

  roles:
    - skoval67.infrastructure.dbms_install
```

Role variables and supported operating systems are documented in the corresponding role directories.

## Authentication and Credentials

Cloud provider credentials should be configured using the authentication mechanisms supported by the respective provider SDKs and inventory plugins.

Avoid storing passwords, API tokens, private keys, or other sensitive information directly in inventory files or playbooks.

Use Ansible Vault or an external secrets management solution to protect sensitive data.

## Development

Clone the repository:

```bash
git clone https://github.com/skoval67/infrastructure.git
cd infrastructure
