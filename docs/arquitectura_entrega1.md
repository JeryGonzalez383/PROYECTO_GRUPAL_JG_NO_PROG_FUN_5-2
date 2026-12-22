# UPSE — FACSISTEL · Carrera de Software · Programación Funcional (5.° Semestre)

## Entrega Parcial 1: Especificación y Arquitectura Funcional

- **Proyecto:** Motor Funcional de Procesamiento, Análisis y Alertas de Flujos de Datos
- **Dominio:** Agregador Logístico (ingesta asíncrona, normalización, métricas y detección de retrasos)
- **Docente:** Ing. Carlos Eduardo Muñoz Mendoza
- **Integrantes:**
  - Jeremy José González Loor
  - Nayeli Tatiana Ortega Matias
- **Semestre / Período:** 5/2 · 2026-2
- **Fecha:** 21 de diciembre de 2026
- **Repositorio Git:** [https://github.com/JeryGonzalez383/PROYECTO_GRUPAL_JG_NO_PROG_FUN_5-2](https://github.com/JeryGonzalez383/PROYECTO_GRUPAL_JG_NO_PROG_FUN_5-2)
- **Archivo de entrega final:** `docs/U5_Entrega1_Gonzalez_Loor_Jeremy_Ortega_Matias_Nayeli_Arquitectura.pdf`

---

## Índice

1. [Definición del problema y dominio](#1-definición-del-problema-y-dominio)
2. [Clasificación funcional (Datos, Cálculos y Acciones)](#2-clasificación-funcional-datos-cálculos-y-acciones)
3. [Diagrama de arquitectura (Functional Core / Imperative Shell)](#3-diagrama-de-arquitectura-functional-core--imperative-shell)
4. [Contratos inmutables y manejo de fallos (Option vs. Result)](#4-contratos-inmutables-y-manejo-de-fallos-option-vs-result)
5. [Plan de trabajo (10 h AA) y estructura del repositorio](#5-plan-de-trabajo-10-h-aa-y-estructura-del-repositorio)

---

## 1. Definición del problema y dominio

El **Agregador Logístico** consolida eventos de seguimiento provenientes de múltiples fuentes heterogéneas (`carrier_a_csv`, `carrier_b_json`, `api_hub_ec`). Cada evento contiene identificador de rastreo, SKU, estado operativo, fecha estimada de entrega (`eta_utc`), fecha real reportada (`actual_utc`, opcional), peso en kilogramos, monto y moneda.

El sistema transforma el flujo a través de un pipeline declarativo que produce tres salidas:
1. **Reportes consolidados (`ReporteMetricas`):** totales recibidos, válidos, en cuarentena, retrasados, monto total normalizado en USD, peso total en kg, retraso promedio y conteos por estado/severidad.
2. **Alertas de retraso (`AlertaRetraso`):** emitidas cuando un envío supera la tolerancia de su política SLA aplicable, clasificadas en `MEDIA`, `ALTA` o `CRITICA` mediante *pattern matching*.
3. **Cola de cuarentena (`ErrorDominio`):** registros con errores explícitos de parseo o dominio (por ejemplo, `ENV-1007` con fecha inválida y `ENV-1008` con peso negativo), conservando trazabilidad completa sin contaminar métricas.

La muestra inicial de **10 registros** se encuentra en [`data/muestra_envios.json`](../data/muestra_envios.json).

---

## 2. Clasificación funcional (Datos, Cálculos y Acciones)

| Categoría | Responsabilidad | Ejemplos en el código | Garantía |
| :--- | :--- | :--- | :--- |
| **Datos (Inmutables)** | Modelar envíos, políticas SLA, alertas, métricas, errores y tipos monádicos. | `EnvioCrudo`, `EnvioNormalizado`, `PoliticaSLA`, `AlertaRetraso`, `ReporteMetricas`, `ErrorDominio`, `Option`, `Result` | `@dataclass(frozen=True, slots=True)` y `tuple` |
| **Cálculos (Funciones puras)** | Parsear, validar, normalizar moneda, calcular retraso, evaluar SLA y agregar métricas. | `parsear_fecha_utc`, `parsear_envio`, `clasificar_estado_envio`, `clasificar_severidad`, `crear_evaluador_sla`, `consolidar_metricas`, `ejecutar_pipeline` | Sin I/O, sin reloj global, sin mutación y sin `try/except` |
| **Acciones (Efectos secundarios)** | Ingesta concurrente con `asyncio`, lectura lazy de archivos, consola y exportación JSON. | `ingestar_fuentes_async`, `leer_json_lazy`, `guardar_reporte`, `guardar_cuarentena`, `imprimir_resumen` | Aisladas en `src/shell/` con decoradores (`log_accion`, `medir_tiempo`, `reintentar`) |

---

## 3. Diagrama de arquitectura (Functional Core / Imperative Shell)

```mermaid
flowchart LR
    subgraph Shell_In ["Imperative Shell (Entrada)"]
        A1["data/muestra_envios.json / CSV / API"] --> A2["ingestar_fuentes_async (asyncio + lazy)"]
        A2 --> A3["Decoradores: log_accion, medir_tiempo, reintentar"]
    end

    subgraph Core ["Functional Core (Núcleo Puro)"]
        C1["1. Parseo y validación (Result)"] --> C2["2. Normalización USD y retraso (Option)"]
        C2 --> C3["3. Evaluación SLA (closure + match/case)"]
        C3 --> C4["4. Agregación de métricas (map/filter/reduce)"]
    end

    subgraph Shell_Out ["Imperative Shell (Salida)"]
        S1["reporte_metricas.json"]
        S2["cuarentena.json"]
        S3["Resumen en consola"]
    end

    A3 --> C1
    C4 --> S1
    C4 --> S2
    C4 --> S3
```

---

## 4. Contratos inmutables y manejo de fallos (Option vs. Result)

| Escenario / Caso de entrada | Tipo de fallo | Modelo | Comportamiento en el código |
| :--- | :--- | :--- | :--- |
| `actual_utc` nulo (`ENV-1005`) | Ausencia de valor | `Option` (`Nothing`) | Se excluye del cálculo de retraso cerrado sin fallar. |
| No existe SLA específico para un SKU o fuente | Ausencia de valor | `Option` (`Nothing`) | `.unwrap_or(SLA_POR_DEFECTO)` aplica SLA general de 2.0 h. |
| Fecha malformada (`ENV-1007`: `"fecha_invalida"`) | Error explícito | `Result` (`Err`) | `ErrorDominio(codigo="ERR_PARSE_FECHA")` → cola de cuarentena. |
| `peso_kg <= 0` (`ENV-1008`: `-1.5`), `monto < 0` o moneda no soportada | Error explícito | `Result` (`Err`) | `ErrorDominio(codigo="ERR_DOM_PESO" / "ERR_DOM_MONTO" / "ERR_DOM_MONEDA")` → cuarentena. |
| Timeout o fallo de I/O al leer fuente externa | Fallo de I/O | `Result` en Shell + retry | Decorador `@reintentar` en `src/shell/decorators.py`; nunca entra al núcleo puro. |

---

## 5. Plan de trabajo (10 h AA) y estructura del repositorio

- **Horas 1–2:** Definición del dominio, muestra de 10 envíos (`data/muestra_envios.json`) y reglas SLA.
- **Horas 3–5:** Matriz Datos/Cálculos/Acciones, diagrama Core/Shell y tabla `Option`/`Result`.
- **Horas 6–8:** Inicialización del repositorio, estructura de carpetas y prototipo de contratos inmutables (`src/core/` y `src/shell/`).
- **Horas 9–10:** Pruebas iniciales (`tests/test_contracts.py`), revisión de coherencia entre PDF y código, y *commit* fechado en GitHub.
