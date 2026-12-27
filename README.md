Ansible Infrastructure Collection
`svkov.infrastructure` is an Ansible collection for multi-cloud inventory, Linux server provisioning, infrastructure service deployment, and routine system administration.
The collection combines dynamic inventory plugins, lookup plugins, a custom database installation module, and reusable roles.
Contents
Dynamic inventory plugins
Plugin FQCN	Provider	Purpose
`svkov.infrastructure.selectel`	Selectel	Discover virtual machines in Selectel projects.
`svkov.infrastructure.cloudru`	Cloud.ru	Discover compute instances through the Cloud.ru VM API.
`svkov.infrastructure.yacloud`	Yandex Cloud	Discover compute instances in Yandex Cloud.
`svkov.infrastructure.mws`	MWS	Discover virtual machines through the MWS API.
Inventory plugin options and provider-specific authentication are documented in each plugin's `DOCUMENTATION` string. Use the plugin's actual FQCN and a supported inventory source filename.
Lookup plugins
Lookup plugin	Purpose
`svkov.infrastructure.passwork`	Retrieve/decrypt secrets from Passwork.
`svkov.infrastructure.crypto`	Cryptographic helper lookup functionality.
`svkov.infrastructure.base32`	Base32 helper lookup functionality.
Consult the plugin documentation for required parameters and Python dependencies. Treat lookup results as secrets and avoid printing them.
Modules
Module FQCN	Purpose
`svkov.infrastructure.dbms\_install`	Build and install PostgreSQL, MySQL, or MariaDB from source.
The module installs a new DBMS instance; it is not intended to upgrade or modify an existing installation.
Roles
Role FQCN	Description
`svkov.infrastructure.dbms\_install`	Install build dependencies and invoke the custom DBMS installation module.
`svkov.infrastructure.docker\_install`	Install Docker Engine, containerd, Buildx, and Compose plugin; optionally initialize Swarm.
`svkov.infrastructure.l2tp\_ipsec\_server`	Configure an L2TP/IPsec VPN server using StrongSwan and xl2tpd.
`svkov.infrastructure.loadbalancer`	Configure HAProxy for Kubernetes API and ingress NodePort traffic.
`svkov.infrastructure.system\_hardening`	Apply SSH hardening and configure Fail2Ban.
`svkov.infrastructure.system\_upgrade`	Upgrade packages on supported Linux distributions.
`svkov.infrastructure.vaultwarden`	Deploy Vaultwarden and Traefik with Docker Compose.
`svkov.infrastructure.xray`	Install and configure Xray-core and its firewall rules.
Each role directory contains a `README.md` with variables, requirements, examples, and implementation notes.
Requirements
Ansible Core. The collection runtime metadata declares Ansible Core `>=2.15`.
Python 3 on the controller.
Provider-specific Python libraries for the inventory plugins you use.
Additional Ansible collections:
`ansible.posix` for `loadbalancer`.
`community.docker` for Docker Swarm and Docker Compose tasks.
Some integrations require Python packages such as `requests`, `backoff`, `grpcio`, `PyYAML`, and `cryptography`. Install only the dependencies required by the plugins and providers you use. Check the plugin documentation and provider SDK requirements for the current supported versions.
Installation
Install from Ansible Galaxy:
```bash
ansible-galaxy collection install svkov.infrastructure
```
Install the repository version locally for development:
```bash
ansible-galaxy collection build
ansible-galaxy collection install svkov-infrastructure-\*.tar.gz --force
```
Install the collection dependencies:
```bash
ansible-galaxy collection install ansible.posix community.docker
```
Usage
Use a collection role
```yaml
---
- name: Prepare Linux hosts
  hosts: linux\_servers
  become: true
  roles:
    - svkov.infrastructure.system\_upgrade
    - svkov.infrastructure.system\_hardening
```
Use the DBMS module
```yaml
---
- name: Install PostgreSQL from source
  hosts: database
  become: true
  tasks:
    - name: Install PostgreSQL
      svkov.infrastructure.dbms\_install:
        dbms: postgresql
        dbmsadmin: postgres
        dbms\_version: "18.6"
        compiler\_options:
          - --prefix=/opt/postgresql
          - --with-ssl=openssl
          - --with-systemd
        cleanup\_sources: true
```
Use a dynamic inventory source
Example Selectel inventory source:
```yaml
# inventory/selectel.yml
plugin: svkov.infrastructure.selectel
```
Example Yandex Cloud inventory source:
```yaml
# inventory/yacloud.yml
plugin: svkov.infrastructure.yacloud
```
Inspect the available inventory options in the plugin documentation before adding authentication and filters. Then query the inventory:
```bash
ansible-inventory -i inventory/selectel.yml --list
ansible-inventory -i inventory/selectel.yml --graph
```
Security
Store API tokens, passwords, private keys, VPN PSKs, and application admin tokens in Ansible Vault or an external secrets manager.
Avoid committing real credentials to inventory files, role defaults, examples, or CI variables without appropriate secret protection.
Review firewall-changing roles before applying them to remote hosts.
Test SSH hardening and firewall changes on a non-production host and maintain an out-of-band recovery path.
Treat rendered client configurations and lookup results as sensitive output.
Development
Clone the repository:
```bash
git clone https://github.com/skoval67/infrastructure.git
cd infrastructure
```
Build the collection artifact:
```bash
ansible-galaxy collection build
```
Run syntax checks against your playbooks and inventory sources:
```bash
ansible-playbook --syntax-check site.yml
ansible-inventory -i inventory/ --list
```
Run `ansible-lint` and tests in CI before publishing a release. Provider inventory plugins should be tested with mocked API responses or non-production accounts.
Compatibility and implementation notes
The collection contains provider-specific inventory plugins; not every plugin is usable without its provider credentials and Python dependencies.
The `loadbalancer` role currently configures HAProxy. Keepalived-related tasks are present but commented out.
The `l2tp\_ipsec\_server` role currently uses `apt` and is intended for Debian-family systems.
The `docker\_install` role currently defines repository setup for Debian and RedHat families.
The `system\_hardening` role currently defines package mappings for Debian and RedHat families.
The `system\_upgrade` role includes task files for Alpine, Archlinux, Debian, Gentoo, RedHat, SUSE, and Void.
Review each role README for its current defaults and operational warnings.
License
See `galaxy.yml` and the source-file license headers. Ensure the repository's license declaration and all included content are consistent before publishing.