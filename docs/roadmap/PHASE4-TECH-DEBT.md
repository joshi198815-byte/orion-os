# ORION OS — Deuda técnica de la Fase 4

Fuera del alcance por especificación. Ninguno de estos puntos está simulado como
funcionalidad terminada.

| # | Deuda | Estado | Nota |
|---|---|---|---|
| 1 | Explorador de archivos definitivo | no iniciado | el dock/launcher no lo exponen como funcional |
| 2 | Centro de control completo | no iniciado | existe panel de estado, no configuración del sistema |
| 3 | Sistema avanzado de notificaciones | no iniciado | no hay daemon ni centro de notificaciones |
| 4 | Gestión avanzada de escritorios virtuales | no iniciado | KWin conserva su comportamiento por defecto |
| 5 | Tienda de aplicaciones | no iniciado | — |
| 6 | Navegador ORION | no iniciado | solo existe el icono en el brand kit |
| 7 | Asistente ORIÓN autónomo | frontera únicamente | `OrionPanel.qml`/`ShellBridge` sin ejecución de operaciones |
| 8 | Sincronización en la nube | no iniciado | — |
| 9 | Gestos multitáctiles avanzados | no probado | no se afirma compatibilidad |
| 10 | Compatibilidad universal con GPU | no probado | sin evidencia en hardware físico NVIDIA/AMD/Intel |
| 11 | Aceleración gráfica universal | no probado | sesión real BLOCKED en el entorno actual |
| 12 | Optimización final de rendimiento | no iniciado | animaciones acotadas, sin perfilado |
| 13 | Validación de sesión en QEMU con aceleración | BLOCKED | requiere host con KVM/GPU; ver informe final |
| 14 | Emparejamiento de ventanas en el dock (agrupación) | parcial | el dock lista ventanas, sin agrupación avanzada |
| 15 | Escalado HiDPI fino por monitor | parcial | `QT_AUTO_SCREEN_SCALE_FACTOR=1`, sin configuración por monitor |
