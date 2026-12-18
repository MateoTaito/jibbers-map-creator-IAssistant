# Del relieve a una bajada jugable

## Pistas y nieve

1. Conserva el DEM original. Muestra el eje aproximadamente cada metro, extrae alturas y calcula la tangente y la normal en planta. Comprueba que inicio y final siguen la pendiente. Mantén la escala vertical real como punto de partida. Si se exagera el desnivel, registra factor y cota de referencia y recalcula todos los anclajes.
2. Suaviza el perfil longitudinal y corrige pequeñas subidas con regresión isotónica descendente. Investiga mesetas largas: pueden revelar un trazado equivocado. Mantén cambios de pendiente naturales y frenadas; revisa cortes en las curvas cerradas.
3. **Nivela siempre la sección transversal completa.** Para cada vértice próximo proyecta al eje y asigna la altura del perfil en esa distancia menos `cut_m` (0,60 m en el ejemplo). El ancho `width` es total. Exige al menos seis intervalos de rejilla a lo ancho. En el exterior recupera el DEM gradualmente con una transición cúbica `blend_m` (5 m, mínimo dos intervalos). Revisa taludes a ambos lados: una plataforma en ladera puede necesitar relleno en el lado bajo.
4. Combina pesos en solapes, sin descontar el rebaje dos veces. Para cruces con cotas incompatibles fija una cota de unión y reajusta ambos perfiles antes de mezclar. Recorre los enlaces en cada sentido permitido. Evita escalones y depresiones que atrapen al jugador.
5. El prototipo pinta profundidad exterior `powder_m` (0,75 m) y cero sobre lo pisado. Mantén máscaras lineales, alfa para profundidad y segunda máscara para sentido de caída según Map Tools 0.5. Las muestras de máscara son centros de celda; las del terreno son vértices. Repintar no corrige una contrapendiente física. Si elevas también el terreno exterior, mide la superficie combinada para evitar duplicar el desnivel.
6. Codifica `round((altura−base)/rango × 65535)` en R16 little-endian. Verifica límites antes de convertir. Relee los enteros y coloca todo sobre la superficie resultante. Inspecciona cada metro el desnivel acumulado desde el mínimo anterior y el ángulo entre puntos a ±32 % del ancho. Umbrales y pruebas en [revisión](REVISION-INTERNA.md).

## Andariveles y salidas

Usa el objeto de catálogo correspondiente: `chairlift` para sillas, `gondola` para cabinas, `tbar` para anclas T y `ropetow` para telecuerda. Elige el tipo por referencia. Documenta las sustituciones cuando falte un equivalente. El SDK reconstruye el sistema y los vehículos. Verifica en el juego el sentido, separación, altura de asiento o barra y circulación.

- El ejemplo coloca apoyos regulares en línea recta, con vanos de hasta 32 m. Para un centro real sustituye esa interpolación en `build.py` por torres verificadas. La posición final y las torres en `lift` son relativas a la base. Los parámetros de velocidad y flecha del cable se serializan como flotantes.
- Nivela la huella de cada estación, adapta el tamaño a su modelo y abre el acceso al trazado. Despeja nieve bajo arrastres y revisa todo el carril. Conserva nieve natural bajo remontes aéreos lejos de los apoyos. Comprueba torres verticales, ruedas, terminales y que los edificios no invadan el recorrido.
- Reconstruye el cable con `LiftGeometry` del SDK. Muestrea ambos ramales entre apoyos, incluida la flecha; mide contra terreno más nieve y resta el volumen del vehículo y ocupante. Ajusta torres, vanos y tensión donde falte espacio. El espaciado uniforme inicial exige esta revisión.
- La salida se coloca 5 m dentro del eje asociado. Debe quedar cerca de la cima, junto al desembarque y fuera de la trayectoria del vehículo. El prototipo admite hasta 60 m; diseña un enlace pisado si hace falta. Usa tangente descendente para yaw, inclinación para pitch y velocidad inicial paralela al terreno. `speed` es del jugador, independiente del cable. Empieza con 5–7 m/s y comprueba el control real y la frenada.
- Verifica los primeros 25 m sin obstáculos ni contrapendientes. El pivote de referencia queda 0,95 m sobre las suelas en el eje local. Mide ambas tablas desde cola hasta punta contra el `TerrainCollider` reabierto y la nieve. Ajusta la rampa antes de añadir altura artificial al personaje.

## Señalización y paisaje

El ejemplo genera un cartel por tramo con texto y distintivo. `grades` admite `circle`, `square`, `triangle` y `diamond` con color hexadecimal; adapta el dibujo a la leyenda local si difiere. Comprueba acentos, orientación, ambos lados y lectura a velocidad. Verifica fuentes para otros alfabetos.

Las balizas de muestra tienen 4,5 cm de diámetro, 1,45 m visibles y 42 cm enterrados. Se distribuyen aproximadamente cada 10 m a ambos lados del eje y se agrupan en lotes de hasta 32. En dominios complejos extrae el contorno de la máscara final, asigna la pista vecina y remuestrea por longitud de arco. Retira duplicados y libera cruces, puertas, estaciones, saltos y recepciones. Revisa los dos bordes sobre el plano final.

Estas ampliaciones son trabajo de autoría por centro:

- **Edificios:** empieza por huella, orientación y altura estimada por plantas. Contrasta fachadas desde dos ángulos. Agrupa volúmenes y añade tejado, aleros, balcones, barandas, puertas y ventanas. Muestra la nieve en el perímetro; baja la cimentación bajo la cota mínima y confirma que queda fachada visible en la máxima. Comprueba distancias a ejes, apoyos y salidas. Usa cajas de colisión donde deba haber contacto.
- **Horizonte:** recorta un DEM de mayor extensión en el mismo CRS y datum. Genera un anillo de baja resolución con hueco para el sector jugable. Ajusta la costura al perímetro R16, reduce densidad hacia fuera y divide en lotes. Revisa siluetas desde las cimas. Desactiva las montañas predeterminadas solo si el anillo cubre el horizonte. Evita colisión y duplicar superficies coplanares.
- **Rocas:** calcula `atan(hypot(dh/dx,dh/dz))` en unidades métricas. Como ensayo busca pendientes superiores a 39° y a más de 58 m de lo pisado. Contrasta fotos, excluye remontes y zonas transitables. Agrupa afloramientos, entierra la base y varía normales, color y escala con semilla fija. Reserva las mallas sin contacto para zonas inaccesibles.
- **Vegetación y detalles:** respeta la línea arbórea, clima y temporada. Distribuye grupos por pendiente y altitud con exclusiones. Añade vallas, redes y señalética donde las referencias lo indiquen. Comprueba distancias de dibujado y coste de sombras desde las rutas principales.
- **Snowpark:** reserva líneas independientes, define velocidad de aproximación, transiciones, salto, recepción y escapatoria. Esculpe grandes formas en el terreno y crea contactos finos en mallas. Ensaya varias velocidades. Véase [modelado](MODELOS.md).
