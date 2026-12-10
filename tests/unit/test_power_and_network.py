"""Contratos de H7: política energética y perfiles de red.

Los dos módulos son consumidos por el panel del escritorio y por los futuros
daemons `orion-powerd` / `orion-networkd`; lo que se prueba acá es la lógica que
decide, con sysfs real simulado en disco y keyfiles de NetworkManager releídos.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for rel in ("services/power", "services/networking"):
    path = str(REPO / rel)
    if path not in sys.path:
        sys.path.insert(0, path)

from orion_network import NetworkProfile, ProfileError, parse_keyfile, render_keyfile  # noqa: E402
from orion_power import PowerPolicy, PowerState, PolicyError, choose_profile, decide, read_state  # noqa: E402


def make_supply(root: Path, entries: dict[str, dict[str, str]]) -> Path:
    """Crea un /sys/class/power_supply falso con los archivos indicados."""
    for name, files in entries.items():
        directory = root / name
        directory.mkdir(parents=True, exist_ok=True)
        for filename, content in files.items():
            (directory / filename).write_text(content + "\n", encoding="utf-8")
    return root


class PowerStateTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_portatil_descargando(self):
        make_supply(self.root, {
            "BAT0": {"type": "Battery", "status": "Discharging", "capacity": "42"},
            "AC": {"type": "Mains", "online": "0"},
        })
        state = read_state(self.root)
        self.assertTrue(state.battery_present)
        self.assertEqual(state.percent, 42)
        self.assertFalse(state.charging)
        self.assertFalse(state.on_ac)
        self.assertEqual(state.battery_name, "BAT0")

    def test_portatil_cargando_en_red(self):
        make_supply(self.root, {
            "BAT0": {"type": "Battery", "status": "Charging", "capacity": "80"},
            "ADP1": {"type": "Mains", "online": "1"},
        })
        state = read_state(self.root)
        self.assertTrue(state.charging)
        self.assertTrue(state.on_ac)

    def test_escritorio_sin_bateria_es_ac(self):
        make_supply(self.root, {"AC": {"type": "Mains", "online": "1"}})
        state = read_state(self.root)
        self.assertFalse(state.battery_present)
        self.assertTrue(state.on_ac)
        self.assertIsNone(state.percent)

    def test_driver_sin_capacity_no_inventa_cero(self):
        # Un 0% haría que la política suspenda el equipo: tiene que ser None.
        make_supply(self.root, {"BAT0": {"type": "Battery", "status": "Discharging"}})
        self.assertIsNone(read_state(self.root).percent)

    def test_capacity_basura_no_rompe(self):
        make_supply(self.root, {
            "BAT0": {"type": "Battery", "status": "Unknown", "capacity": "n/a"},
        })
        self.assertIsNone(read_state(self.root).percent)

    def test_capacity_fuera_de_rango_se_recorta(self):
        make_supply(self.root, {"BAT0": {"type": "Battery", "capacity": "128"}})
        self.assertEqual(read_state(self.root).percent, 100)

    def test_raiz_inexistente_no_lanza(self):
        state = read_state(self.root / "no-existe")
        self.assertFalse(state.battery_present)
        self.assertTrue(state.on_ac)


class PowerPolicyTest(unittest.TestCase):
    def test_escritorio_va_a_performance(self):
        state = PowerState(False, None, False, True)
        self.assertEqual(choose_profile(state), "performance")
        self.assertEqual(decide(state).action, "none")

    def test_en_red_y_cargado_rendimiento(self):
        state = PowerState(True, 90, True, True)
        self.assertEqual(choose_profile(state), "performance")

    def test_en_red_con_bateria_baja_balanced(self):
        state = PowerState(True, 40, True, True)
        self.assertEqual(choose_profile(state), "balanced")

    def test_sin_red_y_con_carga_baja_powersave(self):
        state = PowerState(True, 45, False, False)
        self.assertEqual(choose_profile(state), "powersave")

    def test_critico_suspende(self):
        decision = decide(PowerState(True, 2, False, False))
        self.assertEqual(decision.action, "suspend")
        self.assertIn("2%", decision.reason)

    def test_critico_avisa_antes_de_suspender(self):
        self.assertEqual(decide(PowerState(True, 8, False, False)).action, "notify_critical")
        self.assertEqual(decide(PowerState(True, 15, False, False)).action, "notify_low")

    def test_cargando_no_suspende_aunque_este_bajo(self):
        # Con cargador conectado, 2% no es emergencia: suspender sería un error.
        state = PowerState(True, 2, True, True)
        self.assertEqual(decide(state).action, "none")

    def test_sin_capacity_no_suspende_a_ciegas(self):
        state = PowerState(True, None, False, False)
        decision = decide(state)
        self.assertEqual(decision.action, "none")
        self.assertIn("capacity", decision.reason)

    def test_umbrales_incoherentes_rechazados(self):
        with self.assertRaises(PolicyError):
            PowerPolicy(notify_below=5, critical_below=10, suspend_below=3)
        with self.assertRaises(PolicyError):
            PowerPolicy(suspend_below=-1)
        with self.assertRaises(PolicyError):
            PowerPolicy(performance_above=101)

    def test_umbrales_configurables(self):
        policy = PowerPolicy(notify_below=50, critical_below=40, suspend_below=30)
        self.assertEqual(decide(PowerState(True, 25, False, False), policy).action, "suspend")
        self.assertEqual(decide(PowerState(True, 35, False, False), policy).action, "notify_critical")


class NetworkProfileTest(unittest.TestCase):
    def test_dhcp_minimo_valido(self):
        profile = NetworkProfile(name="casa", interface="eth0")
        render_keyfile(profile)  # no lanza

    def test_keyfile_dhcp(self):
        text = render_keyfile(NetworkProfile(name="casa", interface="eth0"))
        parsed = parse_keyfile(text)
        self.assertEqual(parsed["connection"]["id"], "orion-casa")
        self.assertEqual(parsed["connection"]["interface-name"], "eth0")
        self.assertEqual(parsed["connection"]["type"], "ethernet")
        self.assertEqual(parsed["ipv4"]["method"], "auto")
        self.assertNotIn("address1", parsed["ipv4"])

    def test_keyfile_estatico_completo(self):
        profile = NetworkProfile(
            name="oficina",
            interface="eth0",
            mode="static",
            address="192.168.1.50/24",
            gateway="192.168.1.1",
            dns=("1.1.1.1", "9.9.9.9"),
            mtu=1400,
        )
        parsed = parse_keyfile(render_keyfile(profile))
        self.assertEqual(parsed["ipv4"]["method"], "manual")
        self.assertEqual(parsed["ipv4"]["address1"], "192.168.1.50/24")
        self.assertEqual(parsed["ipv4"]["gateway"], "192.168.1.1")
        self.assertEqual(parsed["ipv4"]["dns"], "1.1.1.1;9.9.9.9;")
        self.assertEqual(parsed["ethernet"]["mtu"], "1400")

    def test_uuid_estable_entre_renders(self):
        profile = NetworkProfile(name="casa", interface="eth0")
        first = parse_keyfile(render_keyfile(profile))["connection"]["uuid"]
        second = parse_keyfile(render_keyfile(profile))["connection"]["uuid"]
        self.assertEqual(first, second, "un uuid distinto por render duplica conexiones en NM")

    def test_nombres_distintos_no_colisionan(self):
        a = parse_keyfile(render_keyfile(NetworkProfile(name="a", interface="eth0")))
        b = parse_keyfile(render_keyfile(NetworkProfile(name="b", interface="eth0")))
        self.assertNotEqual(a["connection"]["uuid"], b["connection"]["uuid"])

    def test_gateway_fuera_de_red_rechazado(self):
        profile = NetworkProfile(
            name="mal", interface="eth0", mode="static",
            address="192.168.1.50/24", gateway="10.0.0.1",
        )
        with self.assertRaises(ProfileError) as ctx:
            render_keyfile(profile)
        self.assertIn("no pertenece a la red", str(ctx.exception))

    def test_gateway_igual_a_la_ip_rechazado(self):
        profile = NetworkProfile(
            name="mal", interface="eth0", mode="static",
            address="192.168.1.1/24", gateway="192.168.1.1",
        )
        with self.assertRaises(ProfileError):
            render_keyfile(profile)

    def test_estatico_sin_prefijo_rechazado(self):
        profile = NetworkProfile(
            name="mal", interface="eth0", mode="static",
            address="192.168.1.50", gateway="192.168.1.1",
        )
        with self.assertRaises(ProfileError) as ctx:
            render_keyfile(profile)
        self.assertIn("prefijo", str(ctx.exception))

    def test_dhcp_con_address_rechazado(self):
        profile = NetworkProfile(
            name="mal", interface="eth0", address="192.168.1.50/24"
        )
        with self.assertRaises(ProfileError):
            render_keyfile(profile)

    def test_dns_invalido_rechazado(self):
        profile = NetworkProfile(
            name="mal", interface="eth0", mode="static",
            address="192.168.1.50/24", gateway="192.168.1.1", dns=("no-es-ip",),
        )
        with self.assertRaises(ProfileError):
            render_keyfile(profile)

    def test_mtu_fuera_de_rango_rechazado(self):
        with self.assertRaises(ProfileError):
            render_keyfile(NetworkProfile(name="x", interface="eth0", mtu=100))
        with self.assertRaises(ProfileError):
            render_keyfile(NetworkProfile(name="x", interface="eth0", mtu=64000))

    def test_nombre_con_espacio_rechazado(self):
        with self.assertRaises(ProfileError):
            render_keyfile(NetworkProfile(name="mi red", interface="eth0"))

    def test_interfaz_larga_rechazada(self):
        with self.assertRaises(ProfileError):
            render_keyfile(NetworkProfile(name="x", interface="interfazdemasiadolarga"))

    def test_ipv6_no_soportado_todavia(self):
        profile = NetworkProfile(
            name="v6", interface="eth0", mode="static",
            address="fd00::5/64", gateway="fd00::1",
        )
        with self.assertRaises(ProfileError) as ctx:
            render_keyfile(profile)
        self.assertIn("IPv4", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
