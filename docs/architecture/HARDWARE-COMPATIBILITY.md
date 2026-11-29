# ORION OS — Compatibilidad de Hardware

- **Versión:** 1.0 (Fase 1)
- **Estado:** protocolo de validación y matriz inicial. **Ningún equipo figura como soportado sin prueba registrada.**

## 1. Regla de honestidad técnica

La compatibilidad se publica como matriz de dispositivos probados con resultados por capacidad. No existe "compatible con todo": existe "probado en este equipo, con estas limitaciones". Cualquier afirmación pública de soporte debe poder rastrearse a una entrada de esta matriz.

## 2. Familias objetivo

| Familia | Driver previsto | Estado de validación |
| --- | --- | --- |
| Intel integrada (DRM + Mesa) | `i915`/`xe` + Mesa | Pendiente |
| AMD integrada y discreta | `amdgpu` + Mesa (RADV/RadeonSI) | Pendiente |
| NVIDIA propietaria | Driver propietario + firma de módulos | Pendiente |
| NVIDIA módulos abiertos | `nouveau`/módulos abiertos según generación | Pendiente |
| GPU virtual QEMU/KVM | `virtio-gpu` | Pendiente |
| GPU virtual VMware | `vmwgfx` | Pendiente |

CPU: x86-64 con soporte UEFI. Se documenta por equipo (no por modelo teórico) qué combinación fue probada.

## 3. Pruebas obligatorias por equipo

Cada entrada de la matriz debe registrar resultado por prueba:

| # | Prueba | Criterio PASS |
| --- | --- | --- |
| 1 | Detección | Todos los dispositivos críticos aparecen en `lspci`/`lsusb` y en el centro de control. |
| 2 | Resolución | Resolución nativa y escalado HiDPI sin artefactos. |
| 3 | Aceleración | Composición Wayland con aceleración; sin tearing; sin fallback a software inesperado. |
| 4 | OpenGL | `glxinfo`/`eglinfo` reportan renderer por hardware. |
| 5 | Vulkan | `vulkaninfo` lista el ICD correcto. |
| 6 | Suspensión | Suspender y reanudar 3 veces sin corrupción gráfica ni pérdida de red. |
| 7 | Reanudación | Sesión usable tras reanudar; servicios ORION reconectan. |
| 8 | Consumo | Consumo en reposo medido y registrado (W). |
| 9 | Multi-monitor | 2+ pantallas con refresco y escalado independientes. |
| 10 | Secure Boot | Arranque con Secure Boot activo, módulos firmados o MOK configurado. |
| 11 | Audio | Salida y entrada por PipeWire. |
| 12 | Red | Wi-Fi y Ethernet vía NetworkManager, incluida reconexión tras suspensión. |
| 13 | Bluetooth | Emparejamiento y reconexión (BlueZ). |
| 14 | Impresión | Cola CUPS operativa (cuando aplique). |

## 4. Formato de entrada de matriz

```markdown
### <Fabricante> <Modelo> (<año>)
- CPU / GPU / Wi-Fi / Bluetooth / firmware UEFI:
- Imagen ORION probada:            (build ID + fecha)
- Resultado: 1 PASS · 2 PASS · 3 FAIL (motivo: …) · …
- Limitaciones conocidas:
- Referencia del reporte:          (issue/PR con logs)
```

Sin build ID no hay entrada válida: una prueba sin versión de imagen no es evidencia.

## 5. Riesgos conocidos

1. **NVIDIA + Secure Boot:** firma de módulos y MOK es el punto de fricción histórica; requiere flujo guiado en el instalador.
2. **Hardware muy nuevo:** soporte dependiente de la versión de kernel de la base elegida.
3. **Laptops con híbridas:** conmutación Intel/NVIDIA bajo Wayland necesita validación explícita.
4. **Periféricos propietarios:** impresoras y scanners sin driver libre pueden quedar fuera de la matriz inicial.
5. **Validación en virtual:** QEMU/KVM sirve para desarrollo de software, **no** sustituye pruebas de arranque UEFI, suspensión real ni GPU física.

## 6. Cómo contribuir resultados

1. Ejecutar el protocolo completo en el equipo físico.
2. Adjuntar logs (`dmesg`, `lspci -nnk`, `vulkaninfo`, `journalctl -b`).
3. Abrir PR agregando la entrada con el formato de §4.
4. Una entrada sólo pasa a "soportado" con las 14 pruebas en PASS o con limitaciones declaradas y aceptadas en revisión.

## 7. Estado en Fase 1

No hay productos ORION instalables todavía, por lo tanto la matriz está vacía por definición. Este documento fija el protocolo para que, en la Fase 2 (imagen base) y la Fase 3 (arranque y sesión gráfica), los resultados se registren con evidencia.
