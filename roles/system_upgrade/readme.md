Ansible Role: osupgrade
=========

Обновление ядра и установленных пакетов ОС Linux. Для семейств Debian и RedHat необходимость перезагрузки после обновления определяется автоматически, для остальных семейств через переменную `osupgrade_reboot`.

Requirements
------------

None.

Role Variables
--------------

osupgrade_reboot: false

Example Playbook
----------------

- name: Upgrade servers
  hosts: servers
  become: true
  roles:
    - role: osupgrade
      vars:
        osupgrade_reboot: true
