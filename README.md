# Ansible Infrastructure Collection

`skov.infrastructure` is an Ansible collection for multi-cloud inventory, Linux server provisioning, infrastructure service deployment, and routine system administration.

The collection combines dynamic inventory plugins, lookup plugins, a custom database installation module, and reusable roles.

## Contents

### Dynamic inventory plugins

| Plugin FQCN | Provider | Purpose |
|---|---|---|
| `skov.infrastructure.selectel` | Selectel | Discover virtual machines in Selectel projects. |
| `skov.infrastructure.cloudru` | Cloud.ru | Discover compute instances through the Cloud.ru VM API. |
| `skov.infrastructure.yacloud` | Yandex Cloud | Discover compute instances in Yandex Cloud. |
| `skov.infrastructure.mws` | MWS | Discover virtual machines through the MWS API. |

Inventory plugin options and provider-specific authentication are documented in each plugin's `DOCUMENTATION` string. Use the plugin's actual FQCN and a supported inventory source filename (i.e. `ansible-doc -t inventory svkov.infrastructure.selectel`).

### Lookup plugins

| Lookup plugin | Purpose |
|---|---|
| `skov.infrastructure.passwork` | Retrieve/decrypt secrets from Passwork. |

Consult the plugin documentation for required parameters and Python dependencies (`ansible-doc -t lookup skov.infrastructure.passwork`).

### Modules

| Module FQCN | Purpose |
|---|---|
| `skov.infrastructure.dbms_install` | Build and install PostgreSQL, MySQL, or MariaDB from source. |

The module installs a new DBMS instance; it is not intended to upgrade or modify an existing installation (`ansible-doc -t module skov.infrastructure.dbms_install`).

### Roles

| Role FQCN | Description |
|---|---|
| `skov.infrastructure.dbms_install` | Install build dependencies and invoke the custom DBMS installation module. |
| `skov.infrastructure.docker_install` | Install Docker Engine, containerd, Buildx, and Compose plugin; optionally initialize Swarm. |
| `skov.infrastructure.l2tp_ipsec_server` | Configure an L2TP/IPsec VPN server using StrongSwan and xl2tpd. |
| `skov.infrastructure.loadbalancer` | Configure HAProxy for Kubernetes API and ingress NodePort traffic. |
| `skov.infrastructure.system_hardening` | Apply SSH hardening and configure Fail2Ban. |
| `skov.infrastructure.system_upgrade` | Upgrade packages on supported Linux distributions. |
| `skov.infrastructure.vaultwarden` | Deploy Vaultwarden and Traefik with Docker Compose. |
| `skov.infrastructure.xray` | Install and configure Xray-core and its firewall rules. |

Each role directory contains a `README.md` with variables, requirements, examples, and implementation notes.

## Requirements

- Ansible Core. The collection runtime metadata declares Ansible Core `>=2.15`.
- Python 3 on the controller.
- Provider-specific Python libraries for the inventory plugins you use.
- Additional Ansible collections:
  - `ansible.posix` for `loadbalancer`.
  - `community.docker` for Docker Swarm and Docker Compose tasks.

Some integrations require Python packages such as `requests`, `backoff`, `grpcio`, `PyYAML`, and `cryptography`. Install only the dependencies required by the plugins and providers you use. Check the plugin documentation and provider SDK requirements for the current supported versions.

## Installation

Install from Ansible Galaxy:

```bash
ansible-galaxy collection install skov.infrastructure
```

Install the collection dependencies:

```bash
ansible-galaxy collection install ansible.posix community.docker
```

## Usage

### Use a collection role

```yaml
---
- name: Prepare Linux hosts
  hosts: linux_servers
  become: true
  roles:
    - skov.infrastructure.system_upgrade
    - skov.infrastructure.system_hardening
```

### Use the DBMS module

```yaml
---
- name: Install PostgreSQL from source
  hosts: database
  become: true
  tasks:
    - name: Install PostgreSQL
      skov.infrastructure.dbms_install:
        compiler_options:
          - --prefix=/opt/postgresql
          - --with-ssl=openssl
          - --with-systemd
```

### Use a dynamic inventory source

Example Selectel inventory source:

```yaml
# inventory/hosts.selectel.yml
plugin: skov.infrastructure.selectel
```

Example Yandex Cloud inventory source:

```yaml
# inventory/hosts.yc.yml
plugin: skov.infrastructure.yacloud
```

Inspect the available inventory options in the plugin documentation before adding authentication and filters. Then query the inventory:

```bash
ansible-inventory -i inventory/hosts.selectel.yml --list
ansible-inventory -i inventory/hosts.yc.yml --graph
```

## Security

- Store API tokens, passwords, private keys, VPN PSKs, and application admin tokens in Ansible Vault or an external secrets manager.
- Review firewall-changing roles before applying them to remote hosts.
- Test SSH hardening and firewall changes on a non-production host and maintain an out-of-band recovery path.
- Treat rendered client configurations and lookup results as sensitive output.

## Compatibility and implementation notes

- The collection contains provider-specific inventory plugins; not every plugin is usable without its provider credentials and Python dependencies.
- The `loadbalancer` role currently configures HAProxy. Keepalived-related tasks are present but commented out.
- The `l2tp_ipsec_server` role currently uses `apt` and is intended for Debian-family systems.
- The `docker_install` role currently defines repository setup for Debian and RedHat families.
- The `system_hardening` role currently defines package mappings for Debian and RedHat families.
- The `system_upgrade` role includes task files for Alpine, Archlinux, Debian, Gentoo, RedHat, SUSE, and Void.
- Review each role README for its current defaults and operational warnings.

## License

See `galaxy.yml` and the source-file license headers.
