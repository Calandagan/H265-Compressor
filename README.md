<div align="center">

<img src="src/h265_compressor/web/static/icon.svg" width="96" alt="">

# H265 Compressor

**Reduce el peso de una biblioteca de vídeo sin que se note.**<br>
Recodifica la imagen a HEVC (H.265) de 10 bits solo cuando compensa<br>
y solo si el resultado es fiel al original.

![Versión 3.0.0](https://img.shields.io/badge/versión-3.0.0-3f3f46?style=flat-square&labelColor=18181b)
![Windows](https://img.shields.io/badge/plataforma-Windows-3f3f46?style=flat-square&labelColor=18181b)
![Python 3.11+](https://img.shields.io/badge/python-3.11+-3f3f46?style=flat-square&labelColor=18181b)
![Licencia GPL-3.0](https://img.shields.io/badge/licencia-GPL--3.0-3f3f46?style=flat-square&labelColor=18181b)

[**Descargar**](https://github.com/Calandagan/H265-Compressor/releases/latest) ·
[Cómo se usa](#cómo-se-usa) ·
[Cómo trata cada archivo](#cómo-trata-cada-archivo) ·
[Lo que se midió](#lo-que-se-midió) ·
[Desarrollo](#desarrollo)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/biblioteca.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/biblioteca-claro.png">
  <img src="docs/biblioteca.png" alt="La biblioteca: cada vídeo con su códec, su tamaño y lo que el programa piensa hacer con él">
</picture>

</div>

<details>
<summary>English</summary>

<br>

H265 Compressor is a Windows app that shrinks a video library by re-encoding the picture
to 10-bit HEVC with ffmpeg — only when it is worth it, and only if the result is faithful
to the original. It measures each film with VMAF before and after encoding, copies every
other track untouched, never gives a second pass to something that was already compressed,
and can undo. The interface and the rest of this page are in Spanish.

</details>

## La idea

Comprimir una biblioteca entera con un ajuste fijo sale mal de dos maneras: o se pierde
calidad en las películas difíciles, o se desperdicia espacio en las fáciles. Y volver a
comprimir algo que ya estaba comprimido solo lo empeora.

H265 Compressor decide película por película:

- **Mide antes de tocar.** Prueba varios ajustes sobre muestras de la película y se queda
  con el que más ahorra sin bajar de la nota de calidad pedida.
- **Comprueba después.** Compara la película entera, ya codificada, con el original. Si no
  llega a la nota, la descarta y el original se queda como estaba.
- **Nunca da una segunda pasada.** Lo que ya comprimió este programa, o cualquier otro, no
  se vuelve a tocar.
- **Solo cambia la imagen.** Audios, subtítulos, fuentes, capítulos, etiquetas, fechas y
  nombre quedan idénticos.
- **Se puede deshacer.** El original va a la Papelera (o a donde elijas) y vuelve desde el
  Historial.

Ante la duda, el archivo se deja como está.

## Descargar

1. Baja `H265Compressor.exe` de la [última versión](https://github.com/Calandagan/H265-Compressor/releases/latest).
   Es un solo archivo; no hay que instalar nada.
2. Hace falta **ffmpeg**, que no va dentro. Sirve cualquier compilación con `libx265` y
   `libvmaf`; la «full» de [gyan.dev](https://www.gyan.dev/ffmpeg/builds/) las trae. Pon
   `ffmpeg.exe` y `ffprobe.exe` en una carpeta `ffmpeg` junto al programa, o en el PATH de
   Windows. En *Ajustes → Herramientas* se ve lo que encontró.

El ejecutable no está firmado, así que la primera vez Windows puede avisar con «Windows
protegió su PC»: *Más información* → *Ejecutar de todas formas*.

## Cómo se usa

Abre `H265Compressor.exe`. Se abre una ventana (Edge o Chrome en modo aplicación; si no hay
ninguno, el navegador por defecto).

- **Biblioteca** — añade carpetas y pulsa *Escanear*. La lista se recuerda: los escaneos
  siguientes solo leen lo que haya cambiado. Selecciona archivos (clic, Mayús+clic para un
  rango, o la casilla de la cabecera) y pulsa:
  - *Medir ahorro*: calcula cuánto bajaría cada uno sin tocar nada. En cada archivo medido,
    el botón *Pruebas* enseña todos los ajustes que se probaron (CRF con CPU, CQ con tarjeta
    gráfica): cuánto margen deja cada uno sobre la nota pedida, cuánto ahorraría y en cuánto
    quedaría el archivo.
  - *Comprimir*: los pone en cola en el orden en que se ven en la lista.
- **Actividad** — lo que se está haciendo, con pausa, *Detener al terminar este* y *Detener
  ahora* (descarta lo que lleva; el original queda intacto).
- **Historial** — antes y después de cada archivo, ajuste usado, VMAF y *Deshacer*.
- **Ajustes** — ver [más abajo](#ajustes).

<table>
<tr>
<td width="50%" valign="top">
<img src="docs/pruebas.png" alt="La ventana Pruebas de una película: cada ajuste probado, con su margen, su ahorro y el tamaño en que quedaría"><br>
<b>Pruebas.</b> Todos los ajustes que se midieron y por qué se eligió uno: el que más ahorra sin bajar de la nota.
</td>
<td width="50%" valign="top">
<img src="docs/actividad.png" alt="La pestaña Actividad, con la película que se está codificando y la cola"><br>
<b>Actividad.</b> Lo que se está codificando y lo que espera, con pausa y parada.
</td>
</tr>
<tr>
<td width="50%" valign="top">
<img src="docs/historial.png" alt="La pestaña Historial, con el antes y el después de cada archivo"><br>
<b>Historial.</b> Antes y después de cada archivo, el ajuste usado, la nota VMAF y <i>Deshacer</i>.
</td>
<td width="50%" valign="top">
<img src="docs/ajustes.png" alt="La pestaña Ajustes"><br>
<b>Ajustes.</b> Procesador o gráfica, nivel de calidad, ahorro mínimo y qué hacer con el original.
</td>
</tr>
</table>

Cerrar la ventana **no detiene** el trabajo: vuelve a abrir el programa para verlo o pararlo.
Sin nada en marcha y sin ventana, el programa se cierra solo a los pocos segundos. Si el
programa se cierra a la fuerza, el ffmpeg que tuviera en marcha se cierra con él.

Opciones al arrancar: `--no-window` (no abre ventana; la página queda en
`http://127.0.0.1:47265/`) y `--port N` (otro puerto).

## Cómo trata cada archivo

1. **Decide si se puede tocar.** Dolby Vision, HDR10+ (HDR dinámico), vídeo entrelazado,
   AV1/VVC, vídeo girado con marca de rotación, imagen RGB o con transparencia, archivos con
   varias pistas de vídeo y los que este programa ya comprimió no se tocan nunca. Tampoco lo
   que ya pasó por una recompresión, aunque no la hiciera este programa: un HEVC que dice
   haber salido de ffmpeg con x265 o NVENC, o cuya imagen lleva dentro la firma de x265 con
   CRF 20 o más (esa firma sobrevive aunque se rehaga el contenedor). Aparecen como «Ya
   recomprimido». Los HEVC que vienen así de origen y HDR10/HLG se omiten por defecto.
2. **Mide antes de codificar.** Corta entre 3 y 8 muestras de 10 s repartidas por la película,
   las codifica con distintos ajustes y las compara con el original con VMAF (emparejando
   fotograma a fotograma). Busca el ajuste que más ahorra y aún cumple la nota pedida, tanto de
   media como en el 1 % de fotogramas peores. Si el ahorro previsto no llega al mínimo, lo deja.
3. **Codifica** a un archivo temporal junto al original (`nombre.mkv.h265tmp`; no tiene
   extensión de vídeo para que Jellyfin o Plex no lo metan a medias en la biblioteca). Solo se
   recodifica la imagen; el resto de pistas se copia bit a bit y cada fotograma conserva su
   marca de tiempo. Las carátulas incrustadas de los MKV se sacan y se vuelven a adjuntar
   idénticas, y ninguna pista de audio o subtítulos gana ni pierde la marca «por defecto».
4. **Comprueba el archivo nuevo**: mismas pistas, códecs, idiomas, títulos, marcas, adjuntos,
   capítulos, resolución, fotogramas por segundo, colores y duración; mismo número de
   fotogramas; y VMAF de la película entera (uno de cada cinco fotogramas). A la película
   entera se le admite medio punto menos de media y cuatro menos en el peor 1 %, porque siempre
   tiene momentos más difíciles que las muestras. Si no llega, repite una vez con más calidad;
   si aun así no llega, lo descarta.
5. **Reemplaza** solo si pesa al menos un 5 % menos y el original no ha cambiado mientras
   tanto. El original se aparta primero y, si algo falla, vuelve a su sitio; si el cambio se
   queda a medias (un corte de luz), el siguiente escaneo le devuelve su nombre. Se conservan
   el nombre (los archivos de Jellyfin con el mismo nombre siguen valiendo) y las fechas.

Cada archivo comprimido queda marcado para no volver a comprimirlo nunca (etiqueta
`H265COMPRESSOR` en MKV; comentario y nombre de la pista de vídeo en MP4/MOV), y apuntado en
el **Historial**, desde donde se puede deshacer mientras el original siga donde se dejó. Al
deshacer, primero vuelve el original y solo entonces el comprimido va a la papelera; si bajo
ese nombre ya hay otro archivo que no hizo el programa, no se toca.

## Ajustes

| Ajuste | Por defecto | Qué hace |
| --- | --- | --- |
| Cómo comprimir | Procesador (x265 `slow`) | La gráfica (NVENC `p7`) es unas 5 veces más rápida, pero a igual calidad sus archivos pesan bastante más. |
| Calidad | Transparente | Nota VMAF que debe cumplir el resultado: Máxima 96 (peor 1 % ≥ 91), Transparente 95 (≥ 89), Ahorro 93 (≥ 86). |
| Ahorro mínimo | 20 % | Por debajo de esto no se recodifica. |
| Original | A la papelera | También: dejarlo al lado (`nombre.original.mkv`), moverlo a una carpeta o borrarlo. Con la papelera, el original se restaura desde Windows con ese nombre `.original`. Dejarlo al lado no conviene en una biblioteca de Jellyfin: lo vería como otro vídeo. La carpeta de copias, mejor fuera de la biblioteca. |
| Omitir HEVC | Sí | Solo afecta a los HEVC de origen (los ya recomprimidos no se tocan con ningún ajuste). Si se quita, se miden y solo se comprimen los que bajen lo suficiente. |
| Omitir HDR | Sí | HDR10 conserva sus metadatos al recodificar (comprobado con un corte real, y el programa lo verifica en cada archivo), pero VMAF no está pensado para HDR: ahí la nota de calidad es solo orientativa. |
| Prioridad baja | Sí | El equipo y Jellyfin siguen respondiendo mientras se codifica. |

## Lo que se midió

Tres muestras de 12 s por archivo, x265 de 10 bits, en un Ryzen 9 5900XT con una RTX 3060.
Tamaño respecto a la pista de vídeo original · VMAF medio · velocidad de codificación:

| Original | x265 `slow` CRF 22 | NVENC `p7` CQ 26 |
| --- | --- | --- |
| Película H.264 8,0 Mb/s con grano | 43 % · 95,8 · 17 fps | 48 % · 94,7 · 98 fps |
| Anime H.264 5,8 Mb/s | 18 % · 95,3 · 32 fps | 28 % · 94,7 · 93 fps |
| Serie H.264 11,2 Mb/s | 12 % · 95,3 · 18 fps | 26 % · 95,1 · 95 fps |
| Anime HEVC 8 bits 5,4 Mb/s | 43 % · 97,6 · 19 fps | 58 % · 97,4 · 96 fps |
| Anime HEVC 10 bits 3,7 Mb/s | 28 % · 95,3 · 30 fps | 46 % · 95,1 · 96 fps |

A la misma nota VMAF, x265 `slow` deja archivos de aproximadamente la mitad que NVENC y un
30 % menores que x265 `medium`. El programa no usa un CRF fijo: lo busca para cada película.

Episodios completos de anime H.264 1080p, de principio a fin con el `.exe` (calidad
Transparente). Peso · ajuste elegido · VMAF de la película entera (media / peor 1 %) · tiempo:

| Original | Procesador (x265 `slow`) | Gráfica (NVENC `p7`) |
| --- | --- | --- |
| 24,6 min · 1,08 GB · 7 pistas | 276 MB (−74 %) · CRF 24 · 95,1 / 86,7 · 24 min | 460 MB (−57 %) · CQ 26 · 95,3 / 87,4 · 9 min |
| 26,5 min · 1,05 GB · 40 pistas y carátula | — | 680 MB (−35 %) · CQ 27 · 95,9 / 86,9 · 20 min (repitió una vez con más calidad) |

En los tres casos el archivo nuevo tiene los mismos fotogramas con las mismas marcas de
tiempo, y los audios, subtítulos, capítulos, marcas «por defecto» y la carátula son idénticos.

## ffmpeg

El programa no lleva ffmpeg dentro. Busca `ffmpeg.exe` y `ffprobe.exe` en una carpeta `ffmpeg`
junto al `.exe` y, si no, en el PATH de Windows. Hace falta una compilación con **libx265** y
**libvmaf** (la «full» de gyan.dev las trae); **hevc_nvenc** es opcional. En *Ajustes →
Herramientas* se ve lo que encontró.

## Dónde guarda sus cosas

`%LOCALAPPDATA%\H265Compressor`: `library.db` (lo que sabe de cada archivo, las mediciones, el
historial y los ajustes) y `work` (muestras temporales, que se borran al terminar).

La interfaz es una página servida solo a este equipo (`127.0.0.1`), protegida con una llave
que cambia en cada arranque; no es accesible desde la red. El programa no se conecta a internet.

## Límites conocidos

- HDR10/HLG: omitidos por defecto, porque VMAF no mide bien la imagen HDR. Si se activan, el
  programa comprueba que el archivo nuevo conserva los metadatos HDR10 (pantalla de masterizado
  y niveles de luz) y lo descarta si no. Dolby Vision y HDR10+ no se tocan nunca: ningún
  codificador de los que usa conserva sus metadatos dinámicos.
- Un HEVC hecho con NVENC que haya perdido la etiqueta de ffmpeg (por ejemplo, rehecho con
  MKVToolNix) no se distingue de uno de origen: NVENC no deja firma dentro de la imagen. Con
  «Omitir HEVC» en Sí tampoco se toca.
- Para buscar la firma de x265, el primer escaneo lee además el comienzo de cada HEVC sin
  etiqueta; después queda guardado.
- VMAF usa su modelo estándar (pensado para 1080p); en 4K las notas son orientativas.
- Los contenedores que no admiten HEVC (AVI, WMV, MPG…) salen como `.mkv` con el mismo nombre.
- Las pistas de datos (no audio, subtítulos ni adjuntos) no se conservan; se avisa de ello.
- Si se corta la luz a mitad, puede quedar un `nombre.mkv.h265tmp`: el siguiente escaneo lo
  avisa y se puede borrar a mano. El original nunca se modifica antes de comprobar el nuevo.
- Los AVI antiguos (MPEG-4 ASP con MP3) pueden fallar al medir: quedan como estaban.
- Si un archivo no cabe en la papelera, Windows pregunta antes de borrarlo del todo y la cola
  espera esa respuesta.
- Las carátulas de un tipo poco común (ni JPEG, PNG, GIF, BMP, TIFF ni WebP) hacen que el
  archivo se deje como está.
- La interfaz está en español. Probado en Windows 11.

## Desarrollo

En tiempo de ejecución solo se usa la biblioteca estándar de Python (3.11 o posterior): no
hay nada que instalar para probarlo.

```powershell
git clone https://github.com/Calandagan/H265-Compressor.git
cd H265-Compressor
.\test.ps1                                                         # pruebas
$env:PYTHONPATH = "src"; python -m h265_compressor                 # abrir el programa
python -m pip install pyinstaller pillow; .\build.ps1              # compilar el .exe
```

`test.ps1` admite el nombre de las pruebas que se quieren pasar (`.\test.ps1 tests.test_media`).
Las de `test_real_ffmpeg` recorren todo con el ffmpeg real sobre un clip generado, y se saltan
si no hay un ffmpeg con libx265 y libvmaf. `build.ps1` pasa las pruebas, dibuja el icono y
deja `dist\H265Compressor.exe`; con `-ConFfmpeg` copia además el ffmpeg del PATH a `dist\ffmpeg`.

```text
src\h265_compressor\
    core\     media (ffprobe) · plan (reglas) · search y analysis (búsqueda del ajuste) ·
              commands y process (ffmpeg) · quality (VMAF) · verify · swap · store (SQLite) ·
              engine (el recorrido de un archivo) · app (lista, cola y ajustes)
    web\      server (http.server en 127.0.0.1) y static\ (la página)
    main.py   arranque, instancia única y ventana
tests\        unittest
packaging\    el icono del .exe
docs\         las capturas de esta página
```

Los avisos de fallos y las mejoras son bienvenidos en
[Issues](https://github.com/Calandagan/H265-Compressor/issues).

## Créditos y licencia

H265 Compressor es software libre bajo la [GPL-3.0 o posterior](LICENSE).

El trabajo de verdad lo hacen [FFmpeg](https://ffmpeg.org/), [x265](https://www.x265.org/)
y [VMAF](https://github.com/Netflix/vmaf) de Netflix, que el programa usa sin incluirlos.
Las películas que se ven en las capturas son una biblioteca de demostración inventada.
