# networking

Servicio de red (`orion-network`): perfiles validados y keyfiles de
NetworkManager.

**Estado:** capa de perfil y render implementada y probada (hito H7). Falta el
daemon que aplique el perfil con `nmcli`/D-Bus y la UI del panel.

## Qué existe

`orion_network/` (stdlib puro):

- Validación de perfil DHCP o estático: nombre, interfaz (≤15 caracteres), MTU
  576–9000, IPv4, prefijo obligatorio, DNS múltiples.
- **Gateway fuera de la red se rechaza**: es el error que deja la conexión
  "activa" sin rutas y al usuario sin red.
- `render_keyfile()` emite un `.nmconnection` INI determinista. El `uuid` se
  deriva del nombre con `uuid5`: si cambiara en cada ejecución, NetworkManager
  crearía conexiones duplicadas.

## Uso

```sh
python -m orion_network validate --name casa --iface eth0
python -m orion_network render --name oficina --iface eth0 --mode static \
    --address 192.168.1.50/24 --gateway 192.168.1.1 --dns 1.1.1.1 --out oficina.nmconnection
```

## Qué NO existe

- IPv6 (se rechaza con mensaje explícito, no se ignora).
- Wi-Fi (802-11-wireless), VPN y bonding.
- Aplicación del perfil al sistema (`nmcli con up`), que requiere D-Bus.

Contrato: `tests/unit/test_power_and_network.py` (`NetworkProfileTest`).
