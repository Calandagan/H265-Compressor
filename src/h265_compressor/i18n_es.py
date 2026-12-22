"""Spanish for everything the program says: each English sentence and its Spanish.

The {names} of a sentence must be the same in both languages. The tests check
that every sentence the program says is here, and that nothing here is unused.
"""

CATALOG = {
    # core/analysis.py
    "Cutting samples ({number} of {total})": "Cortando muestras ({number} de {total})",
    "Trying {setting} {value:g} (sample {number} of {total})":
        "Probando {setting} {value:g} (muestra {number} de {total})",

    # core/app.py
    "Finish or stop the queue before scanning again":
        "Termina o detén la cola antes de volver a escanear",
    "The folder {folder} does not exist": "No existe la carpeta {folder}",
    "{count} original kept in {folder} is not shown":
        "No se muestra {count} original guardado en {folder}",
    "{count} originals kept in {folder} are not shown":
        "No se muestran {count} originales guardados en {folder}",
    "An exchange of files was left half done and “{name}” was without its name: "
    "it has been given back":
        "Un cambio de archivo quedó a medias y «{name}» estaba sin su nombre: se le ha devuelto",
    "An interrupted session left {count} half-made file you can delete: {first}":
        "Una sesión interrumpida dejó {count} archivo(s) a medias que puedes borrar: {first}",
    "An interrupted session left {count} half-made files you can delete: {first} and others":
        "Una sesión interrumpida dejó {count} archivo(s) a medias que puedes borrar: {first} "
        "y otros",
    "The file could not be read": "No se pudo leer el archivo",
    "Expected saving {saving:.0%}": "Ahorro previsto {saving:.0%}",
    "ffmpeg failed: {said}": "ffmpeg falló: {said}",
    "Unexpected error: {error}": "Error inesperado: {error}",
    "ffmpeg could not be downloaded ({why}).": "No se pudo descargar ffmpeg ({why}).",
    "ffmpeg was downloaded, but it does not work on this computer.":
        "ffmpeg se descargó, pero no funciona en este equipo.",

    # core/engine.py
    "The file changed since the folder was scanned: scan it again":
        "El archivo cambió desde que se exploró la carpeta: explórala de nuevo",
    "The file changed while it was being encoded: it is left as it is":
        "El archivo cambió mientras se codificaba: se deja como está",
    "A file named {name} already exists": "Ya existe un archivo llamado {name}",
    "There is no free space on the disk for the new file":
        "No hay espacio libre en el disco para el archivo nuevo",
    "There is no original to restore": "No hay un original que restaurar",
    "“{name}” is no longer the file this tool made: it is not touched. "
    "The original is still in {backup}":
        "«{name}» ya no es el archivo que hizo esta herramienta: no se toca. "
        "El original sigue en {backup}",
    "Encoding · {fps:.0f} fps": "Codificando · {fps:.0f} fps",
    "Checking the new file": "Comprobando el archivo nuevo",
    "The new file is not faithful to the original: {problems}":
        "El archivo nuevo no es fiel al original: {problems}",
    "The whole film scores {mean:.1f} (worst moments {low:.1f}), less than asked: "
    "the original is kept":
        "La película entera puntúa {mean:.1f} (peores momentos {low:.1f}), menos de lo pedido: "
        "se deja el original",
    "The new file only saved {saving:.0%}: the original is kept":
        "El archivo nuevo solo ahorraba un {saving:.0%}: se deja el original",
    "It could not be written in the history": "No se pudo anotar en el historial",
    "The video is a small part of the file: there is nothing to save":
        "El vídeo ocupa poco del archivo: no hay qué ahorrar",
    "It cannot be made smaller without it showing": "No se puede reducir sin que se note",
    "It would only save {saving:.0%}: not worth it":
        "Solo ahorraría un {saving:.0%}: no merece la pena",
    "The file is no longer there": "El archivo ya no está",

    # core/fetch.py
    "what arrived is not the expected file": "lo que llegó no es el archivo esperado",
    "ffmpeg.exe and ffprobe.exe are not in what arrived":
        "lo que llegó no trae ffmpeg.exe y ffprobe.exe",

    # core/plan.py
    "It has no video": "No tiene vídeo",
    "Its length could not be read": "No se pudo leer su duración",
    "It has more than one video track": "Tiene más de una pista de vídeo",
    "This tool already compressed it": "Ya lo comprimió esta herramienta",
    "Already recompressed with {encoder}: it gets no second pass":
        "Ya recomprimido con {encoder}: no se le da otra pasada",
    "x265 already compressed it at CRF {crf:g}: it gets no second pass":
        "x265 ya lo comprimió a CRF {crf:g}: no se le da otra pasada",
    "It already uses a more efficient codec ({codec})":
        "Ya usa un códec más eficiente ({codec})",
    "Dolby Vision: re-encoding it would ruin it": "Dolby Vision: recodificarlo lo estropearía",
    "Dynamic HDR (HDR10+): re-encoding it would lose that metadata":
        "HDR dinámico (HDR10+): recodificarlo perdería esos metadatos",
    "{light}: left as it is": "{light}: se deja como está",
    "Interlaced video: left as it is": "Vídeo entrelazado: se deja como está",
    "Video rotated with a rotation flag: left as it is":
        "Vídeo girado con una marca de rotación: se deja como está",
    "RGB picture or picture with transparency: left as it is":
        "Imagen RGB o con transparencia: se deja como está",
    "It has a cover of a kind that could not be kept":
        "Tiene una carátula de un tipo que no se podría conservar",
    "Already HEVC": "Ya es HEVC",
    "{count} data track is not kept": "No se conserva {count} pista de datos",
    "{count} data tracks are not kept": "No se conservan {count} pistas de datos",

    # core/swap.py
    "The original is no longer there: {name}": "El original ya no está: {name}",
    "The original could not be set aside: {error}": "No se pudo apartar el original: {error}",
    "The new file could not be put in place, nor the original given back its name: "
    "it is intact as “{name}” and gets its name back when the folder is scanned":
        "No se pudo colocar el archivo nuevo ni devolver el original a su nombre: está intacto "
        "como «{name}» y vuelve a su nombre al explorar la carpeta",
    "The new file could not be put in place: {error}":
        "No se pudo colocar el archivo nuevo: {error}",
    "The original could not be sent to the Recycle Bin ({error}): it is still beside the file":
        "No se pudo enviar el original a la papelera ({error}): sigue junto al archivo",
    "The original could not be deleted ({error}): it is still beside the file":
        "No se pudo borrar el original ({error}): sigue junto al archivo",
    "The original could not be moved to the backup folder ({error}): it is still beside "
    "the file":
        "No se pudo mover el original a la carpeta de copias ({error}): sigue junto al archivo",
    "The original is no longer at {backup}": "El original ya no está en {backup}",
    "The compressed file could not be set aside: {error}":
        "No se pudo apartar el archivo comprimido: {error}",
    "The original could not be restored ({error}): it is still in {backup}, and the "
    "compressed file was left as “{name}”":
        "No se pudo restaurar el original ({error}): sigue en {backup}, y el archivo comprimido "
        "quedó como «{name}»",
    "The original could not be restored: {error}": "No se pudo restaurar el original: {error}",
    "The original is back. The compressed file could not be sent to the Recycle Bin: "
    "it was left as “{name}”":
        "El original está de vuelta. El archivo comprimido no se pudo enviar a la papelera: "
        "quedó como «{name}»",

    # core/verify.py
    "The new file has no video": "El archivo nuevo no tiene vídeo",
    "The new video is not HEVC ({codec})": "El vídeo nuevo no es HEVC ({codec})",
    "The picture size changed: {before} → {after}":
        "Cambió el tamaño de la imagen: {before} → {after}",
    "The pixel shape changed: {before} → {after}": "Cambió la forma del píxel: {before} → {after}",
    "It lost color depth: {before} → {after} bits":
        "Perdió profundidad de color: {before} → {after} bits",
    "The color detail changed: {before} → {after}":
        "Cambió el detalle de color: {before} → {after}",
    "The frame rate changed: {before} → {after} fps": "Cambió la cadencia: {before} → {after} fps",
    "The color {word} changed: {before} → {after}": "Cambió el color ({word}): {before} → {after}",
    "range": "rango",
    "matrix": "matriz",
    "transfer": "transferencia",
    "primaries": "primarios",
    "none": "nada",
    "The kind of picture changed: {before} → {after}":
        "Cambió el tipo de imagen: {before} → {after}",
    "normal": "normal",
    "The HDR metadata changed (the light the film was made for)":
        "Cambiaron los metadatos HDR (la luz para la que se hizo la película)",
    "The length changed: {before:.1f} → {after:.1f} s":
        "Cambió la duración: {before:.1f} → {after:.1f} s",
    "The chapters changed: it had {before} and has {after}":
        "Cambiaron los capítulos: tenía {before} y tiene {after}",
    "The title changed: {change}": "Cambió el título: {change}",
    "A cover is missing: it had {before} and has {after}":
        "Falta la carátula: tenía {before} y tiene {after}",
    "The cover changed: {changes}": "Cambió la carátula: {changes}",
    "The encode produced no frames": "La codificación no produjo ningún fotograma",
    "ffmpeg dropped {count} frame": "ffmpeg descartó {count} fotograma",
    "ffmpeg dropped {count} frames": "ffmpeg descartó {count} fotogramas",
    "ffmpeg repeated {count} frame": "ffmpeg repitió {count} fotograma",
    "ffmpeg repeated {count} frames": "ffmpeg repitió {count} fotogramas",
    "Only {decoded} of {encoded} frames can be read from the new file":
        "Del archivo nuevo se leen {decoded} fotogramas de {encoded}",
    "Audio tracks are missing: it had {before} and has {after}":
        "Faltan pistas de audio: tenía {before} y tiene {after}",
    "Subtitle tracks are missing: it had {before} and has {after}":
        "Faltan pistas de subtítulos: tenía {before} y tiene {after}",
    "Attachments are missing: it had {before} and has {after}":
        "Faltan pistas de adjuntos: tenía {before} y tiene {after}",
    "Audio track {number}": "Pista de audio {number}",
    "Subtitle track {number}": "Pista de subtítulos {number}",
    "Attachment {number}": "Pista de adjuntos {number}",
    "{track}: the name changed ({change})": "{track}: cambió el nombre ({change})",
    "{track}: the codec changed ({before} → {after})":
        "{track}: cambió el códec ({before} → {after})",
    "{track}: the channels changed ({before} → {after})":
        "{track}: cambiaron los canales ({before} → {after})",
    "{track}: the language changed ({before} → {after})":
        "{track}: cambió el idioma ({before} → {after})",
    "{track}: its title changed ({change})": "{track}: cambió su título ({change})",
    "{track}: the {flags} flag changed": "{track}: cambió la marca {flags}",
    "“{before}” → “{after}”": "«{before}» → «{after}»",

    # web/server.py
    "Not found": "No existe",
    "Not allowed": "No",
    "Unknown action": "No sé hacer eso",
    "It cannot be undone": "No se puede deshacer",
    "{path} cannot be opened": "No se puede abrir {path}",
    "That file is no longer there": "Ese archivo ya no está",
    "A number is missing": "Falta un número",
    "The list of films is missing": "Falta la lista de películas",
    "The list of folders is missing": "Falta la lista de carpetas",
    "The request is too large": "Petición demasiado grande",
    "The request cannot be understood": "No se entiende la petición",
}
