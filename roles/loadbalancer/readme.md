# `loadbalancer`

Configures HAProxy as a TCP load balancer for a Kubernetes API endpoint and Kubernetes ingress NodePorts. The role also enables IPv4 forwarding and non-local binding through `ansible.posix.sysctl`.

Keepalived configuration templates and handlers are present, but the corresponding installation/configuration tasks are currently commented out. The active role therefore configures HAProxy, not a complete HAProxy/Keepalived high-availability pair.

Requirements
------------

- Debian-family Linux host (`apt` is used directly).
- `become: true`.
- `ansible.posix` collection.
- Inventory groups/host variables for Kubernetes control-plane and worker nodes.
- `ansible_default_ipv4.address` facts available for backend hosts.

Role Variables
--------------

| Variable | Default | Description |
|---|---|---|
| `k8s_api_port` | `6443` | HAProxy frontend port for the Kubernetes API. |
| `k8s_ingress_http_NodePort` | `30080` | HTTP NodePort exposed on Kubernetes workers. |
| `k8s_ingress_https_NodePort` | `30443` | HTTPS NodePort exposed on Kubernetes workers. |
| `haproxy_global_vars` | `['master-worker', 'tune.bufsize 32768']` | Additional HAProxy global directives. |
| `kube_control_plane` | `[]` | Inventory hostnames used as Kubernetes API backends. |
| `kube_workers` | `[]` | Inventory hostnames used as ingress backends. |
| `state` | `BACKUP` | Keepalived VRRP state; currently unused by active tasks. |
| `router_id` | `51` | Keepalived virtual router ID; currently unused by active tasks. |
| `priority` | `100` | Keepalived priority; currently unused by active tasks. |
| `auth_pass` | `17` | Keepalived authentication password; currently unused by active tasks. |
| `interface` | `eth0` | Interface for Keepalived VIP; currently unused by active tasks. |
| `APISERVER_VIP` | `192.168.10.253` | API virtual IP used by the Keepalived templates; currently unused by active tasks. |
| `APISERVER_MASK` | `24` | VIP prefix length used by the Keepalived template; currently unused by active tasks. |

Example Playbook
----------------

```yaml
- name: Gather facts from k8s nodes
  hosts: loadbalancer[0]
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

- name: Configure Kubernetes load balancers
  hosts: loadbalancer
  become: true
  vars:
    k8s_api_port: 6443
    k8s_ingress_http_NodePort: 30080
    k8s_ingress_https_NodePort: 30443
  roles:
    - skov.infrastructure.loadbalancer
```

License
-------

MIT-0

Author Information
------------------

Sergey Kovalev (svkovalyov@gmail.com) tg: @mirage707
