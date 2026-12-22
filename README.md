# Agregador Logístico FP — Entrega Parcial 1

Motor funcional de procesamiento, análisis y alertas de flujos de datos logísticos,
implementado en **Python 3.10+** bajo el patrón arquitectónico **Functional Core / Imperative Shell**
(enfoque *Grokking Simplicity*).

**Universidad:** UPSE — FACSISTEL · Carrera de Software · Programación Funcional (5/2 · Período 2026-2)  
**Docente:** Ing. Carlos Eduardo Muñoz Mendoza  
**Integrantes:** Jeremy José González Loor, Nayeli Tatiana Ortega Matias  
**Actividad:** Unidad 5 · Entrega Parcial 1: Especificación y Arquitectura Funcional (10 h AA)

---

## Estructura del repositorio

```text
agregador-logistico-fp/
├── README.md                              # Descripción, arquitectura y cómo ejecutar
├── pyproject.toml                         # Dependencias y configuración pytest/mypy
├── docs/
│   ├── U5_Entrega1_Gonzalez_Loor_Jeremy_Ortega_Matias_Nayeli_Arquitectura.pdf # Informe final (Entrega Parcial 1)
│   └── arquitectura_entrega1.md           # Especificación técnica en Markdown
├── data/
│   └── muestra_envios.json                # Los 10 registros de prueba inicial
├── src/
│   ├── core/                              # FUNCTIONAL CORE (datos inmutables y funciones puras)
│   │   ├── models.py                      # EnvioCrudo, EnvioNormalizado, PoliticaSLA, AlertaRetraso, ReporteMetricas, ErrorDominio
│   │   ├── monads.py                      # Option (Some/Nothing) y Result (Ok/Err)
│   │   ├── rules.py                       # Pattern matching, closures de SLA y validaciones puras
│   │   └── pipeline.py                    # Composición pura con map, filter, reduce y lambdas
│   └── shell/                             # IMPERATIVE SHELL (I/O, asincronía y decoradores)
│       ├── ingest_async.py                # Ingesta concurrente con asyncio y generadores lazy
│       ├── decorators.py                  # Logging, timing y retry en la capa impura
│       └── reporters.py                   # Salida a consola, archivo JSON y cuarentena
└── tests/
    └── test_contracts.py                  # Pruebas de inmutabilidad, Option/Result y match/case
```

---

## Arquitectura Functional Core / Imperative Shell

```text
+--------------------------------------------------------------------------+
| IMPERATIVE SHELL                                                         |
|  [CSV Carriers] [JSON Feeds] [API Tracking] --(asyncio)--> [Ingesta]     |
|                                                                |         |
|  [Decoradores: timing, retry, logging]        +------------+   v         |
|                                         ^     | CORE FUNC. |             |
|  [Reportes JSON / Alertas / Consola /   |     | 1. Parseo  |             |
|   Cuarentena]                           |     | 2. Norm.   |             |
|        +-----(efectos de salida)--------+     | 3. SLA     |             |
|                                               | 4. Métrica |             |
+-----------------------------------------------+------------+-------------+
```

### Matriz Funcional (Datos, Cálculos y Acciones)

| Categoría | Responsabilidad | Ejemplos en el sistema | Regla / Garantía |
| :--- | :--- | :--- | :--- |
| **Datos (Inmutables)** | Modelar envíos, reglas SLA, alertas, reportes y tipos monádicos. | `EnvioCrudo`, `EnvioNormalizado`, `PoliticaSLA`, `AlertaRetraso`, `ReporteMetricas`, `ErrorDominio`, `Option`, `Result` | `@dataclass(frozen=True, slots=True)` y `tuple` sin mutación *in-place*. |
| **Cálculos (Funciones puras)** | Parsear, validar, normalizar moneda/peso, calcular desfase, clasificar y agregar métricas. | `parsear_envio`, `parsear_fecha_utc`, `calcular_retraso`, `crear_evaluador_sla`, `clasificar_severidad`, `consolidar_metricas` | Deterministas, sin I/O, sin reloj global, sin estado mutable y sin `try/except`. |
| **Acciones (Efectos secundarios)** | Ingesta concurrente de archivos/APIs, consola, exportación JSON y cuarentena. | `ingestar_fuentes_async`, `leer_json_lazy`, `guardar_reporte`, `guardar_cuarentena`, `imprimir_resumen` | Aisladas en `src/shell/` con decoradores (`log_accion`, `medir_tiempo`, `reintentar`). |

---

## Cómo ejecutar en Visual Studio Code

1. Abrir la carpeta `agregador-logistico-fp` en VS Code (`code agregador-logistico-fp`).
2. Abrir la terminal integrada (`Ctrl + ñ` o ``Ctrl + ` ``).
3. Ejecutar el pipeline de ejemplo:
   ```powershell
   python -m src.shell.ingest_async
   ```
   Esto leerá `data/muestra_envios.json`, imprimirá el resumen en consola y generará:
   - `output/reporte_metricas.json`
   - `output/cuarentena.json`
4. Ejecutar las pruebas con `pytest`:
   ```powershell
   python -m pip install pytest mypy
   python -m pytest
   ```
5. Verificar tipado estático con `mypy`:
   ```powershell
   python -m mypy src
   ```
