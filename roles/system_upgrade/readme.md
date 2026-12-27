# `system_upgrade`

Updates installed packages using the native package-management tools for the detected Linux distribution family. Distribution-specific tasks are included from `tasks/main.yml`.

## Supported OS families

The role currently contains task files for:

- Alpine
- Archlinux
- Debian
- Gentoo
- RedHat
- Suse
- Void

The actual package-manager commands and reboot detection differ by family.

Requirements
------------

- A supported Linux distribution listed above.
- `become: true`.
- Working package repositories and network access.
- Upgrades can restart services and may require a reboot.

Role Variables
--------------

| Variable | Default | Description |
|---|---|---|
| `osupgrade_reboot` | `false` (fallback in task) | Whether to perform the final role-level reboot after the distribution-specific update tasks. |

Debian and RedHat task files also contain their own reboot checks and can reboot automatically when a kernel/system update indicates that a reboot is required. Therefore, `osupgrade_reboot: false` does not suppress those distribution-specific reboots in the current implementation.

Example Playbook
----------------

```yaml
---
- name: Upgrade Linux servers
  hosts: linux_servers
  become: true
  serial: 1
  roles:
    - role: skov.infrastructure.system_upgrade
      vars:
        osupgrade_reboot: true
```

## Notes and limitations

- The role invokes package-manager commands and, for some distributions, raw `command` tasks.
- Gentoo performs repository synchronization, world updates, and dependency cleanup.
- Archlinux and Void remove orphaned packages.
- Debian performs a full upgrade and autoremove/autoclean.
- RedHat uses `needs-restarting` to detect reboot requirements.
- Suse and Alpine perform package upgrades and cache cleanup.

License
-------

MIT-0

Author Information
------------------

Sergey Kovalev (svkovalyov@gmail.com) tg: @mirage707
