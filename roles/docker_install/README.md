# `docker_install`
Installs Docker Engine, containerd, Docker Buildx, and the Docker Compose plugin, writes the Docker daemon configuration, and enables the Docker service. Optionally initializes a Docker Swarm.

Requirements
------------
- `become: true`.
- Debian-family or RedHat-family Linux host.
- A supported architecture and distribution release for the official Docker package repository.
- `community.docker` collection when Docker Swarm initialization is enabled.

Role Variables
--------------
| Variable | Default | Description |
|---|---|---|
| `docker_log_max_file` | `5` | Maximum number of JSON log files retained by Docker. |
| `docker_log_max_size` | `50m` | Maximum size of an individual Docker JSON log file. |
| `requirements` | See below | Prerequisite packages by OS family. |
| `dpackages` | See below | Docker CE package list | Docker packages installed by the role. |
| `ifname` | `eth0` | Interface/address passed to `docker_swarm` as `advertise_addr` when initializing Swarm. |
| `init_swarm` | `false` | Initialize a new Swarm. |

Default prerequisite packages:

```yaml
requirements:
  Debian:
    - ca-certificates
    - curl
  RedHat:
    - dnf-plugins-core
```

Default Docker packages:

```yaml
dpackages:
  - docker-ce
  - docker-ce-cli
  - containerd.io
  - docker-buildx-plugin
  - docker-compose-plugin
```

Dependencies
------------

- `community.docker` is required for the `community.docker.docker_swarm` module when `init_swarm: true`.

Example Playbook
----------------

```yaml
---
- name: Install Docker
  hosts: docker_hosts
  become: true
  roles:
    - role: skov.infrastructure.docker_install
      vars:
        docker_log_max_file: 6
        docker_log_max_size: 100m
```

Initialize a Swarm on the selected host:

```yaml
- name: Initialize Docker Swarm
  hosts: swarm_managers
  become: true
  roles:
    - role: skov.infrastructure.docker_install
      vars:
        init_swarm: true
        ifname: ens4
```

## Notes and limitations

- The current repository configuration adds Docker's Debian repository for Debian-family hosts and the CentOS Docker repository for RedHat-family hosts.
- The Debian repository URL and architecture are currently hard-coded in the task file. Verify the target distribution and architecture before using this role on Ubuntu or non-amd64 hosts.
- The role indexes `requirements` by `ansible_facts.os_family`; unsupported families need an explicit mapping.
- The daemon configuration sets the `json-file` logging driver and enables `live-restore`.
- The Swarm task is optional and runs once per play.


License
-------

MIT-0

Author Information
------------------

Sergey Kovalev (svkovalyov@gmail.com) tg: @mirage707
