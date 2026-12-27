# `dbms_install`
=========
Builds and installs a database management system from source using the collection's `dbms_install` module. The role installs build dependencies, creates the operating-system service account, and then invokes the custom module.

Supported DBMS values are `postgresql`, `mysql`, and `mariadb`.

Requirements
------------
- A supported Linux distribution with a package manager and systemd where service integration is required.
- Sufficient disk space, memory, and CPU resources to compile the selected DBMS.
- Network access to download source archives.
- The collection's `dbms_install` module.
- The target user must be able to install packages and create system users (`become: true`).

The role currently defines build dependencies for Debian, RedHat, and SUSE families. Package names and build requirements vary by DBMS and distribution.

Role Variables
--------------
| Variable | Default | Description |
|---|---|---|
| `dbms` | `postgresql` | DBMS to build: `postgresql`, `mysql`, or `mariadb`. |
| `dbms_version` | `18.6` | Upstream version to install. |
| `dbmsadmin` | `postgres` | Operating-system account that owns/runs the DBMS instance. |
| `compiler_options` | `[]` | Additional configure/CMake options passed to the build. |
| `cleanup_sources` | `true` | Remove source files after successful installation. |
| `requirements` | Defined per OS family and DBMS | Package lists used to prepare the build environment. Override only when you need distribution-specific adjustments. |

`requirements` is a nested mapping with `common` and DBMS-specific package lists for `Debian`, `RedHat`, and `Suse`.

Dependencies
------------

The role uses the collection's `dbms_install` module. No additional role dependency is declared.

Example Playbook
----------------

```yaml
---
- name: Build PostgreSQL v18.6 from source
  hosts: database
  become: true
  roles:
    - role: skov.infrastructure.dbms_install
      vars:
        compiler_options:
          - --prefix=/opt/postgresql
          - --with-ssl=openssl
          - --with-python
          - --with-systemd
```

MySQL example:

```yaml
- name: Build MySQL from source
  hosts: database
  become: true
  roles:
    - role: skov.infrastructure.dbms_install
      vars:
        dbms: mysql
        dbmsadmin: mysql
        dbms_version: "9.7.4"
        compiler_options:
          - -DCMAKE_INSTALL_PREFIX=/opt/mysql
          - -DWITH_SYSTEMD=ON
          - -DMYSQL_TCP_PORT=3333
```

## Notes and limitations

- This role builds software from source; it is not a package-manager installation role.
- This role installs a new instance and is not intended to update or modify an existing instance.
- Check mode is documented by the module as an instance-detection operation; it should not be treated as a full prediction of every build-side change.
- The current role defaults include build dependencies for Debian, RedHat, and SUSE only. Other OS families are not configured by default.
- The role registers the module result as `dbms_install_result`.


License
-------

BSD

Author Information
------------------

Sergey Kovalev (svkovalyov@gmail.com) tg: @mirage707
