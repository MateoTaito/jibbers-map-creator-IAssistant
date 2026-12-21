# Manual de usuario

## Usar el ejemplo sin instalar herramientas

Descarga [cerro-luz.jbrmap](../example/map/cerro-luz.jbrmap) como archivo original con **Download raw file**. En Linux nativo colócalo en `~/.config/Jibbers/Maps/`. Con otras instalaciones localiza la carpeta `Maps` que usa el juego. Conserva una copia si ya existe ese ID. Abre el selector de mapas locales y elige Cerro Luz. Prueba ambas salidas, recorre las barreras y el borde del sector, y comprueba las colisiones de los bloques de roca.

## Preparar el taller

Desde la raíz ejecuta `bash setup.sh`. Recomendado: Linux, Git y uv. Con uv se solicita Python 3.14 para un entorno nuevo; sin uv se usa `python3` o el ejecutable indicado en `PYTHON`. Usa Python 3.12–3.14 con ruedas disponibles para las versiones de [requirements.txt](../requirements.txt). Se necesita red en la primera instalación. Si falla `venv`, instala el componente de entornos virtuales de tu distribución. El script se puede repetir; regenera `build/demo/`.

- **Para mapas:** NumPy, Rasterio, pyproj, SciPy, Shapely y Pillow se instalan en `.venv`. Los comandos siguientes usan sus ejecutables directamente.
- **Para cartografía:** [QGIS](https://qgis.org/download/) permite revisar capas y exportar GeoJSON.
- **Para autoría:** [Blender](https://www.blender.org/download/) y [Unity Hub](https://unity.com/download), con Unity 6000.3.12f1 activado. `bash setup.sh --unity` inicializa el SDK fijado en Git. Para descargarlo necesitas un clon Git, no el ZIP de GitHub.
- **Para IA:** [OpenCode](https://opencode.ai/docs/) descubre `.opencode/agents/cartografo.md` al trabajar en esta carpeta. Usa el proveedor y modelo de tu sesión. Mantén credenciales fuera del proyecto.

El script informa de programas opcionales en el `PATH`. La instalación de aplicaciones gráficas y la activación de licencias son manuales.

## Crear otro centro

```bash
mkdir -p local/mi-centro
cp example/resort.json local/mi-centro/base.json
```

Edita `base.json`. Cambia `map.id` (1–36 letras ASCII, números, `_` o `-`), `name`, `author` y `mod_version`. Mantén `version: "0.5"` para este SDK. Cambia `dem` por el nombre del GeoTIFF local, `crs`, `origin`, `side_m`, `resolution` y la leyenda `grades`. Sigue la [guía geográfica](DATOS.md). Elige una carpeta de salida nueva para conservar versiones.

El prototipo mínimo no necesita nada más. Para acercarte al estilo del ejemplo, añade o ajusta estos bloques opcionales antes de generar:

- `horizon`: DEM regional (`dem`), alcance (`extent_m`), paso exterior (`step_m`), mezcla (`blend_m`), falda (`skirt_m`), muros (`walls`, `wall_thickness_m`, `wall_height_m`) y paleta neutra (`palette`). Genera además `horizonte.png` con el contexto alrededor del sector.
- `off_piste`: relieve irregular de la nieve profunda (`seed`, `wavelengths_m`, `amplitudes_m`, `edge_in_m`, `edge_fade_m`) y roca expuesta con bloques físicos (`rock.degrees`, `rock.blocks`, `rock.block_spacing_m`, `rock.size_m`). El terreno no se modifica sobre pistas, remontes ni salidas.
- `barriers`: alturas (`heights`), márgenes (`margin_m`), `guides` con nombre, tipo (`wood`, `net`, `metal`, `blue`) y coordenadas `[x,z]`, o `auto_kind` si no hay guías; `stations` activa las mallas de acceso y las casetas.
- En `lifts`, `masts_m` fija las torres por distancia desde la base; `lift_edits` permite cambiar parámetros del SDK como `slack`.

Todos los campos nuevos son opcionales: si faltan, el mapa conserva el comportamiento básico. El ejemplo actualizado de Cerro Luz activa todas las funciones y el archivo `example/map/report.json` sirve de referencia.

Puedes introducir directamente los campos `runs` y `lifts` del [ejemplo](../example/resort.json) o generar ambos desde una capa revisada:

```bash
.venv/bin/python tools/routes.py local/mi-centro/base.json local/mi-centro/ejes.geojson local/mi-centro/resort.json
.venv/bin/python tools/build.py local/mi-centro/resort.json build/mi-centro
.venv/bin/python tools/check.py build/mi-centro/mi-centro.jbrmap local/mi-centro/resort.json
.venv/bin/python tools/audit.py build/mi-centro/mi-centro.jbrmap --detalle
```

`routes.py` crea un archivo nuevo junto al DEM. Para introducir coordenadas manuales, guarda directamente como `resort.json` y omite la conversión. El nombre del mapa generado depende de `map.id`. `preview.png` muestra el plano y `report.json` resume desniveles, pendientes y recursos. Copia solo el `.jbrmap` al juego tras verificarlo.

**Para ensayar sin datos externos:** copia `example/resort.json`, `example/routes.geojson`, `example/relieve.tif` y `example/horizonte.tif` a una carpeta local. Cambia la anchura de Alba en el JSON o en la capa que vayas a convertir. Vuelve a generar y compara ambos planos. `example/relief.py` reconstruye los dos GeoTIFF ficticios y sobrescribe los incluidos.

## Diagnóstico

| Síntoma | Revisión |
|---|---|
| DEM incompleto | Comprueba origen suroeste, EPSG, cobertura, NoData y margen. |
| Pista invertida o subida | Comprueba el orden de puntos, el cruce más próximo y el perfil original. |
| Falla el p90 | Suaviza vértices, revisa anchos, desniveles en cruces y paso de la grilla. |
| Salida fuera de pista | Acerca su inicio a la cima y deja los primeros 30 m rectos, pisados y descendentes. |
| Unity no encuentra el editor | Usa `UNITY="/ruta/al/ejecutable/Unity" bash unity-test.sh`. Consulta `import.log` en la copia indicada. |
| Material rosa o textura ausente | Revisa URP, shader, Read/Write, referencias guardadas y nombres de recursos. |
| Falta espacio para una boca o caseta | Acerca la estación a terreno más llano, revisa `barriers.clear_zones_xz` o reduce márgenes de protección. |
| El horizonte no cubre el sector | Amplía `horizon.dem` o reduce `horizon.extent_m`; las cuatro esquinas y bordes deben quedar dentro del GeoTIFF. |
| Sin roca o bloques insuficientes | Revisa que `off_piste.rock.degrees` coincida con las laderas reales, que haya nieve profunda libre y que el DEM resuelva la pendiente. |
| Barrera sobre pista o altura incorrecta | Revisa las guías, `margin_m` y `heights`; el validador mide la altura desde la nieve y rechaza cruces. |
