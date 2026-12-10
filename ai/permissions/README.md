# permissions

Modelo de permisos por capacidad de ORION AI.

**Estado:** motor de permisos implementado y probado (hito H8). Es la pieza que
hace verificable a un agente; el modelo/inferencia sigue sin existir.

## Modelo

Una **capacidad** tiene forma `dominio.recurso.accion` (`filesystem.read`,
`process.exec`, `network.egress`) y un **recurso** la acota (`/home/orion/*`,
`*.debian.org`).

Precedencia en `ai/orion_ai/policy.py`:

1. La regla **más específica** gana (más segmentos de capacidad; recurso concreto
   antes que `*`).
2. A igual especificidad: `deny` > `ask` > `allow`. Un `deny` **no** se ablanda
   con `approved=True`; la confirmación humana sólo vale para `ask`.
3. Sin regla aplicable: `deny`. `default_effect="allow"` se rechaza al construir
   el motor, porque una política que concede todo no es una política.

Toda evaluación queda auditada (`engine.audit`, tupla inmutable), incluidas las
denegaciones por defecto.

## Uso

```sh
python -m orion_ai explain --capability filesystem.read --resource /home/orion/x
python -m orion_ai check   --capability process.exec --rules policy.json   # 0 ok / 3 ask / 4 deny
python -m orion_ai audit   --rules policy.json --capability network.egress
```

## Qué NO existe

- El runtime del agente (no hay modelo ni tool-calling que consuma estas
  decisiones).
- Persistencia de la auditoría en journald (hoy vive en memoria del proceso).
- `ai/core` e `ai/interfaces` siguen sin código.

Contrato: `tests/unit/test_ai_policy_and_server_profile.py` (`PolicyEngineTest`).
