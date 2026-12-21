# Jibbers Map Creator · IAssistant

Convierte un modelo de elevación y trazados de esquí en un mapa editable de **Jibbers**. El agente `cartografo` guía la investigación del centro, la construcción del terreno, el modelado y las pruebas. También puedes ejecutar el generador directamente desde Python.

El proyecto adapta el proceso de [Valle Nevado](https://github.com/MateoTaito/jibbers-valle-nevado) a otros centros. Funciona de forma independiente y tiene un ejemplo completo con datos propios.

## Cerro Luz

[Descargar el mapa](https://raw.githubusercontent.com/MateoTaito/jibbers-map-creator-IAssistant/main/example/map/cerro-luz.jbrmap) · [Configuración](example/resort.json) · [Trazados](example/routes.geojson) · [Relieve](example/relieve.tif) · [Contexto regional](example/horizonte.tif) · [Mediciones](example/map/report.json)

<img src="example/map/preview.png" width="540" alt="Plano de Cerro Luz: Alba en verde y Brisa en azul, con los remontes, las barreras y las rocas">

Centro ficticio de 512 × 512 m. Desde la telesilla Sol se sale a Alba; el arrastre en T Viento da acceso a Brisa. Las dos pistas tienen carteles de doble cara, 160 balizas, nieve profunda con relieve irregular, 36 bloques de roca con colisión convexa, 450 paneles de madera o malla azul, 24 paneles de acceso, dos casetas junto a las terminales de la telesilla y un horizonte regional continuo de cuatro lados con muros invisibles en el perímetro. La imagen principal es un plano del terreno generado; el [plano del horizonte](example/map/horizonte.png) muestra el contexto alrededor del sector.

## Primer mapa

En Linux, con Git y [uv](https://docs.astral.sh/uv/) o Python con `venv` y `pip`:

```bash
git clone https://github.com/MateoTaito/jibbers-map-creator-IAssistant.git
cd jibbers-map-creator-IAssistant
bash setup.sh
```

Abre `build/demo/preview.png` o copia `build/demo/cerro-luz.jbrmap` a la carpeta `Maps` de Jibbers. La preparación crea un entorno local, instala las dependencias y genera y comprueba el mapa. Para editar en Unity, usa `bash setup.sh --unity` y `bash unity-test.sh` con Unity 6 instalado.

## Qué incluye el generador

- **Pistas y salidas:** nivelación transversal, rebaje de pistas, nieve profunda, carteles, balizas y remontes con torres configurables.
- **Nieve profunda con imperfecciones:** microrelieve reproducible fuera de pista, con ondas de varias escalas y roca expuesta en laderas empinadas. No toca pistas, remontes ni salidas.
- **Rocas físicas:** la máscara de terreno muestra la roca sin nieve y los bloques usan mallas convexas con `MeshCollider` en lugar de texturas sin colisión.
- **Barreras de contención:** vallas de madera, mallas naranjas, mallas azules altas, rejas y paneles con contacto vertical; siguen el borde real de la máscara pisada y dejan libres cruces, accesos y terminales.
- **Estaciones equipadas:** dos alas de malla por terminal y una caseta pequeña por terminal de telesilla, colocadas sobre terreno transitable y fuera de las pistas.
- **Horizonte expandido:** anillo regional de baja resolución con DEM propio, textura neutra de nieve y roca, unión exacta al borde R16 del terreno, falda oculta contra fisuras y cuatro muros invisibles en el límite jugable.
- **Compatible y reproducible:** los campos nuevos son opcionales; una configuración anterior sigue generando solo lo que declare.

## Trabajar con el agente

Abre [OpenCode](https://opencode.ai/docs/agents) en la raíz y selecciona **cartografo** como agente principal. Ejemplo de encargo:

> Recrea el sector superior de [centro, país]. Usa el plano de [temporada] y el DEM de `local/`. Contrasta los ejes con OpenStreetMap. Empieza por una pista y su remonte. Entrega el mapa, un plano y la lista de tramos pendientes de confirmar.

Con otro asistente, proporciona [AGENTS.md](AGENTS.md) y el [perfil del agente](.opencode/agents/cartografo.md).

| Para… | Guía |
|---|---|
| Instalar, jugar o crear un proyecto | [Manual de usuario](docs/USUARIO.md) |
| Obtener alturas, proyectar y verificar trazados | [Relieve y cartografía](docs/DATOS.md) |
| Nivelar pistas y construir remontes, barreras, rocas y horizonte | [Construcción](docs/CONSTRUCCION.md) |
| Editar modelos y escenas | [Blender y Unity](docs/MODELOS.md) |
| Repetir pruebas y consultar sus resultados | [Revisión interna](docs/REVISION-INTERNA.md) |

**Alcance.** Python genera un sector cuadrado, pistas niveladas, nieve, señalización, remontes rectos, salidas, barreras de contención, rocas físicas, horizonte y muros. El agente y las guías cubren los trabajos de autoría adicionales, como edificios, snowpark, enlaces complejos y saltos. La plantilla de Unity utiliza Map Tools 0.5.0.

## Créditos

Proyecto comunitario independiente. Código, documentación y ejemplo original bajo [MIT](LICENSE). Serialización, geometría, auditoría e importación adaptadas del trabajo de Mateo Taito Stambuk en Valle Nevado y sus herramientas de Jibbers. [Jibbers Map Tools](https://github.com/jibbers-ski/Map-Tools/tree/9b8d9f037fe1f1117e881ba6254a63c716e01df2) se obtiene como submódulo bajo su propia licencia MIT. Las fuentes de cada centro conservan sus licencias.
