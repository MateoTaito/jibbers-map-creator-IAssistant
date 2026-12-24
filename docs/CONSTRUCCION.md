# Del relieve a una bajada jugable

## Pistas y nieve

1. Conserva el DEM original. Muestra el eje aproximadamente cada metro, extrae alturas y calcula la tangente y la normal en planta. Comprueba que inicio y final siguen la pendiente. Mantén la escala vertical real como punto de partida. Si se exagera el desnivel, registra factor y cota de referencia y recalcula todos los anclajes.
2. Suaviza el perfil longitudinal y corrige pequeñas subidas con regresión isotónica descendente. Investiga mesetas largas: pueden revelar un trazado equivocado. Mantén cambios de pendiente naturales y frenadas; revisa cortes en las curvas cerradas.
3. **Nivela siempre la sección transversal completa.** Para cada vértice próximo proyecta al eje y asigna la altura del perfil en esa distancia menos `cut_m` (0,60 m en el ejemplo). El ancho `width` es total. Exige al menos seis intervalos de rejilla a lo ancho. En el exterior recupera el DEM gradualmente con una transición cúbica `blend_m` (5 m, mínimo dos intervalos). Revisa taludes a ambos lados: una plataforma en ladera puede necesitar relleno en el lado bajo.
4. Combina pesos en solapes, sin descontar el rebaje dos veces. Para cruces con cotas incompatibles fija una cota de unión y reajusta ambos perfiles antes de mezclar. Recorre los enlaces en cada sentido permitido. Evita escalones y depresiones que atrapen al jugador.
5. El prototipo pinta profundidad exterior `powder_m` (0,75 m) y cero sobre lo pisado. Mantén máscaras lineales, alfa para profundidad y segunda máscara para sentido de caída según Map Tools 0.5. Las muestras de máscara son centros de celda; las del terreno son vértices. Repintar no corrige una contrapendiente física. Si elevas también el terreno exterior, mide la superficie combinada para evitar duplicar el desnivel.
6. Codifica `round((altura−base)/rango × 65535)` en R16 little-endian. Verifica límites antes de convertir. Relee los enteros y coloca todo sobre la superficie resultante. Inspecciona cada metro el desnivel acumulado desde el mínimo anterior y el ángulo entre puntos a ±32 % del ancho. Umbrales y pruebas en [revisión](REVISION-INTERNA.md).

## Nieve profunda irregular y rocas físicas

El bloque opcional `off_piste` añade imperfecciones a la nieve profunda y expone roca en pendientes fuertes antes de codificar el R16:

- `wavelengths_m` y `amplitudes_m` definen ondas de 24, 9 y 4 m (amplitudes por defecto 0,77, 0,38 y 0,14 m). Se generan con semilla fija y se aplican solo donde la nieve está completa, con una entrada gradual (`edge_in_m`, `edge_fade_m`) desde el borde del pisado. Respeta `lift_clearance_m` alrededor de cada remonte y `protect_points` para cimas, edificios o zonas especiales.
- `rock.degrees` fija la banda de pendiente (39° a 49° por defecto) que se convierte en roca; `slope_smooth_m`, `roughness_deg` y `noise_wavelength_m` controlan el detalle. El resultado se escribe en el canal rojo de la máscara: 255 es nieve y 0 es roca expuesta. Donde hay roca se anula el alfa de nieve, por lo que el shader no dibuja polvo de nieve sobre ella.
- `rock.blocks` coloca bloques de hasta `shapes` mallas convexas reutilizadas. Cada bloque visual tiene su propio `MeshCollider` convexo y comparte la misma malla legible. Se eligen celdas interiores de la roca expuesta (`block_margin_m`), separadas por `block_spacing_m`, con tamaño `size_m` y base enterrada `embed_m`. El validador comprueba máscara, contacto convexo, posición y que el bloque no esté sobre nieve.
- El relieve solo se aplica fuera de pistas y remontes; no sustituye la nivelación. Verifica que las salidas mantienen sus primeros 25 m y que ninguna baliza o barrera queda flotando.

## Andariveles y salidas

Usa el objeto de catálogo correspondiente: `chairlift` para sillas, `gondola` para cabinas, `tbar` para anclas T y `ropetow` para telecuerda. Elige el tipo por referencia. Documenta las sustituciones cuando falte un equivalente. El SDK reconstruye el sistema y los vehículos. Verifica en el juego el sentido, separación, altura de asiento o barra y circulación.

- Sin configuración extra, el ejemplo coloca apoyos regulares en línea recta, con vanos de hasta 32 m. Para un centro real define `masts_m` en cada remonte con las distancias en metros desde la base; o ajusta `mast_spacing_m`. La posición final y las torres en `lift` son relativas a la base. Los parámetros de velocidad y flecha del cable se serializan como flotantes y se pueden cambiar con `lift_edits`.
- Diferencia los tipos de torre y sus apoyos. Comprueba que ninguna torre cae sobre una pista de descenso: cuando `barriers` está activo, el validador exige al menos `mast_clearance_m` (2,5 m por defecto) desde el área esquiando, incluidas las salidas.
- Nivela la huella de cada estación, adapta el tamaño a su modelo y abre el acceso al trazado. Despeja nieve bajo arrastres y revisa todo el carril. Conserva nieve natural bajo remontes aéreos lejos de los apoyos. Comprueba torres verticales, ruedas, terminales y que los edificios no invadan el recorrido.
- Reconstruye el cable con `LiftGeometry` del SDK. Muestrea ambos ramales entre apoyos, incluida la flecha; mide contra terreno más nieve y resta el volumen del vehículo y ocupante. Ajusta torres, vanos y tensión donde falte espacio.
- La salida se coloca 5 m dentro del eje asociado. Debe quedar cerca de la cima, junto al desembarque y fuera de la trayectoria del vehículo. El prototipo admite hasta 60 m; diseña un enlace pisado si hace falta. Usa tangente descendente para yaw, inclinación para pitch y velocidad inicial paralela al terreno. `speed` es del jugador, independiente del cable. Empieza con 5–7 m/s y comprueba el control real y la frenada.
- Verifica los primeros 25 m sin obstáculos ni contrapendientes. El pivote de referencia queda 0,95 m sobre las suelas en el eje local. Mide ambas tablas desde cola hasta punta contra el `TerrainCollider` reabierto y la nieve. Ajusta la rampa antes de añadir altura artificial al personaje.

## Barreras de contención y estaciones

El bloque `barriers` trazará protecciones sobre el borde real de la zona pisada (contorno de la máscara alfa) y equipará las terminales:

- `heights` define la altura total de cada tipo: `wood`, `net`, `metal`, `blue` y `gate`. Por defecto se usan 2,44 m en madera, 1,45 m en malla naranja, 4,20 m en malla azul, 1,75 m en reja metálica y 1,25 m en accesos. `margin_m` separa el borde trazado del límite de la pista (6 m en madera o naranja, 11 m en azul).
- `guides` es una lista de ejes de referencia con `name`, `kind` y `coords`. Cada guía se asigna al borde de la máscara más próximo y solo se conservan los tramos exteriores; así la barrera sigue la pista real y no cruza los cruces. Si no hay guías, `auto_kind` (madera por defecto) rodea todo el contorno del pisado.
- Se excluyen de las barreras las pistas, sus salidas, los edificios, la línea de cada remonte, sus torres y sus estaciones. Los tramos se parten en paneles cada 3 m (4,5 m en malla azul) y cada panel tiene un contacto genérico vertical que cubre desde la base más baja hasta el remate más alto, evitando que las cajas altas sobresalgan lateralmente en laderas.
- `stations.gates` coloca dos alas abiertas de malla por terminal, buscando una boca practicable y evitando bloquear el acceso o la vía del vehículo. `stations.cabins` coloca una caseta de 3 × 2,6 m junto a cada terminal de telesilla, sobre una explanada con pendiente limitada y fuera de pistas y barreras. El validador exige cuatro alas por remonte y dos casetas por telesilla.
- Las texturas de las barreras y la caseta se empaquetan una sola vez; los paneles se agrupan en mallas locales para conservar el descarte por distancia.

## Horizonte expandido, costura y muros

El bloque `horizon` sustituye el fondo de montañas del SDK por un anillo de baja resolución generado desde un DEM regional propio (`dem`):

- El DEM debe cubrir el sector y `extent_m` metros desde cada borde. Se muestrea en el CRS del GeoTIFF y se remuestrea con `near_rings_m` cerca del borde (6, 18, 42 y 85 m) y `step_m` hacia fuera.
- El borde interior reutiliza exactamente los vértices R16 del terreno y las aristas de la malla; la altura se mezcla desde esa cota hacia el DEM regional en `blend_m` metros. Se añade una falda vertical oculta (`skirt_m`, 16 m) bajo el borde para tapar fisuras si el motor decima el terreno.
- La textura `Cordillera` es una rampa sRGB de roca a nieve de tono neutro; no debe tener tinte azulado. La máscara de la nieve se desvanece en los últimos píxeles del borde para que el desplazamiento de nieve del shader no separe el terreno del horizonte.
- `walls` añade cuatro cajas invisibles `Generic` que coinciden con el perímetro del terreno y cubren toda su cota. `wall_thickness_m` y `wall_height_m` permiten ajustarlas. `allow-background-mountains` se desactiva automáticamente para no dibujar dos cordilleras.
- El validador comprueba que cada arista del borde R16 pertenece a la malla del horizonte, que no hay normales descendentes, que las alturas coinciden tras un salto R16 y que los muros cubren las cuatro caras.

## Señalización y paisaje

El ejemplo genera un cartel por tramo con texto y distintivo. `grades` admite `circle`, `square`, `triangle` y `diamond` con color hexadecimal; adapta el dibujo a la leyenda local si difiere. Comprueba acentos, orientación, ambos lados y lectura a velocidad. Verifica fuentes para otros alfabetos.

Las balizas de muestra tienen 4,5 cm de diámetro, 1,45 m visibles y 42 cm enterrados. El eje y el plano de pistas sirven para identificar el recorrido, pero la máscara final decide la ubicación efectiva: sigue el borde de la nieve pisada por fuera, sobre nieve profunda, nunca sobre la zona pisada. Si la superficie de terreno nivelada no coincide con la máscara, respeta la máscara. En dominios complejos extrae el contorno final, asigna la pista vecina y remuestrea por longitud de arco sobre la superficie 3D. La separación debe ser el doble de la configuración efectiva previa; en el ejemplo, 10 m pasa a unos 20 m. En cruces o fusiones usa solo los bordes exteriores reales: puede corresponder un único lado si el otro se comparte con otra pista; no inventes una división entre zonas de nieve pisada conectadas. Retira duplicados y libera cruces, puertas, estaciones, saltos y recepciones. Revisa la máscara y ambos lados en el plano final; verifica que todas las balizas queden en nieve profunda.

Estas ampliaciones son trabajo de autoría por centro:

- **Edificios:** empieza por huella, orientación y altura estimada por plantas. Contrasta fachadas desde dos ángulos. Agrupa volúmenes y añade tejado, aleros, balcones, barandas, puertas y ventanas. Muestra la nieve en el perímetro; baja la cimentación bajo la cota mínima y confirma que queda fachada visible en la máxima. Comprueba distancias a ejes, apoyos y salidas. Usa cajas de colisión donde deba haber contacto y añade sus huellas a `barriers.clear_zones_xz` si las protecciones deben rodearlas.
- **Saltos y snowpark:** reserva líneas independientes, define velocidad de aproximación, transiciones, salto, recepción y escapatoria. Esculpe grandes formas en el terreno y crea contactos finos en mallas. Ensaya varias velocidades y añade sus zonas a `off_piste.protect_points` y `barriers.clear_zones_xz`. Véase [modelado](MODELOS.md).
- **Vegetación y detalles:** respeta la línea arbórea, clima y temporada. Distribuye grupos por pendiente y altitud con exclusiones. Añade vallados y señalética donde las referencias lo indiquen. Comprueba distancias de dibujado y coste de sombras desde las rutas principales.
