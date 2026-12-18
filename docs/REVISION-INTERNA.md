# Revisión interna

## Procedimiento por versión

Desde un clon limpio:

```bash
bash setup.sh --unity
.venv/bin/python tools/test_map.py
.venv/bin/python tools/check.py example/map/cerro-luz.jbrmap example/resort.json
.venv/bin/python tools/audit.py example/map/cerro-luz.jbrmap \
  --chunks 1 --spawns 2 --native 2 --custom 8 --parts 8 --colliders 0 --jib 0 --meshes 7 --textures 4
sha256sum build/demo/cerro-luz.jbrmap example/map/cerro-luz.jbrmap
bash unity-test.sh
```

1. **Generación.** Revisa `report.json`, `preview.png` y perfiles. Exige caída neta positiva por tramo, subida máxima desde el mínimo anterior ≤0,50 m y percentil 90 de inclinación lateral ≤4°. Inspecciona además curvas, cruces, máximos puntuales, accesos y transiciones. En un centro real contrasta anchos, nombres y clasificación con la tabla de fuentes.
2. **Lectura.** `check.py` decodifica R16 y ambas máscaras, comprueba recorrido, estaciones, velocidad, altura aproximada y 25 m iniciales. Espera el esquema del generador: un sector, ejes en coordenadas locales, remontes y salidas en el orden configurado. `audit.py` sirve también para otras exportaciones 0.5: verifica estructura y referencias, mallas, partes y colisiones. Cambia los recuentos esperados para cada versión y repite la auditoría sobre la copia reexportada. Sin expectativas pueden pasar inadvertidos objetos omitidos.
3. **Unity.** Revisa `import.log`, confirma que la escena persiste y compara inventario, texturas y alturas. `ExportHeightmapR16` trunca; un nivel equivale a `size-y/65535` metros. El collider puede cuantizar sobre 32766 intervalos. El control del pivote admite 4 cm más un nivel R16 y no sustituye el muestreo de suelas. Para un centro nuevo comprueba con rayos sobre el collider guardado los extremos y cantos de ambos esquís y mide el despeje del cable en todos los vanos.
4. **Juego.** Prueba cada salida en frío y al reiniciar; anota velocidad, rebotes, atascos y control. Recorre cada bifurcación, señal, acceso y arrastre. Prueba rails en ambos sentidos y varias velocidades. Revisa visibilidad lejana, parpadeos, colisiones invisibles, tiempos de carga, FPS y memoria en zonas densas. Registra versión de juego, equipo y resultado.
5. **Publicación.** Regenera en carpeta nueva. Registra hash, versiones, fuentes, limitaciones y capturas autorizadas. Revisa el índice de Git y descarta rutas personales, credenciales y datos restringidos. Conserva ediciones anteriores.

## Cerro Luz 1.0 · formato 0.5

- Linux, Python 3.12 y 3.14. Las cuatro pruebas cubren regeneración, conversión de GeoJSON, rechazo de máscara no lineal y velocidad alterada.
- SHA-256 de la entrega generada con Python 3.14.10: `202c20ae21fc204cdcaa823c7ad778e17952f10b6f4ad66008b0bf80d3fd2c43`. En los dos entornos ensayados cambiaron los bytes de compresión gzip; los contenidos descomprimidos coincidieron.
- Un terreno 513², máscaras 512², dos remontes, dos salidas, dos carteles y seis lotes con 160 balizas. Siete mallas y cuatro texturas. Los ocho objetos propios son visuales. El terreno tiene su propio `TerrainCollider`.
- Alba: desnivel 72,26 m, p90 lateral 0,002°. Brisa: 68,17 m, p90 0,003°. Sin contrapendientes medidas en el eje. Son cifras de un ejercicio sintético.
- Unity 6000.3.12f1, URP 17.3.0 y Map Tools 0.5.0 (`9b8d9f0`): importación, guardado, reapertura y reexportación superados. Inventario conservado; p90 de la copia 0,004° y 0,006° respectivamente.
- Pendiente de prueba en Jibbers: vehículos y despeje efectivo, contacto de esquís, accesos, aspecto y rendimiento. La plantilla de prueba no automatiza esas comprobaciones.
