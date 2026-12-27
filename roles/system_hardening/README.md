# `system_hardening`

Applies a basic SSH hardening profile and installs/configures Fail2Ban. The role disables SSH password authentication and root SSH login, enables public-key authentication, disables keyboard-interactive authentication, and enables the Fail2Ban service.

Requirements
------------
- Linux host with a supported package family.
- `become: true`.
- An existing, working SSH public-key authentication path before disabling password authentication.
- The current package mapping supports Debian and RedHat families.

Role Variables
--------------
| Variable | Default | Description |
|---|---|---|
| `fail2ban_ignoreips` | `['127.0.0.1/8', '::1']` | Addresses/networks excluded from Fail2Ban bans. |
| `fail2ban_services` | SSH jail | List of Fail2Ban jail definitions. Each item requires `name`; other keys are rendered as jail options. |
| `sshd_config` | `/etc/ssh/sshd_config` | SSH daemon configuration file modified by the role. |
| `needed` | Debian/RedHat package mappings | Packages installed by OS family. |

Default jail:

```yaml
fail2ban_services:
  - name: sshd
    enabled: true
    port: 22
    backend: systemd
```

Default packages:

```yaml
needed:
  Debian:
    - fail2ban
    - nmap
    - net-tools
  RedHat:
    - fail2ban
    - nmap
    - net-tools
    - bind-utils
```

Example Playbook
----------------

```yaml
---
- name: Apply baseline SSH and Fail2Ban hardening
  hosts: linux_servers
  become: true
  roles:
    - role: skov.infrastructure.system_hardening
      vars:
        fail2ban_ignoreips:
          - 127.0.0.1/8
          - ::1
          - 10.20.0.0/16
```

License
-------

MIT-0

Author Information
------------------

Sergey Kovalev (svkovalyov@gmail.com) tg: @mirage707
