# Del centro de esquí al GeoTIFF y los ejes

## Fuentes y permisos

| Recurso | Uso y precauciones |
|---|---|
| Web oficial, plano de temporada y parte de nieve | Inventario, estado, accesos, leyenda y nombres. Los planos panorámicos deforman distancias. Guarda enlace y fecha. |
| LiDAR o DTM del instituto geográfico local | Preferible para el suelo desnudo. Verifica si incluye nieve, el datum vertical, resolución y condiciones de reutilización. |
| [Google GEM-15](https://developers.google.com/earth-engine/datasets/) | Para un DTM de 15 m comprueba la ficha de la versión y tesela. En Valle Nevado se usó GEM-15 v1.1.0, CC BY 4.0, con el crédito «This dataset is produced by Google» y descripción del recorte e interpolación. |
| [Copernicus DEM GLO-30](https://registry.opendata.aws/copernicus-dem/) | DSM de unos 30 m útil para contexto, huecos y horizonte. Puede incluir vegetación y edificios. Conserva el aviso y la atribución que exija la licencia de la edición. |
| [OSM](https://www.openstreetmap.org/copyright), [Geofabrik](https://download.geofabrik.de/), [Overpass Turbo](https://overpass-turbo.eu/) | Ejes, huellas, torres y estaciones. Atribuye © OpenStreetMap contributors, ODbL 1.0. Revisa las obligaciones sobre bases derivadas y su distribución. |
| Ortofotos autorizadas, webcams y fotografías propias | Contrasta anchos, siluetas, colores y orientación. Ver una imagen en línea no implica permiso para redistribuirla o calcarla. |

Mantén `local/<id>/fuentes.md` con proveedor, URL, fecha de captura y descarga, licencia, versión, EPSG, datum vertical, resolución, SHA-256, transformación y permiso de publicación. Separa originales y derivados. No publiques PDFs, ortofotos, fotos o DEM con derechos sin resolver. Cita también las fuentes en la entrega pública.

## Preparar el terreno en QGIS

1. Ubica el centro en el mapa. Escoge el CRS proyectado de la zona, por ejemplo WGS84 / UTM zona 19S = EPSG:32719. Verifica hemisferio y que las unidades sean metros. Define un cuadrado que abarque base, cimas y frenadas. Anota esquina **suroeste** `[este,norte]` como `origin` y longitud del lado como `side_m`.
2. Descarga las teselas necesarias. Para Copernicus busca en el [índice público](https://copernicus-dem-30m.s3.amazonaws.com/) la esquina entera suroeste: latitud −33,4 y longitud −70,3 corresponden a `S34_00_W071_00`. Ejemplo de [GeoTIFF para esa tesela](https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_S34_00_W071_00_DEM/Copernicus_DSM_COG_10_S34_00_W071_00_DEM.tif). Sustituye ambos códigos en carpeta y archivo para tu ubicación. Revisa teselas adyacentes y cobertura.
3. Abre los rásteres, inspecciona metadatos, vacíos y cotas. Si hay varias teselas compatibles, crea un mosaico virtual. Usa **Reproyectar** para cambiar de CRS; asignar otro EPSG a los mismos números desplaza los datos. Recorta con varias celdas extra por lado. Exporta banda única GeoTIFF Float32 con alturas físicas en metros y NoData declarado. Evita imágenes de sombreado, paletas RGB y capturas de pantalla.
4. Para rellenar vacíos, reproyecta el DEM secundario a la misma rejilla y compara cotas en terreno estable común. Corrige el datum antes de sustituir solo píxeles ausentes. Documenta el área interpolada. Inspecciona curvas de nivel y perfiles para localizar costuras. Un hueco grande bajo una pista requiere otra fuente.
5. Verifica base, cima y un punto lateral con cotas fiables. Un error constante sugiere datum; uno creciente, unidades o escala; una inversión norte-sur, orientación de filas. `tools/build.py` remuestrea con interpolación bilineal sobre vértices y convierte la primera fila norte del ráster en la última de Unity. `X=este−origenE`, `Z=norte−origenN`, `Y=cota`.

El paso horizontal es `side_m/(resolution−1)`. Elige 257, 513, 1025, 2049 o 4097 muestras por lado. Para 5.500 m, 4097 da 1,34 m por vértice. Esta densidad permite esculpir; la precisión del levantamiento sigue limitada por el DEM. Para pruebas rápidas recorta el sector antes de bajar la resolución. Una grilla 4097² con varios campos Float64 requiere varios GB de RAM.

### DEM regional para el horizonte

El campo `horizon.dem` es un segundo GeoTIFF de mayor extensión que el del sector. Debe cubrir el cuadrado jugable más `horizon.extent_m` metros por cada lado. Puede estar en otro CRS: se transforman las coordenadas antes de muestrear. Usa la misma cota física y datum vertical que el sector; para el fondo lejano basta una resolución gruesa (30–150 m) con NoData relleno. En Cerro Luz, `example/relief.py` escribe `relieve.tif` (8 m) y `horizonte.tif` (60 m, 14,5 km) desde la misma función sintética. No hace falta que el DEM regional sea exacto dentro del sector: el anillo del horizonte toma las cotas R16 del borde jugable y mezcla hacia el DEM regional fuera de él. Si usas otra fuente para el contexto, documenta su procedencia, licencia y transformación en `local/<id>/fuentes.md`.

## Trazados confirmados

En Overpass Turbo encuadra un sector pequeño y exporta GeoJSON tras ejecutar:

```text
[out:json][timeout:40];
(
  way["piste:type"="downhill"]({{bbox}});
  way["aerialway"]({{bbox}});
  node["aerialway"~"^(station|pylon)$"]({{bbox}});
  way["building"]({{bbox}});
);
out geom;
```

Para una región grande filtra el PBF local de Geofabrik. Conserva IDs y revisa relaciones, nombres alternativos, tramos duplicados y áreas. OSM puede omitir pistas o conservar clausuradas. Cruza cada eje con el plano oficial. Si solo tienes un polígono, dibuja su eje sobre una referencia geográfica permitida y anota la estimación. Si faltan referencias fiables, deja el tramo fuera del mapa y registra la duda.

En QGIS crea una capa de líneas y copia únicamente las geometrías aprobadas. Usa el [GeoJSON de muestra](../example/routes.geojson) como plantilla. Exporta en EPSG:4326, longitud antes que latitud, una `FeatureCollection` de `LineString`. El conversor espera:

- En todas: `name`, `source` (referencia comprobable), `type`.
- `type=run`: `grade` igual a una clave de `grades`, `width` en metros, eje desde arriba hacia abajo. Usa un nombre único por tramo en el prototipo. Suaviza giros antes de exportar y evita puntos repetidos.
- `type=lift`: dos vértices, base y cima, `kind` (`chairlift`, `gondola`, `tbar` o `ropetow`), `exit` igual al nombre del tramo de salida y `speed` en m/s para el esquiador. Un recorrido con cambios de dirección requiere adaptar el modelo; conserva los datos originales.

Elimina estaciones puntuales, polígonos y edificios de esta capa de entrada. Guárdalos aparte para autoría. Revisa el resultado con [los comandos del manual](USUARIO.md). Las coordenadas de Cerro Luz son sintéticas, incluso donde coincidan con ubicaciones geográficas reales.
