# `vaultwarden`

Deploys Vaultwarden behind Traefik using Docker Compose. The generated Compose project contains Traefik, automatic HTTP-to-HTTPS redirection, and an ACME HTTP challenge configuration for Let's Encrypt.

Requirements
------------
- Linux host with Docker Engine and the Docker Compose v2 plugin already installed.
- `become: true` if the target user requires privilege escalation to manage the project directory or Docker.
- Public DNS for `vault_domain` pointing to the server.
- Inbound TCP ports `80` and `443` reachable from the Internet.
- A valid email address for ACME registration.

Role Variables
--------------
| Variable | Default | Description |
|---|---|---|
| `work_dir` | `/opt/vaultwarden` | Directory containing the Compose project and persistent data. |
| `admin_email` | Undefined | Email address supplied to the Traefik ACME resolver. |
| `vault_domain` | Undefined | Public hostname used in Vaultwarden's `DOMAIN` setting and Traefik routing rule. |
| `vault_token` | Undefined | Vaultwarden admin token. Store it in Ansible Vault or an external secret manager. |

`admin_email`, `vault_domain`, and `vault_token` must be supplied by the playbook or inventory.

Dependencies
------------

- Docker Engine and Docker Compose v2 must already be installed.
- `community.docker` collection for `community.docker.docker_compose_v2`.

Example Playbook
----------------

```yaml
---
- name: Deploy Vaultwarden
  hosts: password_manager
  become: true
  roles:
    - role: skov.infrastructure.vaultwarden
      vars:
        work_dir: /opt/vaultwarden
        admin_email: admin@example.net
        vault_domain: vault.example.net
        vault_token: "{{ vault_vaultwarden_admin_token }}"
```

## Notes and limitations

- The role creates `{{ work_dir }}/.vw-data`, `acme.json`, and `docker-compose.yaml`, then invokes `community.docker.docker_compose_v2`.
- The Compose template currently uses `vaultwarden/server:latest` and `traefik:v3.8`.
- The template currently sets `SIGNUPS_ALLOWED: "true"`. Review whether open registration is appropriate before exposing the service publicly.
- The role mounts the Docker socket read-only into Traefik. A read-only socket mount does not by itself make access to the Docker API harmless; protect the host and Docker daemon.
- The `acme.json` file is created with mode `0600`.

License
-------

MIT-0

Author Information
------------------

Sergey Kovalev (svkovalyov@gmail.com) tg: @mirage707
