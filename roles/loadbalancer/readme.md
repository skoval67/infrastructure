Ansible Role: loadbalancer
=========

Installs HAProxy.

Requirements
------------

None.

Role Variables
--------------

# Frontend settings.
haproxy_frontend_name: 'hafrontend'
haproxy_frontend_bind_address: '*'
haproxy_frontend_port: 80
haproxy_frontend_mode: 'http'

# Backend settings.
haproxy_backend_name: 'habackend'
haproxy_backend_mode: 'http'
haproxy_backend_balance_method: 'roundrobin'
haproxy_backend_httpchk: 'HEAD / HTTP/1.1\r\nHost:localhost'

# keepalived
state: BACKUP
router_id: 51
priority: 100
auth_pass: 17

interface: eth0
APISERVER_VIP: "192.168.10.253"
APISERVER_MASK: "24"

Example Playbook
----------------

- name: Gather facts from k8s nodes
  hosts: loadbalancer[0]
  tags: ['kube_control_plane', 'loadbalancer']
  tasks:
    - name: Gather facts from control planes
      ansible.builtin.setup:
      delegate_to: "{{ item }}"
      delegate_facts: true
      loop: "{{ groups['kube_control_plane'] }}"
    - name: Gather facts from worker nodes
      ansible.builtin.setup:
      delegate_to: "{{ item }}"
      delegate_facts: true
      loop: "{{ groups['kube_node'] }}"

- name: Setup loadbalancer
  hosts: loadbalancer
  roles:
    - {role: loadbalancer, tags: ['kube_control_plane', 'loadbalancer']}

- name: Setup keepalived master host
  hosts: loadbalancer[0]
  vars:
    state: MASTER
    priority: 101
  roles:
    - {role: loadbalancer, tags: ['vip_master']}
