# Política de seguridad

ORION OS trata la seguridad como característica estructural (security by design).

## Reporte de vulnerabilidades

No abras un issue público con detalles de una vulnerabilidad. Reporta de forma privada a los mantenedores del repositorio. Se coordinará la corrección y la publicación responsable.

## Cadena de suministro

- **Procedencia:** toda dependencia debe tener origen identificado (registro oficial, paquete del sistema o repositorio verificado).
- **Versiones fijadas:** se registran versiones exactas; nada de rangos flotantes sin justificación.
- **Archivos de bloqueo:** se usan cuando la herramienta lo soporta (p. ej. `Cargo.lock`, `package-lock.json`).
- **Licencias:** revisión de licencias de cada dependencia antes de integrarla.
- **Escaneo de secretos:** `tools/testing/validate_repo.py` incluye un escaneo heurístico de claves privadas y tokens; se recomienda además gitleaks/GitHub secret scanning en el remoto.
- **Auditoría de dependencias:** se ejecuta en CI y de forma periódica.
- **SBOM:** se generará para las versiones publicables (ver `docs/architecture/SECURITY-ARCHITECTURE.md`).
- **Verificación de artefactos:** hashes y firmas en toda versión publicable.

## Reglas

- No incorporar claves privadas ni tokens al repositorio.
- No ejecutar scripts externos sin inspección.
- Revisión de seguridad en cambios que afecten permisos, actualizaciones o instalador.
