# Informes de investigación

Cada empresa puede tener dos archivos:

- `TICKER.md`: el informe completo, en Markdown.
- `TICKER.json`: la ficha estructurada que leen la lista y la página. El esquema está en `schema.json`.

Si un número no está verificado, va `null`. No se inventa.

## Cuándo un análisis cuenta como completo

`analysis_status` debe ser `completed`. Además la fecha `analysis_date` debe tener menos de 12 meses. `review_required`, `incomplete` y `pending` no cierran la investigación.

En el Markdown, la acción `INVESTIGACIÓN INCOMPLETA` o un marcador `incompleto` también dejan el informe abierto.

## Metodología previa

Si `methodology_version` es `previa`, el informe es anterior a la estructura de 25 secciones. La rutina diaria debe rehacerlo.

## Estructura del Markdown nuevo

H1: `# NOMBRE — TICKER`

Luego líneas `Etiqueta: valor`:

- Fecha de análisis
- Última actualización
- Último precio disponible
- Fecha del precio
- Últimos EEFF disponibles
- Período histórico analizado
- Clasificación cuantitativa
- Precio máximo del screener
- Versión de la metodología
- Commit del repositorio
- Nivel de confianza del análisis

Después, estas secciones H2:

1. Resumen ejecutivo
2. Historia de la empresa
3. Modelo de negocio y economía unitaria
4. Clientes, demanda y crecimiento
5. Industria, competencia y ventajas competitivas
6. Regulación, concesiones y derechos económicos
7. Controlador y gobierno corporativo
8. Estados financieros históricos
9. Calidad de las utilidades y análisis forense
10. Endeudamiento y resistencia financiera
11. Asignación de capital y reinversión
12. Dividendos y capacidad de distribución
13. Comportamiento durante crisis
14. Liquidez bursátil
15. Múltiplos históricos y valoración relativa
16. Valoración fundamental independiente
17. Rentabilidad esperada y precios de entrada
18. ¿Pasó por mérito o por excepción?
19. Riesgos estructurales a 30 años
20. Red Team — Cómo podríamos perder dinero
21. Qué tendría que ocurrir para vender
22. Qué monitorear
23. Evaluación final
24. Veredicto para 30 años
25. Fuentes, información pendiente e historial de cambios

La acción de la sección 24 es una de: `COMPRAR CON MARGEN DE SEGURIDAD`, `ACUMULAR GRADUALMENTE`, `ESPERAR MEJOR PRECIO`, `ESPERAR RESOLUCIÓN DE RIESGO MATERIAL`, `DESCARTAR`, `INVESTIGACIÓN INCOMPLETA`.

## Cola

El proceso diario escribe `cartera/data/research_queue.json`. Primero van las empresas en COMPRAR cuantitativo sin investigación, después las más cercanas al precio máximo, y las investigaciones vencidas o marcadas `review_required`.
