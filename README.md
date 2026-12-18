# Jibbers Map Creator · IAssistant

Convierte un modelo de elevación y trazados de esquí en un mapa editable de **Jibbers**. El agente `cartografo` guía la investigación del centro, la construcción del terreno, el modelado y las pruebas. También puedes ejecutar el generador directamente desde Python.

El proyecto adapta el proceso de [Valle Nevado](https://github.com/MateoTaito/jibbers-valle-nevado) a otros centros. Funciona de forma independiente y tiene un ejemplo completo con datos propios.

## Cerro Luz

[Descargar el mapa](https://raw.githubusercontent.com/MateoTaito/jibbers-map-creator-IAssistant/main/example/map/cerro-luz.jbrmap) · [Configuración](example/resort.json) · [Trazados](example/routes.geojson) · [Relieve](example/relieve.tif) · [Mediciones](example/map/report.json)

<img src="example/map/preview.png" width="540" alt="Plano de Cerro Luz: Alba en verde y Brisa en azul, con los remontes en negro">

Centro ficticio de 512 × 512 m. Desde la telesilla Sol se sale a Alba; el arrastre en T Viento da acceso a Brisa. Las dos pistas tienen carteles de doble cara, 160 balizas en total y nieve profunda en el exterior. La imagen es un plano del terreno generado.

## Primer mapa

En Linux, con Git y [uv](https://docs.astral.sh/uv/) o Python con `venv` y `pip`:

```bash
git clone https://github.com/MateoTaito/jibbers-map-creator-IAssistant.git
cd jibbers-map-creator-IAssistant
bash setup.sh
```

Abre `build/demo/preview.png` o copia `build/demo/cerro-luz.jbrmap` a la carpeta `Maps` de Jibbers. La preparación crea un entorno local, instala las dependencias y genera y comprueba el mapa. Para editar en Unity, usa `bash setup.sh --unity` y `bash unity-test.sh` con Unity 6 instalado.

## Trabajar con el agente

Abre [OpenCode](https://opencode.ai/docs/agents) en la raíz y selecciona **cartografo** como agente principal. Ejemplo de encargo:

> Recrea el sector superior de [centro, país]. Usa el plano de [temporada] y el DEM de `local/`. Contrasta los ejes con OpenStreetMap. Empieza por una pista y su remonte. Entrega el mapa, un plano y la lista de tramos pendientes de confirmar.

Con otro asistente, proporciona [AGENTS.md](AGENTS.md) y el [perfil del agente](.opencode/agents/cartografo.md).

| Para… | Guía |
|---|---|
| Instalar, jugar o crear un proyecto | [Manual de usuario](docs/USUARIO.md) |
| Obtener alturas, proyectar y verificar trazados | [Relieve y cartografía](docs/DATOS.md) |
| Nivelar pistas y construir remontes, edificios, parque y paisaje | [Construcción](docs/CONSTRUCCION.md) |
| Editar modelos y escenas | [Blender y Unity](docs/MODELOS.md) |
| Repetir pruebas y consultar sus resultados | [Revisión interna](docs/REVISION-INTERNA.md) |

**Alcance.** Python genera un sector cuadrado, pistas niveladas, nieve, señalización, remontes rectos y salidas. El agente y las guías cubren los trabajos de autoría adicionales, como edificios, snowpark, cordillera, rocas y enlaces complejos. Estos requieren adaptar la geometría a cada centro. La plantilla de Unity utiliza Map Tools 0.5.0.

## Créditos

Proyecto comunitario independiente. Código, documentación y ejemplo original bajo [MIT](LICENSE). Serialización, geometría, auditoría e importación adaptadas del trabajo de Mateo Taito Stambuk en Valle Nevado y sus herramientas de Jibbers. [Jibbers Map Tools](https://github.com/jibbers-ski/Map-Tools/tree/9b8d9f037fe1f1117e881ba6254a63c716e01df2) se obtiene como submódulo bajo su propia licencia MIT. Las fuentes de cada centro conservan sus licencias.
