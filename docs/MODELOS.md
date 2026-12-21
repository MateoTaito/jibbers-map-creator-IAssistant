# Autoría en Blender y Unity

## Crear la escena editable

```bash
bash setup.sh --unity
bash unity-test.sh
# Para otro centro generado por la plantilla:
bash unity-test.sh build/mi-centro/mi-centro.jbrmap local/mi-centro/resort.json
```

Usa un mapa propio de confianza. La prueba copia `unity/` a `build/unity.XXXXXXXX/`, crea una escena con `MapImporter.SpawnMap`, persiste los recursos, guarda y reabre. Exporta en `export/` dentro de esa copia y ejecuta `check.py` sobre el archivo reexportado: conserva las barreras, las casetas, las mallas `MeshCollider` convexas de las rocas, la costura del horizonte y sus muros. La carpeta del juego queda intacta. Reserva varios GB por copia.

Abre la copia indicada con Unity Hub y carga `Assets/Scenes/<id>_base.unity`. Comprueba que haya un recurso de pipeline URP asignado en Graphics y Quality antes de evaluar materiales. Guarda tu proyecto de autoría fuera de `build/` y conserva `Assets`, `Packages`, `ProjectSettings` y `.meta`. La carpeta de paquete copiada procede de un submódulo: en un repositorio nuevo vuelve a inicializarlo con el mismo commit.

**Save As comparte recursos.** Para una variante cambia `idOverride` y nombre en `MapExporter`. Duplica `TerrainData`, material y máscaras antes de esculpir. Reasigna los datos al terreno y `TerrainCollider`; asigna `_SnowMask` y `_SnowMask2` al material y las mismas texturas a `chunk.snowMask` y `chunk.snowMask2`. Evita modificar los prefabs compartidos. Regenerar desde Python no incorpora automáticamente ediciones manuales.

## Elegir la representación

| Necesidad | Implementación |
|---|---|
| Andarivel u otro modelo del catálogo | Prefab `MapObject`, ID y parámetros válidos. Respeta `forceUniformScale`. La malla de previsualización no se exporta como modelo propio. |
| Ladera, pista, transición amplia | `Terrain` y máscara. Para detalles más estrechos que el paso usa geometría propia. |
| Cajón, baranda, edificio o cartel propio | `CustomMapObject`, partes visuales y contactos independientes. Reutiliza mallas y materiales. |

## Ejercicio: cajón de 4 m

1. En Blender usa metros, escala de unidades 1. Guarda el `.blend` fuera de `Assets`. Crea un cubo de dimensiones XYZ `(0.60, 4.00, 0.50)`. Coloca la geometría sobre la base a Z=0, con origen en el centro de esa base. Aplica rotación y escala a una copia de exportación. Revisa normales exteriores, UV0, biseles y caras internas.
2. Exporta solo la malla estática seleccionada, sin padre: FBX, escala 1, unidades FBX, Forward `-Z`, Up `Y`, aplicar transformación y modificadores, triangular, sin animación. Esta receta es para una malla estática; revisa jerarquías por separado. Marca una esquina asimétrica para detectar inversiones.
3. Importa en `Assets/Models/`. Activa **Read/Write** y verifica tamaño local XYZ `(0.60, 0.50, 4.00)`. Arriba es +Y, avance +Z. Si cambia el tamaño por un factor 100, corrige las unidades antes de instanciar.
4. Organiza así el módulo, con raíz activa, escala unitaria y sin raíces propias anidadas:

```text
Mapa [MapExporter]
├── Salida [MapSpawnPoint]
└── Terrain [Terrain, TerrainCollider]
    └── MapObjects (mapObjectContainer)
        └── Caja04 [CustomMapObject: Jib, LocalBody]
            ├── Visual [MeshFilter, MeshRenderer]
            └── Contacto [BoxCollider: center=(0,.25,0), size=(.60,.50,4)]
```

5. Alinea el canto con la entrada, comprueba la parte superior a 0,50 m de la base y revisa los gizmos verde y azul. Separa soportes `Generic` de la superficie `Jib`. La nieve propia usa `Snow`. Para una curva en planta prueba cajas por segmento y `PerBodyYUpZForward`; para arcos verticales, X transversal y `LocalBodyRightProjected`. Revisa continuidad en las juntas.

## Materiales y contactos

- Usa `Custom/CustomObjectLit` o `Custom/CustomObjectUnlit`. Hornea materiales procedurales a texturas. Albedo en sRGB; máscaras y datos en lineal. Verifica una asignación por submalla. El importador de la plantilla está pensado para el albedo de los carteles y balizas; revisa los importadores de normales y mapas de datos de cualquier ampliación.
- Evita nombres repetidos: el exportador usa rutas sin extensión y nombres de subrecursos. Las transformaciones de partes `local-position` y `local-rotation` del formato 0.5 se escriben en coordenadas mundiales. Comprueba tras reabrir. Evita escalas negativas, nulas o rotaciones con escala no uniforme heredada.
- Usa cajas, esferas o cápsulas. Un `MeshCollider` exige malla legible y convexa. No añadas `MeshFilter` al proxy de contacto. Una raíz con solo colisiones y sin visual ni luz compatible puede omitirse. No confíes en `isTrigger`, `enabled=false` ni `timedVisibility` para excluir contactos.
- Un tag `Generic`, `Snow` o `Jib` en el objeto del collider puede cambiar la superficie heredada. Verifica su existencia y revisa tras importar: Map Tools 0.5 puede perder estos tags. Revisa pérdida de texturas, colisiones y superficies con [la auditoría](REVISION-INTERNA.md).
- Para rendimiento comparte materiales, agrupa decoración próxima y usa `LODGroup` en modelos complejos. Reserva `disableDistanceCulling` para hitos lejanos.

## Exportar una edición

Marca el sector para exportar y revisa `mapObjectContainer` y salidas activas. Usa un ID libre. El botón Export puede escribir directamente sobre el mapa instalado. Para una prueba usa `exporter.Export(directorioAbsoluto + "/")` desde un método de Editor, con `enableLogs` y `enableBreakdown`. Confirma el archivo nuevo y revisa avisos aunque aparezca `Saved to:`. Para actualizar una publicación conserva su ID y aumenta `mod-version`.
