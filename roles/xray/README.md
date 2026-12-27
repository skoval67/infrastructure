# `xray`

Installs Xray-core from its upstream GitHub release archive, creates a dedicated service account, deploys the server configuration and systemd unit, configures log rotation, and applies an iptables rules file.

The role also renders a client configuration for display through the `clntcfg` tag.

Requirements
------------
- Linux host using systemd.
- `become: true`.
- `unzip`, `iptables`, and `logrotate` packages available for the target OS (except that package installation is skipped for Gentoo).
- Network access to GitHub releases.
- Review of the firewall impact before deployment: the generated ruleset sets default `INPUT` and `FORWARD` policies to `DROP`.

Role Variables
--------------
| Variable | Default | Description |
|---|---|---|
| `INSTALL_VERSION` | `v26.2.6` | Xray-core release tag to download. |
| `XrayServerIP` | `{{ ansible_host }}` | Address placed in the generated client configuration. |
| `id` | Empty string | Client UUID. |
| `publicKey` | Empty string | Reality public key used by the client configuration. |
| `privateKey` | Empty string | Defined default; inspect the server template to determine where it is used. |
| `serverName` | `google.com` | Reality server name/SNI used in client configuration. |
| `short_ids` | `[]` | Reality short IDs; the client template uses the first item or an empty string. |
| `AllowedIPs` | `[]` | Source subnets allowed to connect to TCP port 443 through the generated `XRAY_CHAIN`. |
| `requirements` | `unzip`, `iptables`, `logrotate` | Packages installed on non-Gentoo hosts. |

Example Playbook
----------------

```yaml
---
- name: Configure Xray server
  hosts: xray_servers
  become: true
  roles:
    - role: skov.infrastructure.xray
      vars:
        INSTALL_VERSION: v26.12.22
        id: "{{ vault_xray_client_uuid }}"
        publicKey: "{{ vault_xray_reality_public_key }}"
        privateKey: "{{ vault_xray_reality_private_key }}"
        serverName: example.com
        short_ids:
          - "{{ vault_xray_short_id }}"
        AllowedIPs:
          - 198.51.100.0/24
```

Display the rendered client configuration:

```bash
ansible-playbook site.yml --tags clntcfg
```

## Notes and limitations

- The current `iptables.rules.j2` template sets `INPUT` and `FORWARD` default policies to `DROP`, allows loopback, established/related traffic, ICMP, SSH on TCP/22, and configured source ranges to TCP/443.
- The download URL is currently hard-coded to `Xray-linux-64.zip`; the role is not architecture-selectable.
- `AllowedIPs` defaults to an empty list, so no source subnets are added to the custom chain by default.

License
-------

MIT-0

Author Information
------------------

Sergey Kovalev (svkovalyov@gmail.com) tg: @mirage707
