#!/usr/bin/python

# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

DOCUMENTATION = r'''
---
module: dbms_install
short_description: Install a new database management system (DBMS) instance on a remote host.
version_added: "1.0.0"
description:
    - This module is designed for installing a new database management system (DBMS) instance on a remote host from source code.
    - It is not intended for updating or modifying an existing DBMS instance.
    - The module supports a check mode; in this mode, it identifies the DBMS type, version, owner, TCP port and installation directory.
    - The module operates under the assumption that all necessary dependencies are already installed and that the DBMS owner has been created.
options:
    dbms:
        description: DBMS to install
        required: false
        choices: ['postgresql', 'mysql', 'mariadb']
        default: postgresql
        type: str
    dbmsadmin:
        description: The OS user under whose account the DBMS will be launched
        required: false
        default: postgres
        type: str
    dbms_version:
        description: DBMS version to install
        required: true
        type: str
    compiler_options:
        description: Compiler options for building source code
        required: false
        type: list
        elements: str
        default: []
    cleanup_sources:
        description: Delete source files after successful installation
        required: false
        type: bool
        default: True
author:
    - "Sergey Kovalev (svkovalyov@gmail.com) tg: @mirage707"
'''

EXAMPLES = r'''
- name: Install Postgresql v18.6 under /opt/postgresql directory with support for SSL (encrypted) connections, PL/Python server-side language and systemd service notifications.
  dbms_install:
    dbms_version: 18.6
    compiler_options:
      - --prefix=/opt/postgresql
      - --with-ssl=openssl
      - --with-python
      - --with-systemd

- name: Install MySQL 9.7.4 from source under /opt/mysql with TCP port 3333
  dbms_install:
    dbms: mysql
    dbmsadmin: mysql
    dbms_version: 9.7.4
    compiler_options:
      - -DCMAKE_INSTALL_PREFIX=/opt/mysql
      - -DWITH_SYSTEMD=ON
      - -DMYSQL_UNIX_ADDR=/run/mysqld/mysqld.sock
      - -DMYSQLX_UNIX_ADDR=/run/mysqld/mysqlx.sock
      - -DWITH_ROUTER=OFF
      - -DMYSQL_TCP_PORT=3333

- name: Install Mariadb 11.8.5 from source
  dbms_install:
    dbms: mariadb
    dbmsadmin: mysql
    dbms_version: 11.8.5
'''

RETURN = r'''
instances:
    description:
        - List of detected DBMS instances.
        - Returned in check mode.
    type: list
    elements: dict
    returned: when check_mode
    contains:
        pid:
            description: Process ID of the instance.
            type: int
            returned: always
        os_user:
            description: Operating system user running instance.
            type: str
            returned: always
        version:
            description: Version of the detected DBMS
            type: str
            returned: always
        port:
            description: TCP port of the detected DBMS
            type: int
            returned: always
        install_dir:
            description: The directory in which the DBMS is located
            type: str
            returned: always
        data_directory:
            description: Directory containing DBMS data files
            type: str
            returned: always
        config_file:
            description: Config file
            type: str
            returned: always
        listen_addresses:
            description: Listen address
            type: str
            returned: always
        unix_socket_directories:
            description: Unix socket directories
            type: str
            returned: always
        service_name:
            description: Systemd service name
            type: str
            returned: always
install_dir:
    description: DBMS installation directory.
    type: str
    returned: on successful installation
    sample: /opt/postgresql
'''


from ansible.module_utils.basic import AnsibleModule
from re import search, escape, subn, MULTILINE
import os
import json
from pwd import getpwnam, getpwuid
from grp import getgrgid
from pathlib import Path


class Installer:
    def __init__(self, module):
        self._module = module
        self._version = self._module.params['dbms_version']
        self._dbms = self._module.params['dbms']
        self._dbmsadmin = self._module.params['dbmsadmin']
        self._options = self._module.params['compiler_options']
        self._cleanup_sources = self._module.params['cleanup_sources']
        self._os_family = self.detect_os()
        self._source_dir = None
        self._archive = None
        self._install_dir = None
        self._service_name = None

    def has_systemd(self):
        rc, _, _ = self._module.run_command(["test", "-d", "/run/systemd/system"])
        return rc == 0

    def detect_os(self):
        rc, stdout, stderr = self._module.run_command('cat /etc/os-release')

        if rc != 0:
            self._module.fail_json(msg=f"Failed to read /etc/os-release: {stderr}", rc=rc)

        os_release = {}

        for line in stdout.splitlines():
            line = line.strip()

            if not line or line.startswith('#') or '=' not in line:
                continue

            key, value = line.split('=', 1)
            os_release[key] = value.strip().strip('"').strip("'")

        family_map = {
            'RedHat': ['rhel', 'fedora', 'centos', 'rocky', 'almalinux', 'ol', 'redhat'],
            'Debian': ['debian', 'ubuntu', 'linuxmint'],
            'Suse': ['suse', 'sles', 'sled', 'opensuse', 'opensuse-leap', 'opensuse-tumbleweed'],
            'Alpine': ['alpine'],
            'Archlinux': ['arch', 'archlinux', 'manjaro'],
            'Gentoo': ['gentoo'],
            'Void': ['void'],
        }

        # Создаём обратное отображение: ID -> семейство ОС.
        os_id_to_family = { os_id: family for family, os_ids in family_map.items() for os_id in os_ids }

        # Сначала проверяем ID_LIKE, затем ID.
        for os_id in os_release.get('ID_LIKE', '').lower().split():
            if os_id in os_id_to_family:
                return os_id_to_family[os_id]

        # Если ID_LIKE не помог, проверяем ID.
        os_id = os_release.get('ID', '').lower()

        return os_id_to_family.get(os_id, 'Unknown')

    def play(self, commands):
        for command, cwd in commands:
            rc, stdout, stderr = self._module.run_command(command, cwd=cwd)
            if rc != 0:
                self._module.fail_json(msg=f"Command failed: {command}", rc=rc, stdout=stdout, stderr=stderr)

    @staticmethod
    def install_systemd_service(file, content):
        Path(file).write_text(content)

    @staticmethod
    def user_exists(username):
        try:
            getpwnam(username)
            return True
        except KeyError:
            return False

    @staticmethod
    def get_user_group(username):
        try:
            user = getpwnam(username)
            return getgrgid(user.pw_gid).gr_name
        except KeyError:
            return None

    @staticmethod
    def get_build_variable(makefile, variable):
        content = makefile.read_text()

        patterns = (
            rf"^{escape(variable)}:[^=]*=(.*)$",   # CMakeCache.txt
            rf"^{escape(variable)}\s*:?=\s*(.*)$", # Makefile
        )

        for pattern in patterns:
            match = search(pattern, content, MULTILINE)
            if match:
                return match.group(1).strip()

        return None

    @staticmethod
    def get_build_jobs():
        try:
            return len(os.sched_getaffinity(0))
        except (AttributeError, OSError):
            return os.cpu_count() or 1
    
    @staticmethod
    def get_processes(names):
        processes = []

        for entry in Path("/proc").iterdir():
            if not entry.name.isdigit():
                continue

            pid = int(entry.name)

            try:
                executable = Path(os.readlink(entry / "exe")).name
                if executable not in names:
                    continue

                cmdline = (entry / "cmdline").read_bytes().decode().split("\0")
                cmdline = [arg for arg in cmdline if arg]
                if not cmdline:
                    continue

                status = (entry / "status").read_text()

                uid = None
                for line in status.splitlines():
                    if line.startswith("Uid:"):
                        uid = int(line.split()[1])
                        break

                username = None
                if uid is not None:
                    username = getpwuid(uid).pw_name
                if username is None:
                    continue

                processes.append({
                    "pid": pid,
                    "username": username,
                    "cmdline": cmdline
                })

            except (FileNotFoundError, ProcessLookupError, PermissionError, OSError, KeyError):
                continue

        return processes

    def validate_installation_environment(self):
        if os.geteuid() != 0:
            self._module.fail_json(msg="This module must be executed with root privileges (become: true).")

        if not self.has_systemd():
            self._module.fail_json(msg="Systemd is not available")

        if not self.user_exists(self._dbmsadmin):
            self._module.fail_json(msg=f"System user '{self._dbmsadmin}' does not exist")

        if self.get_user_group(self._dbmsadmin) is None:
            self._module.fail_json(msg=f"Cannot determine primary group for '{self._dbmsadmin}'")

    def build_dbms(self):
        pass

    def get_service_content():
        pass
    
    def install_dbms(self):
        self.validate_installation_environment()
        self.build_dbms()

        # Запуск dbms
        self.install_systemd_service(f"/etc/systemd/system/{self._service_name}", self.get_service_content())
        if self._os_family == "RedHat" and os.path.exists("/usr/sbin/restorecon"):
            self._module.run_command(["restorecon", "-vF", f"/etc/systemd/system/{self._service_name}"], check_rc=True)

        for command in [
            ["systemctl", "daemon-reload"],
            ["systemctl", "enable", self._service_name],
            ["systemctl", "start", self._service_name],
            ["systemctl", "is-active", "--quiet", self._service_name],
        ]:
            self._module.run_command(command, check_rc=True)

        if self._cleanup_sources:
            self._module.run_command(["rm", "-rf", "--", self._source_dir, self._archive])

        return {
            'changed': True,
            'install_dir': self._install_dir
        }


class PGInstaller(Installer):
    def __init__(self, module):
        super().__init__(module)
        self._source_dir = f"postgresql-{self._version}"
        self._archive = f"{self._source_dir}.tar.gz"
        self._socket_dir = self.get_socket_dir()
        self._port = None
        self._service_name = "postgresql.service"

    def get_service_content(self):
        return f"""[Unit]
Description=PostgreSQL database server
After=network.target

[Service]
Type=forking
User={self._dbmsadmin}
Environment=PGDATA={self._install_dir}/data
Environment=PGSTARTTIMEOUT=270

ExecStart={self._install_dir}/bin/pg_ctl start -D ${{PGDATA}} -s -w -t ${{PGSTARTTIMEOUT}}
ExecStop={self._install_dir}/bin/pg_ctl stop -D ${{PGDATA}} -s -m fast
ExecReload={self._install_dir}/bin/pg_ctl reload -D ${{PGDATA}} -s

TimeoutSec=300

[Install]
WantedBy=multi-user.target
"""

    @staticmethod
    def set_config(config_file, settings):
        config_path = Path(config_file)
        content = config_path.read_text()

        for parameter, value in settings.items():
            pattern = rf"(?m)^[ \t]*#?[ \t]*{escape(parameter)}[ \t]*=.*$"
            replacement = f"{parameter} = '{value}'"

            content, count = subn(pattern, replacement, content)

            if count == 0:
                content += f"\n{replacement}\n"

        config_path.write_text(content)

    def is_cluster_initialized(self):
        return os.path.isfile(f"{self._install_dir}/data/PG_VERSION")

    def get_socket_dir(self):
        socket_dirs = {
            "Debian": "/var/run/postgresql",
            "RedHat": "/var/run/postgresql",
            "Suse": "/var/run/postgresql",
            "Archlinux": "/run/postgresql",
        }

        return socket_dirs.get(self._os_family, "/tmp")

    def detect_dbms(self):
        instances = []

        for proc in self.get_processes(("postgres", "postmaster")):
            try:
                cmdline = proc["cmdline"] or []

                # Определяем каталог данных
                data_dir = None

                for i, arg in enumerate(cmdline):
                    if arg == "-D" and i + 1 < len(cmdline):
                        data_dir = cmdline[i + 1]
                        break

                    if arg.startswith("-D") and len(arg) > 2:
                        data_dir = arg[2:]
                        break

                if not data_dir:
                    continue

                cwd = Path(f"/proc/{proc['pid']}/cwd").resolve()
                data_dir = (cwd / data_dir).resolve()

                pid_file = Path(data_dir) / "postmaster.pid"

                if not pid_file.is_file():
                    continue

                pid_data = pid_file.read_text().splitlines()

                # Проверяем, что PID-файл не битый или не относится к найденному процессу
                if len(pid_data) < 5 or int(pid_data[0]) != proc["pid"]:
                    continue

                port = int(pid_data[3])
                socket_dirs = pid_data[4].split(",")

                # Путь к бинарному файлу именно этого экземпляра
                postgres_bin = Path(f"/proc/{proc['pid']}/exe").resolve()

                psql_bin = postgres_bin.parent / "psql"
                if not psql_bin.is_file():
                    continue

                socket_dir = next((directory for directory in socket_dirs if Path(directory).is_dir()), None)

                if not socket_dir:
                    continue

                query = """
                    SELECT json_build_object(
                        'version', current_setting('server_version'),
                        'port', current_setting('port'),
                        'data_directory', current_setting('data_directory'),
                        'config_file', current_setting('config_file'),
                        'listen_addresses', current_setting('listen_addresses'),
                        'unix_socket_directories', current_setting('unix_socket_directories')
                    );
                """

                rc, stdout, _ = self._module.run_command(["runuser", "-u", proc["username"], "--", str(psql_bin), "-X", "-w", "-A", "-t",
                    "-h", socket_dir, "-p", str(port), "-d", "postgres", "-c", query])
                if rc != 0:
                    continue

                instance = json.loads(stdout)

                instance["pid"] = proc["pid"]
                instance["os_user"] = proc["username"]
                instance["install_dir"] = str(postgres_bin.parent.parent)
                instance["service_name"] = self._service_name

                instances.append(instance)

            except (IndexError, ValueError, OSError):
                continue

        return instances

    def build_dbms(self):
        self.play([
            (["curl", "-fsL", f"https://ftp.postgresql.org/pub/source/v{self._version}/{self._archive}", "-O"], "."),
            (["tar", "xzf", f"{self._archive}"], "."),
            (["./configure"] + self._options, self._source_dir),
        ])

        try:
            makefile = Path(self._source_dir) / "src/Makefile.global"
            self._install_dir = self.get_build_variable(makefile, "prefix")
            self._port = self.get_build_variable(makefile, "DEF_PGPORT")
        except (OSError) as exc:
            self._module.fail_json(msg=str(exc))

        if self.is_cluster_initialized():
            self._module.fail_json(msg=f"An instance of PostgreSQL has been detected in the {self._install_dir} directory.")

        self.play([
            (["make", f"-j{self.get_build_jobs()}"], self._source_dir),
            (["make", "install"], self._source_dir),
            (["install", "-d", "-o", self._dbmsadmin, "-g", self.get_user_group(self._dbmsadmin), "-m", "2775", f"{self._install_dir}/data", self._socket_dir], "."),
            (["runuser", "-u", self._dbmsadmin, "--", f"{self._install_dir}/bin/initdb", "-D", f"{self._install_dir}/data"], "."),
        ])

        self.set_config(f"{self._install_dir}/data/postgresql.conf",
            {
                "listen_addresses": "*",
                "port": f"{self._port}",
                "unix_socket_directories": self._socket_dir,
            }
        )


class MySQLInstaller(Installer):
    def __init__(self, module):
        super().__init__(module)
        self._socket = None
        self._mysqlx_socket = None
        self._port = None
        self._mysqlx_port = None
        self._error_log = "/var/log/mysql/error.log"
        self._source_dir = f"mysql-{self._version}"
        self._archive = f"{self._source_dir}.tar.gz"
        self._data_dir = None
        self._service_name = "mysql.service"

    def get_service_content(self):
        group = self.get_user_group(self._dbmsadmin)
        unit_type = "notify" if self.is_systemd() else "simple"

        return f"""[Unit]
Description=MySQL Server
Documentation=man:mysqld(8)
Documentation=http://dev.mysql.com/doc/refman/en/using-systemd.html
After=network-online.target
Wants=network-online.target
After=syslog.target

[Install]
WantedBy=multi-user.target

[Service]
User={self._dbmsadmin}
Group={group}

RuntimeDirectory=mysqld
RuntimeDirectoryMode=0755

Type={unit_type}

# Disable service start and stop timeout logic of systemd for mysqld service.
TimeoutSec=0

# Start main service
ExecStart={self._install_dir}/bin/mysqld $MYSQLD_OPTS

Environment="MYSQLD_OPTS="

# Sets open_files_limit
LimitNOFILE = 10000

Restart=on-failure

RestartPreventExitStatus=1

# Set enviroment variable MYSQLD_PARENT_PID. This is required for restart.
Environment=MYSQLD_PARENT_PID=1

PrivateTmp=false
"""

    def set_config(self, config_file):
        config_path = Path(config_file)
        config_path.parent.mkdir(parents=True, exist_ok=True)

        config = f"""[mysqld]
basedir={self._install_dir}
datadir={self._data_dir}

socket={self._socket}
port={self._port}

mysqlx_socket={self._mysqlx_socket}
mysqlx_port={self._mysqlx_port}

user={self._dbmsadmin}

log-error={self._error_log}

[client]
socket={self._socket}
port={self._port}
"""

        config_path.write_text(config, encoding="utf-8")
        config_path.chmod(0o644)

    def detect_dbms(self):
        instances = []

        for proc in self.get_processes(["mysqld"]):
            pid = proc["pid"]
            username = proc["username"]
            
            # Parse command-line arguments
            args = proc["cmdline"]
            executable = args[0]
            options = {}

            for arg in args[1:]:
                if arg.startswith("--"):
                    key, sep, value = arg[2:].partition("=")

                    if sep:
                        options[key.replace("-", "_")] = value

            # Detect installation directory
            basedir = options.get("basedir", str(Path(executable).resolve().parent.parent))

            # Detect data directory
            datadir = options.get("datadir", f"{basedir}/data")

            # Detect socket
            socket = options.get("socket", "/run/mysqld/mysqld.sock")

            # Detect port
            port = int(options.get("port", 3306))

            # Detect MySQL version
            version = None
            rc, stdout, _ = self._module.run_command([executable, "--version"])
            if rc == 0:
                match = search(r"Ver\s+([\d.]+)", stdout)
                if match:
                    version = match.group(1)

            instances.append({
                "pid": pid,
                "username": username,
                "version": version,
                "basedir": basedir,
                "datadir": datadir,
                "port": port,
                "socket": socket,
                "executable": executable,
                "service_name": f"{self._service_name}"
            })

        return instances

    # Возвращает true если включена опция компилятора поддержки systemd
    def is_systemd(self):
        try:
            return self.get_build_variable(Path(self._source_dir) / "bld/CMakeCache.txt", "WITH_SYSTEMD") == "ON"
        except OSError:
            return False

    def is_cluster_initialized(self):
        return ((Path(self._data_dir) / "auto.cnf").is_file() and (Path(self._data_dir) / "mysql").is_dir() and (Path(self._data_dir) / "mysql.ibd").is_file())

    def build_dbms(self):
        build_dir = f"{self._source_dir}/bld"

        self.play( [
            (["curl", "-fsL", f"https://dev.mysql.com/get/Downloads/MySQL/{self._archive}", "-O"], "."),
            (["tar", "xzf", f"{self._archive}"], "."),
            (["mkdir", "-p", build_dir], "."),
            (["install", "-d", "-o", self._dbmsadmin, "-g", self.get_user_group(self._dbmsadmin), "-m", "0750", "/var/log/mysql"], "."),
            (["cmake", ".."] + self._options, build_dir),
        ])

        try:
            makefile = Path(build_dir) / "CMakeCache.txt"
            self._install_dir = self.get_build_variable(makefile, "CMAKE_INSTALL_PREFIX")
            self._data_dir = self.get_build_variable(makefile, "MYSQL_DATADIR")
            self._port = self.get_build_variable(makefile, "MYSQL_TCP_PORT") or 3306
            self._mysqlx_port = self.get_build_variable(makefile, "MYSQLX_TCP_PORT") or 33060
            self._socket = self.get_build_variable(makefile, "MYSQL_UNIX_ADDR") or "/tmp/mysql.sock"
            self._mysqlx_socket = self.get_build_variable(makefile, "MYSQLX_UNIX_ADDR") or "/tmp/mysqlx.sock"
        except (OSError) as exc:
            self._module.fail_json(msg=str(exc))

        if self.is_cluster_initialized():
            self._module.fail_json(msg=f"An instance of MySQL has been detected in the {self._install_dir} directory.")
        
        self.play([
            (["make"], build_dir),
            (["make", "install"], build_dir),
            (["bin/mysqld", "--initialize", f"--user={self._dbmsadmin}"], self._install_dir)
        ])

        self.set_config("/etc/mysql/my.cnf")


class MariaDBInstaller(Installer):
    def __init__(self, module):
        super().__init__(module)
        self._source_dir = f"mariadb-{self._version}"
        self._archive = f"{self._source_dir}.tar.gz"
        self._data_dir = None
        self._socket = None
        self._port = None
        self._error_log = "/var/log/mysql/error.log"
        self._service_name = "mariadb.service"

    def get_service_content(self):
        group = self.get_user_group(self._dbmsadmin)
        unit_type = "notify" if self.is_systemd() else "simple"

        return f"""[Unit]
Description=MariaDB Database Server
Documentation=man:mariadbd(8)
Documentation=https://mariadb.com/kb/en/systemd/

After=network-online.target
Wants=network-online.target
After=syslog.target

[Install]
WantedBy=multi-user.target

[Service]
User={self._dbmsadmin}
Group={group}

RuntimeDirectory=mysqld
RuntimeDirectoryMode=0755

Type={unit_type}

# Disable service start and stop timeout logic
TimeoutSec=0

# Start MariaDB server
ExecStart={self._install_dir}/bin/mariadbd

LimitNOFILE=10000

Restart=on-failure
RestartPreventExitStatus=1

PrivateTmp=false
"""

    def set_config(self, config_file):
        config_path = Path(config_file)
        config_path.parent.mkdir(parents=True, exist_ok=True)

        config = f"""[mariadb]
basedir={self._install_dir}
datadir={self._data_dir}

socket={self._socket}
port={self._port}

user={self._dbmsadmin}

log-error={self._error_log}

[client]
socket={self._socket}
port={self._port}
"""

        config_path.write_text(config, encoding="utf-8")
        config_path.chmod(0o644)

    def is_cluster_initialized(self):
        return (Path(self._data_dir) / "mysql").is_dir() and (Path(self._data_dir) / "ibdata1").is_file()

    def is_systemd(self):
        try:
            return (self.get_build_variable(Path(self._source_dir) / "build/CMakeCache.txt", "WITH_SYSTEMD") == "ON")
        except OSError:
            return False

    def detect_dbms(self):
        instances = []

        for proc in self.get_processes(["mariadbd"]):
            pid = proc["pid"]
            username = proc["username"]
            
            # Parse command-line arguments
            args = proc["cmdline"]
            executable = args[0]
            options = {}

            for arg in args[1:]:
                if arg.startswith("--"):
                    key, sep, value = arg[2:].partition("=")

                    if sep:
                        options[key.replace("-", "_")] = value

            # Detect installation directory
            basedir = options.get("basedir", str(Path(executable).resolve().parent.parent))

            # Detect data directory
            datadir = options.get("datadir", f"{basedir}/data")

            # Detect socket
            socket = options.get("socket", "/run/mysqld/mysqld.sock")

            # Detect port
            port = int(options.get("port", 3306))

            # Detect MySQL version
            version = None
            rc, stdout, _ = self._module.run_command([executable, "--version"])
            if rc == 0:
                match = search(r"Ver\s+([\d.]+)", stdout)
                if match:
                    version = match.group(1)

            instances.append({
                "pid": pid,
                "username": username,
                "version": version,
                "basedir": basedir,
                "datadir": datadir,
                "port": port,
                "socket": socket,
                "executable": executable,
                "service_name": f"{self._service_name}"
            })

        return instances

    def build_dbms(self):
        build_dir = f"{self._source_dir}/build"

        self.play( [
            (["curl", "-fsL", f"https://downloads.mariadb.org/rest-api/mariadb/{self._version}/{self._archive}", "-O"], "."),
            (["tar", "xzf", f"{self._archive}"], "."),
            (["mkdir", "-p", build_dir], "."),
            (["install", "-d", "-o", self._dbmsadmin, "-g", self.get_user_group(self._dbmsadmin), "-m", "0750", "/var/log/mysql"], "."),
            (["cmake", ".."] + self._options, build_dir),
        ])

        try:
            makefile = Path(build_dir) / "CMakeCache.txt"
            self._install_dir = self.get_build_variable(makefile, "CMAKE_INSTALL_PREFIX")
            self._data_dir = self.get_build_variable(makefile, "MYSQL_DATADIR")
            self._port = self.get_build_variable(makefile, "MYSQL_TCP_PORT") or 3306
            self._socket = self.get_build_variable(makefile, "MYSQL_UNIX_ADDR") or "/tmp/mysql.sock"
        except (OSError, RuntimeError) as exc:
            self._module.fail_json(msg=str(exc))

        if self.is_cluster_initialized():
            self._module.fail_json(msg=f"An instance of MariaDB has been detected in the {self._install_dir} directory.")
        
        self.play([
            (["cmake", "--build", ".", "--parallel", f"{self.get_build_jobs()}"], build_dir),
            (["cmake", "--install", "."], build_dir),
            ([str(Path(self._install_dir) / "scripts/mariadb-install-db"), f"--user={self._dbmsadmin}", f"--datadir={self._data_dir}"], "."),
        ])

        self.set_config("/etc/mysql/my.cnf")


INSTALLERS = {
    "postgresql": PGInstaller,
    "mysql": MySQLInstaller,
    "mariadb": MariaDBInstaller,
}


def main():
    # define available arguments/parameters a user can pass to the module
    module_args = dict(
        dbms=dict(type='str', choices=['postgresql', 'mysql', 'mariadb'], default='postgresql'),
        dbmsadmin=dict(type='str', default='postgres'),
        dbms_version=dict(type='str', required=True),
        compiler_options=dict(type='list', elements='str', default=[]),
        cleanup_sources=dict(type=bool, default=True),
    )

    module = AnsibleModule(
        argument_spec=module_args,
        supports_check_mode=True
    )

    installer_class = INSTALLERS[module.params["dbms"]]
    installer = installer_class(module)

    if module.check_mode:
        instances = installer.detect_dbms()
        module.exit_json(
            changed=False,
            dbms=module.params["dbms"],
            instances=instances,
            detected=len(instances) > 0)
    else:
        result = installer.install_dbms()
        module.exit_json(**result)


if __name__ == '__main__':
    main()
