# Revisión interna

## Procedimiento por versión

Desde un clon limpio:

```bash
bash setup.sh --unity
.venv/bin/python -m unittest discover -s tools -p 'test_map.py'
.venv/bin/python tools/check.py example/map/cerro-luz.jbrmap example/resort.json
.venv/bin/python tools/audit.py example/map/cerro-luz.jbrmap \
  --chunks 1 --spawns 2 --native 2 --custom 94 --parts 94 --colliders 516 --jib 0 --meshes 68 --textures 10
sha256sum build/demo/cerro-luz.jbrmap example/map/cerro-luz.jbrmap
bash unity-test.sh
```

1. **Generación.** Revisa `report.json`, `preview.png`, `horizonte.png` (si existe) y perfiles. Exige caída neta positiva por tramo, subida máxima desde el mínimo anterior ≤0,50 m y percentil 90 de inclinación lateral ≤4°. Inspecciona curvas, cruces, máximos puntuales, accesos, transiciones y el relieve fuera de pista. En un centro real contrasta anchos, nombres y clasificación con la tabla de fuentes.
2. **Lectura.** `check.py` decodifica R16 y ambas máscaras, comprueba recorrido, estaciones, velocidad, altura aproximada y 25 m iniciales. Si hay balizas, comprueba en coordenadas de la máscara que cada una queda en nieve profunda y fuera de nieve pisada, que los bordes corresponden al contorno pisado real (sin filas divisorias en fusiones) y que el espaciamiento 3D es el doble de la referencia previa. Si el bloque `barriers` está activo, verifica que cada panel es vertical, mide su base y remate contra la superficie de nieve, rechaza paneles sobre el área esquiando, exige al menos `mast_clearance_m` para las torres y recuenta accesos y casetas. Con `off_piste` comprueba la máscara roja, que no queda nieve bajo la roca expuesta y que cada bloque tiene contacto convexo propio. Con `horizon` comprueba que cada arista del borde R16 pertenece a la malla, que no hay normales descendentes, la coincidencia vertical de la costura y los cuatro muros. `audit.py` verifica estructura y referencias de otras exportaciones 0.5; repite la auditoría con recuentos esperados sobre la copia reexportada.
3. **Unity.** Revisa `import.log`, confirma que la escena persiste y compara inventario, texturas, alturas, contactos y mallas. `ExportHeightmapR16` trunca; un nivel equivale a `size-y/65535` metros. El collider puede cuantizar sobre 32766 intervalos. El control del pivote admite 4 cm más un nivel R16 y no sustituye el muestreo de suelas. Para un centro nuevo comprueba con rayos sobre el collider guardado los extremos y cantos de ambos esquís, la convexidad de las rocas y el despeje del cable en todos los vanos.
4. **Juego.** Prueba cada salida en frío y al reiniciar; anota velocidad, rebotes, atascos y control. Recorre cada bifurcación, señal, acceso y barrera. Prueba las colisiones de los bloques de roca desde varios lados, el muro perimetral y las esquinas. Revisa visibilidad lejana, parpadeos, costura del horizonte, tiempos de carga, FPS y memoria en zonas densas. Registra versión de juego, equipo y resultado.
5. **Publicación.** Regenera en carpeta nueva. Registra hash, versiones, fuentes, limitaciones y capturas autorizadas. Revisa el índice de Git y descarta rutas personales, credenciales y datos restringidos. Conserva ediciones anteriores.

## Cerro Luz 1.1 · formato 0.5

- Linux, Python 3.12.15 (entorno `.venv` del proyecto) y dependencias de `requirements.txt`. Las diez pruebas cubren regeneración, conversión GeoJSON, máscara no lineal, velocidad alterada, altura de barrera, contacto convexo de roca, máscara de roca, fondo de montañas duplicado, muro de horizonte ausente y compatibilidad con una configuración sin los bloques nuevos.
- SHA-256 de la entrega generada: `c75e613bd358286da334f6c6734bb2d42d9743a4ad92f59a269ff2ef8019fa21`. El archivo de `build/demo/` y el de `example/map/` coinciden.
- Terreno 513², máscaras 512², dos remontes y dos salidas. **94 objetos propios, 94 partes, 516 colisiones, 68 mallas y 10 texturas**. Cuatro lados de horizonte, 36 bloques con `MeshCollider` convexo, dos casetas y ocho alas de acceso.
- Alba: desnivel 72,26 m, p90 lateral 0,005°; Brisa: 68,17 m, p90 0,006°. El relieve de nieve profunda fuera de pista tiene una RMS de 0,852 m y un cambio máximo de 4,152 m; la roca ocupa el 20,44 % de la máscara. La torre más próxima queda a 11,0 m del área esquiando.
- **Barreras:** 236 paneles de madera, 214 de malla azul y 24 de acceso (8 alas de 3 paneles). Todas las cajas de panel son verticales y la diferencia entre su base/remate y la superficie de nieve es inferior a 0,09 m (incluye el nivel R16 de 3,07 mm). Ningún panel exterior cruza el área esquiando. Las dos casetas están junto a las terminales de la silla Sol.
- **Costura del horizonte:** las 4 mallas contienen las 513 aristas de cada lado del borde R16 y la discrepancia vertical máxima en origen es 0,0001 m. Los cuatro muros cubren todo el rango de altura del terreno.
- Unity 6000.3.12f1, URP 17.3.0 y Map Tools 0.5.0 (`9b8d9f0`): importación, guardado, reapertura y reexportación superados en una copia limpia. La copia conservó los 94 objetos, 94 partes, 516 colisiones, 68 mallas y 10 texturas, incluidas las mallas convexas de las rocas y los muros. La costura máxima en la copia fue 0,0031 m (un nivel R16) y el p90 de las pistas 0,009° y 0,011°.
- Pendiente de prueba manual en Jibbers: contacto y estabilidad de esquís, colisiones convexas de bloques y muros, legibilidad y aspecto del horizonte desde las salidas, rendimiento con las mallas de barrera y las casetas, y el control de las dos salidas. Las pruebas de Python y Unity no sustituyen esa experiencia.

## Cerro Luz 1.0 · formato 0.5 (histórico)

- Entrega anterior a las sensibilidades de 1.1, conservada en el historial de Git (commit `fbbc4f5`). Cuatro pruebas; mapa de 7 mallas y 4 texturas, sin barreras, rocas, horizonte ni muros. SHA-256: `202c20ae21fc204cdcaa823c7ad778e17952f10b6f4ad66008b0bf80d3fd2c43`.
- El generador mantiene compatibilidad hacia atrás: si `horizon`, `off_piste` y `barriers` se omiten, produce el mapa básico de 8 objetos propios y solo el `TerrainCollider` del sector. La prueba `test_optional_features_can_be_omitted` lo cubre.
