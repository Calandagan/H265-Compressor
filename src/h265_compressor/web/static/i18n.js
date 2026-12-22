'use strict';

// The page is written in English. In Spanish, each text is looked up in this
// dictionary by its English words; one missing here is shown in English.
// Keep it plain JSON, one entry per line and no comments inside: the tests
// read it to check that every text of the page is here, and nothing else.
const SPANISH = {
  "Sections": "Secciones",
  "Library": "Biblioteca",
  "Activity": "Actividad",
  "History": "Historial",
  "Settings": "Ajustes",
  "Quit": "Salir",
  "The connection with the program was lost. Open H265Compressor again.": "Se perdió la conexión con el programa. Vuelve a abrir H265Compressor.",
  "This program needs ffmpeg to read and compress videos, and it is not on this computer.": "Este programa necesita ffmpeg para leer y comprimir vídeos, y no está en este equipo.",
  "The ffmpeg found in {folder} does not start.": "El ffmpeg de {folder} no arranca.",
  "The ffmpeg found in {folder} has neither libx265 nor libvmaf, which this program needs.": "El ffmpeg de {folder} no tiene libx265 ni libvmaf, que este programa necesita.",
  "The ffmpeg found in {folder} has no {lib}, which this program needs.": "El ffmpeg de {folder} no tiene {lib}, que este programa necesita.",
  "Download ffmpeg ({size})": "Descargar ffmpeg ({size})",
  "Try again": "Reintentar",
  "Or put ffmpeg.exe and ffprobe.exe in an “ffmpeg” folder next to this program and press Scan.": "O pon ffmpeg.exe y ffprobe.exe en una carpeta «ffmpeg» junto a este programa y pulsa Escanear.",
  "Downloading ffmpeg · {percent}% of {size}": "Descargando ffmpeg · {percent} % de {size}",
  "Downloading ffmpeg…": "Descargando ffmpeg…",
  "Getting ffmpeg ready…": "Preparando ffmpeg…",
  "Working": "Trabajando",
  "Paused": "En pausa",
  "Reading the library · {count} left": "Leyendo la biblioteca · quedan {count}",
  "Looking for videos…": "Buscando vídeos…",
  "{value}%": "{value} %",

  "Add folder": "Añadir carpeta",
  "Include subfolders": "Incluir subcarpetas",
  "Remove {folder}": "Quitar {folder}",
  "No folder chosen": "Ninguna carpeta elegida",
  "Scan": "Escanear",
  "Scanning…": "Escaneando…",
  "Videos": "Vídeos",
  "Can be compressed": "Se pueden comprimir",
  "Nothing pending": "Nada pendiente",
  "Expected saving": "Ahorro previsto",
  "in {count} measured file": "en {count} medido",
  "in {count} measured files": "en {count} medidos",
  "Use “Measure saving” to find out": "Usa «Medir ahorro» para saberlo",
  "Saved": "Ahorrado",
  "in {count} file of this list": "en {count} archivo de esta lista",
  "in {count} files of this list": "en {count} archivos de esta lista",
  "Nothing in this list yet": "Todavía nada en esta lista",
  "Search by name or folder": "Buscar por nombre o carpeta",
  "Filter by state": "Filtrar por estado",
  "All": "Todos",
  "To compress": "Por comprimir",
  "In queue": "En cola",
  "Done": "Hechos",
  "Skipped": "Omitidos",
  "Failed": "Fallidos",
  "Sort": "Ordenar",
  "By folder and name": "Por carpeta y nombre",
  "Largest first": "Los más grandes primero",
  "Highest bitrate first": "Mayor bitrate primero",
  "Largest expected saving": "Mayor ahorro previsto",
  "Measure saving": "Medir ahorro",
  "Works out how much would be saved without touching the file": "Calcula cuánto se ahorraría sin tocar el archivo",
  "Compress": "Comprimir",
  "Compress ({count})": "Comprimir ({count})",
  "Select all that can be compressed": "Seleccionar todos los que se pueden comprimir",
  "File": "Archivo",
  "{count} file selected · {size}": "{count} seleccionado · {size}",
  "{count} files selected · {size}": "{count} seleccionados · {size}",
  "Video": "Vídeo",
  "Size": "Tamaño",
  "State": "Estado",
  "Select {name}": "Seleccionar {name}",
  "Reading…": "Leyendo…",
  "Not measured": "Sin medir",
  "Expected saving {percent}": "Ahorro previsto {percent}",
  "Starting…": "Empezando…",
  "It failed": "Falló",
  "Left as it is": "Omitido",
  "Trials": "Pruebas",
  "See everything that was tried while measuring": "Ver todo lo que se probó al medir",
  "Show": "Mostrar",
  "Show in File Explorer": "Mostrar en el Explorador",
  "Choose where your videos are": "Elige dónde están tus vídeos",
  "Add one or more folders and press Scan. No file is touched until you ask.": "Añade una o varias carpetas y pulsa Escanear. No se toca ningún archivo hasta que lo pidas.",
  "Nothing in the list yet": "Aún no hay nada en la lista",
  "Press Scan to look for videos in the chosen folders.": "Pulsa Escanear para buscar vídeos en las carpetas elegidas.",
  "Nothing matches": "Nada coincide",
  "Try another filter or another search.": "Prueba con otro filtro u otra búsqueda.",
  "The original of {count} file will be deleted for good once it is done, without going through the Recycle Bin. Continue?": "Los originales de {count} archivo(s) se borrarán definitivamente al terminar cada uno, sin pasar por la papelera. ¿Continuar?",
  "The originals of {count} files will be deleted for good as each one is done, without going through the Recycle Bin. Continue?": "Los originales de {count} archivo(s) se borrarán definitivamente al terminar cada uno, sin pasar por la papelera. ¿Continuar?",
  "Measuring {count} file: nothing is changed": "Midiendo {count} archivo: no se toca ninguno",
  "Measuring {count} files: nothing is changed": "Midiendo {count} archivos: no se toca ninguno",
  "{count} file queued": "{count} archivo en cola",
  "{count} files queued": "{count} archivos en cola",

  "Measure": "Medir",
  "Encode": "Codificar",
  "Check": "Comprobar",
  "Resume": "Reanudar",
  "Pause": "Pausar",
  "Will stop after this one": "Se detendrá al terminar este",
  "Stop after this one": "Detener al terminar este",
  "Stop now": "Detener ahora",
  "Throws away the progress on this file; the original stays intact": "Descarta lo que lleva de este archivo; el original queda intacto",
  "You can close this window: the work goes on. Open the program again to see it or stop it.": "Puedes cerrar esta ventana: el trabajo sigue. Vuelve a abrir el programa para verlo o detenerlo.",
  "about {time} left in this stage": "quedan unos {time} de esta etapa",
  "Nothing running": "Nada en marcha",
  "Choose files in Library and press Compress or Measure saving.": "Elige archivos en Biblioteca y pulsa Comprimir o Medir ahorro.",
  "Finished in this session": "Terminados en esta sesión",
  "Remove": "Quitar",
  "…and {count} more": "…y {count} más",
  "They are worked on in this order.": "Se procesan en este orden.",
  "Empty the queue": "Vaciar la cola",
  "Nothing is waiting.": "No hay nada esperando.",
  "What finishes will show up here.": "Lo que termine aparecerá aquí.",
  "The progress on this file is thrown away and the queue is emptied. The originals stay intact. Stop?": "Se descarta lo que lleva de este archivo y se vacía la cola. Los originales quedan intactos. ¿Detener?",

  "Files compressed": "Archivos comprimidos",
  "from {before} to {after}": "de {before} a {after}",
  "None yet": "Aún ninguno",
  "Space saved": "Espacio ahorrado",
  "in total": "en total",
  "Average reduction": "Reducción media",
  "of the original size": "del tamaño original",
  "Every compressed file is noted here, with what was saved and how to undo it.": "Cada archivo comprimido queda apuntado aquí, con lo que se ahorró y cómo deshacerlo.",
  "(worst 1%: {score})": "(peor 1 %: {score})",
  "took {time}": "tardó {time}",
  "Undone": "Deshecho",
  "Undo": "Deshacer",
  "Puts the original back and removes the compressed file": "Vuelve a poner el original y quita el archivo comprimido",
  "The original is no longer where it was left (Recycle Bin or deleted)": "El original ya no está donde se dejó (papelera o borrado)",
  "The original is put back in its place and the compressed file goes to the Recycle Bin. Undo?": "Se vuelve a poner el original en su sitio y el archivo comprimido va a la papelera. ¿Deshacer?",
  "Original restored": "Original restaurado",

  "Folder for the originals": "Carpeta para los originales",
  "How to compress": "Cómo comprimir",
  "The processor makes much smaller files at the same quality; the graphics card is several times faster.": "El procesador consigue archivos mucho más pequeños a la misma calidad; la gráfica es varias veces más rápida.",
  "Maximum saving · processor": "Máximo ahorro · procesador",
  "10-bit x265. In tests, half the size of the graphics card at the same quality. Slow: 15–30 fps at 1080p.": "x265 de 10 bits. En las pruebas, la mitad de tamaño que la gráfica a igual calidad. Lento: 15–30 fps en 1080p.",
  "Fast · graphics card": "Rápido · tarjeta gráfica",
  "Not available: this computer or this ffmpeg has no NVENC.": "No disponible: este equipo o este ffmpeg no tienen NVENC.",
  "10-bit NVENC HEVC. About 5 times faster, bigger files at the same quality.": "NVENC HEVC de 10 bits. Unas 5 veces más rápido, archivos más grandes a igual calidad.",
  "Processor effort": "Esfuerzo del procesador",
  "fast · faster, less saving": "fast · más rápido, menos ahorro",
  "slow · recommended": "slow · recomendado",
  "slower · a little more saving, much slower": "slower · algo más de ahorro, mucho más lento",
  "Graphics card effort": "Esfuerzo de la gráfica",
  "p7 · recommended": "p7 · recomendado",
  "How much quality to keep": "Cuánta calidad conservar",
  "Before encoding, pieces of each film are tried to find the smallest setting that still meets this score (VMAF). Then the whole film is checked; if it falls short, it is tried again or discarded.": "Antes de codificar se prueban trozos de cada película y se busca el ajuste más pequeño que aún cumple esta nota (VMAF). Después se comprueba la película entera; si no llega, se repite o se descarta.",
  "Maximum": "Máxima",
  "VMAF 96. For watching on a big screen up close. Saves less.": "VMAF 96. Para verla en pantalla grande y de cerca. Ahorra menos.",
  "Transparent": "Transparente",
  "VMAF 95. Cannot be told from the original in normal viewing. Recommended.": "VMAF 95. No se distingue del original en uso normal. Recomendado.",
  "Saving": "Ahorro",
  "VMAF 93. Differences only when comparing frame by frame.": "VMAF 93. Diferencias solo comparando fotograma a fotograma.",
  "Minimum saving": "Ahorro mínimo",
  "If measuring a film says it would save less than this, it is left as it is: encoding it again is not worth it.": "Si medir una película dice que se ahorraría menos que esto, se deja como está: no merece volver a codificarla.",
  "% of the file size": "% del tamaño del archivo",
  "What to do with the original": "Qué hacer con el original",
  "The new file only takes the place of the original after its tracks, chapters, frames and quality are checked.": "El archivo nuevo solo ocupa el sitio del original después de comprobar pistas, capítulos, fotogramas y calidad.",
  "Send it to the Recycle Bin": "Enviarlo a la papelera",
  "It can be recovered from the Windows Recycle Bin until you empty it.": "Se recupera desde la papelera de Windows mientras no la vacíes.",
  "Leave it alongside": "Dejarlo al lado",
  "It stays as “name.original.mkv” next to the new one. No space is saved until you delete it, but it can be undone with one click.": "Queda como «nombre.original.mkv» junto al nuevo. No ahorras espacio hasta borrarlo, pero se deshace con un clic.",
  "Move it to a folder": "Moverlo a una carpeta",
  "To {folder}. It can be undone with one click from History.": "A {folder}. Se deshace con un clic desde Historial.",
  "Choose the folder below first.": "Elige primero la carpeta aquí abajo.",
  "Delete it for good": "Borrarlo definitivamente",
  "No Recycle Bin and no way back. Only once you trust the results.": "Sin papelera y sin vuelta atrás. Solo si ya confías en los resultados.",
  "Choose…": "Elegir…",
  "Which files to leave as they are": "Qué archivos dejar como están",
  "Never touched: what this program already compressed, what already went through x265 or NVENC, Dolby Vision, HDR10+, interlaced video and AV1.": "Nunca se tocan: lo que ya comprimió este programa, lo que ya pasó por x265 o NVENC, Dolby Vision, HDR10+, vídeo entrelazado y AV1.",
  "Skip those that are already HEVC": "Omitir los que ya son HEVC",
  "Recommended. If you turn it off, HEVC files that came that way from the source are measured, and only those that shrink enough are compressed.": "Recomendado. Si lo quitas, se miden los HEVC que vienen así de origen y solo se comprimen los que bajen lo suficiente.",
  "Skip HDR10 and HLG": "Omitir HDR10 y HLG",
  "Recommended: HDR10 metadata is kept and checked, but the quality score (VMAF) is not designed for HDR.": "Recomendado: los metadatos HDR10 se conservan y se comprueban, pero la nota de calidad (VMAF) no está pensada para HDR.",
  "Work at low priority": "Trabajar con prioridad baja",
  "The computer stays responsive and Jellyfin does not suffer while encoding.": "El equipo sigue respondiendo y Jellyfin no se resiente mientras se codifica.",
  "Language": "Idioma",
  "The language of the program. The page reloads to show it.": "El idioma del programa. La página se vuelve a cargar para mostrarlo.",
  "Tools": "Herramientas",
  "ffmpeg and ffprobe are looked for in an “ffmpeg” folder next to the program, then on the Windows PATH.": "ffmpeg y ffprobe se buscan en una carpeta «ffmpeg» junto al programa y después en el PATH de Windows.",
  "Not found": "No encontrado",
  "Available": "Disponible",
  "Not available": "No disponible",
  "libx265 is missing": "Falta libx265",
  "libvmaf is missing": "Falta libvmaf",

  "Choose a folder": "Elegir carpeta",
  "Close": "Cerrar",
  "Up one level": "Subir un nivel",
  "Type or paste a path, or choose below": "Escribe o pega una ruta, o elige abajo",
  "Go": "Ir",
  "Cancel": "Cancelar",
  "Choose this folder": "Elegir esta carpeta",
  "There are no folders inside this one.": "No hay carpetas dentro de esta.",

  "Graphics card": "Tarjeta gráfica",
  "{who} · level {level} · original of {size}": "{who} · nivel {level} · original de {size}",
  "Chosen": "Elegido",
  "passes": "pasa",
  "falls short": "no llega",
  "With {setting}, the samples score VMAF {mean} on average and {low} in the worst 1% of frames.": "Con {setting}, las muestras puntúan VMAF {mean} de media y {low} en el 1 % de fotogramas peores.",
  "Setting": "Ajuste",
  "Margin": "Margen",
  "Would end up at": "Quedaría en",
  "Margin: VMAF points above (+) or below (−) the score asked for, on the samples. Compressing checks the whole film.": "Margen: puntos de VMAF por encima (+) o por debajo (−) de la nota pedida, en las muestras. Al comprimir se comprueba la película entera.",

  "Work is in progress. If you quit, it stops and the progress on the current file is thrown away (the original stays intact). Quit?": "Hay trabajo en marcha. Si sales se detiene y lo que lleva del archivo actual se descarta (el original queda intacto). ¿Salir?",
  "Close H265 Compressor?": "¿Cerrar H265 Compressor?",
  "H265 Compressor has closed": "H265 Compressor se ha cerrado",
  "You can close this window now.": "Ya puedes cerrar esta ventana."
};

// The language the server wrote into the page; anything else is English.
const LANG = document.documentElement.lang === 'es' ? 'es' : 'en';
const LOCALE = LANG === 'es' ? 'es-ES' : 'en-US';

// A text of the page in the language chosen, with its {values} filled in.
function t(text, values) {
  const said = LANG === 'es' && Object.prototype.hasOwnProperty.call(SPANISH, text) ? SPANISH[text] : text;
  if (!values) return said;
  return said.replace(/\{(\w+)\}/g, (whole, name) => (Object.prototype.hasOwnProperty.call(values, name) ? String(values[name]) : whole));
}

// `one` when there is a single thing and `many` otherwise; {count} is the number.
function plural(count, one, many, values) {
  return t(count === 1 ? one : many, { count: count.toLocaleString(LOCALE), ...values });
}

// The words written in the page itself: the text of every element marked
// data-i18n, and the attributes named in data-i18n-attr.
function translatePage(root) {
  if (LANG === 'en') return;
  root.querySelectorAll('[data-i18n]').forEach((node) => {
    node.textContent = t(node.textContent.replace(/\s+/g, ' ').trim());
  });
  root.querySelectorAll('[data-i18n-attr]').forEach((node) => {
    for (const name of node.dataset.i18nAttr.split(',').map((one) => one.trim())) {
      const value = node.getAttribute(name);
      if (value) node.setAttribute(name, t(value));
    }
  });
}

translatePage(document);
