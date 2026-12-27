# `l2tp_ipsec_server`

Installs and configures an L2TP/IPsec VPN server using `xl2tpd` and StrongSwan. The role renders IPsec, xl2tpd, PPP, and CHAP configuration files and enables the related services.

Requirements
------------

- Debian/Ubuntu host with `apt`.
- `become: true`.
- A reachable server address in `ansible_host` (used in the generated IPsec secrets file).
- UDP ports `500`, `4500`, and `1701` allowed through upstream firewalls/security groups.
- IP forwarding and any required NAT/routing configured for the VPN clients outside this role.

Role Variables
--------------

| Variable | Default | Description |
|---|---|---|
| `l2tp_ipsec_PSK` | `pre_shared_key` | IPsec pre-shared key. Override with a strong secret and protect it with Ansible Vault. |
| `l2tp_ipsec_mtu` | `1410` | PPP MTU. |
| `l2tp_ipsec_mru` | `1410` | PPP MRU. |
| `l2tp_ipsec_server_local_ip` | `192.168.1.1` | VPN server-side address for the client tunnel. |
| `l2tp_ipsec_server_ip_range` | `192.168.1.128-192.168.1.254` | Address range assigned to VPN clients. |
| `l2tp_ipsec_server_dns` | `['8.8.8.8', '4.4.4.4']` | DNS servers pushed to VPN clients. |
| `l2tp_ipsec_server_users` | `[]` | VPN users; each item supports `username`, `password`, and optional `ipaddress`. |
| `l2tp_ipsec_server_packages` | `xl2tpd`, `strongswan-starter` | Packages installed and services managed by the role. |
| `config_files` | Defined in defaults | Template-to-destination mapping for configuration files. |

Example Playbook
----------------

```yaml
---
- name: Configure L2TP/IPsec VPN
  hosts: vpn_servers
  become: true
  vars:
    l2tp_ipsec_PSK: "{{ vault_l2tp_ipsec_psk }}"
    l2tp_ipsec_server_local_ip: 10.0.0.1
    l2tp_ipsec_server_ip_range: 10.0.0.11-10.0.0.29
    l2tp_ipsec_server_dns:
      - 1.1.1.1
      - 9.9.9.9
    l2tp_ipsec_server_users:
      - username: vpnuser
        password: "{{ vault_vpnuser_password }}"
        ipaddress: 10.0.0.11
  roles:
    - skov.infrastructure.l2tp_ipsec_server
```

## Security notes

- The default PSK is a placeholder and must be replaced.
- The role writes generated configuration files with mode `0600`.

License
-------

MIT-0

Author Information
------------------

Sergey Kovalev (svkovalyov@gmail.com) tg: @mirage707
