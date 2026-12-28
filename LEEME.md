# SARD DESING 2.2 · Conversor de audio

SARD DESING convierte archivos MP3 y WAV a WAV y OGG, manteniendo la velocidad y el tono originales. La interfaz web está en español. Usa audio propio o autorizado.

## Inicio en Windows

1. Extrae el ZIP completo en una carpeta nueva de Documentos. Si conservas copias .nox del editor anterior, mantén aquella versión para abrirlas. Esta versión automática solo recibe WAV y MP3.
2. Abre **INICIAR.cmd**. El iniciador crea un entorno .venv e instala los paquetes. La primera vez necesitas internet y Python 3.12 de 64 bits o posterior con pip. Si falta Python, puedes instalarlo desde [Python para Windows](https://www.python.org/downloads/windows/).
3. Deja abierta la consola. La página se abre en el navegador. Si necesitas entrar manualmente, usa [la dirección local](http://127.0.0.1:5085/). Pulsa Ctrl+C en la consola para cerrar la app.

Si prefieres instalarla manualmente, abre PowerShell en la carpeta donde está app.py.

~~~powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements.txt
.\.venv\Scripts\python.exe app.py
~~~

## Uso

- Selecciona o arrastra tu audio al recuadro de entrada. La conversión comienza de inmediato. Admite pistas de 0,1 segundos a 8 minutos y de hasta 50 MiB. Si arrastras más de una, se procesan en orden.
- En **Registro de sesión** verás la hora, el nombre de la entrada, el estado de cada solicitud, los ajustes aplicados, la duración y el tamaño de ambas salidas. Si hay un error, la cola continúa.
- Pulsa **Descargar OGG** o **Descargar WAV**. Puedes guardar ambos. Los enlaces funcionan solo en la pestaña actual. Descarga las pistas antes de recargar o cerrar la página. Las copias guardadas en tu computadora permanecen allí.
- El nombre de cada par sigue el patrón sard_1798230673_t85c93.ogg y sard_1798230673_t85c93.wav. La marca de tiempo en segundos y los seis caracteres finales se generan en cada conversión. El navegador puede añadir un número al descargar más de una vez el mismo archivo. Windows elige el icono según la aplicación predeterminada.



## Sonido y formatos

La velocidad y el tono se conservan sin cambios. La ganancia está en **−5 dB** y un limitador de picos actúa sobre la mezcla antes de exportar.

Una entrada de 84,1 segundos dura aproximadamente 84,1 segundos al salir. El tamaño varía según la duración, la música y el formato. Se conservan las pausas naturales a la nueva velocidad. Los créditos existentes de título, álbum y artista se copian cuando son legibles y el contenedor los admite. Conserva tus originales si necesitas la portada u otras etiquetas.

| Salida | Codificación | Canales | Frecuencia |
|---|---|---|---|
| OGG | Vorbis con tasa nominal de 256 kb/s y tasa efectiva variable | Estéreo | 48 kHz |
| WAV | PCM de 24 bits | Estéreo | 48 kHz |

En modo local el audio se procesa en tu PC. La aplicación usa una carpeta temporal por trabajo y la retira al terminar. Los enlaces de descarga consumen recursos del navegador mientras está abierta la sesión. Si conviertes muchas pistas largas, guarda los resultados y recarga para liberar recursos.

## Publicar en Render

1. Sube esta carpeta a un repositorio Git y crea un servicio **Web Service** desde ese repositorio.
2. Usa Python 3.12. El comando de compilación es `pip install -r requirements.txt`; el comando de inicio es `python app.py`.
3. En Environment agrega `NOX_MODE=production`, `NOX_SECRET` con una clave aleatoria larga (32 caracteres o más) y `NOX_HOSTS` con el hostname exacto de tu servicio, por ejemplo `tu-servicio.onrender.com`. Render proporciona `PORT` automáticamente.
4. Guarda los cambios y revisa los logs del despliegue. La app enlaza el servidor a `0.0.0.0` cuando está en producción.

No publiques el valor de `NOX_SECRET`. La aplicación no incluye inicio de sesión; no compartas públicamente un enlace si no has configurado una capa de acceso.

## Linux y macOS

Se recomienda Python 3.12. Para FFmpeg se necesitan los filtros asetrate, aresample y alimiter, y los codificadores pcm_s24le y libvorbis. La app busca una versión compatible en el sistema y en imageio-ffmpeg. En caso necesario, define NOX_FFMPEG con la ruta completa del ejecutable.

~~~sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
~~~

## Despliegue privado con Docker y Caddy

Usa un VPS con Docker, OpenSSL y Caddy 2.10 o posterior en el host. Apunta un dominio al servidor y sustituye audio.example.com en los dos archivos de configuración. Permite el acceso web a Caddy en los puertos 80 y 443. El ejemplo limita el puerto 5085 al host. La app web no incluye un formulario de acceso. Restringe el acceso externo en el proxy.

1. Desde la carpeta de SARD DESING, ejecuta en Bash los siguientes comandos. Si ya existe una instancia de la versión anterior, usa un nombre de contenedor y un puerto de host libres y ajusta el proxy en consecuencia.

~~~bash
docker build --pull -t sard-desing:2 .
umask 077
printf 'NOX_HOSTS=audio.example.com\nNOX_SECRET=%s\n' "$(openssl rand -hex 32)" > "$HOME/sard-desing.env"
docker run -d --name sard-desing --restart unless-stopped \
  --env-file "$HOME/sard-desing.env" -p 127.0.0.1:5085:5085 \
  --memory=2g --cpus=2 --pids-limit=128 --cap-drop=ALL \
  --security-opt=no-new-privileges sard-desing:2
docker logs sard-desing
~~~

2. Genera una contraseña para el sitio con **caddy hash-password**. Copia el bloque de Caddyfile.example en la configuración de Caddy. Sustituye el dominio y el marcador del hash por los datos reales. Conserva la configuración de los demás sitios.
3. Valida y vuelve a cargar la configuración. Ajusta la ruta si corresponde. El nombre de usuario del ejemplo es estudio.

~~~bash
sudo caddy validate --config /etc/caddy/Caddyfile
sudo systemctl reload caddy
curl -u estudio https://audio.example.com/health
~~~

4. Verifica que ok sea true, entra por HTTPS y prueba las descargas. La instancia admite dos conversiones simultáneas. Ajusta los recursos y los límites del proxy a la carga. Comprueba las condiciones del proveedor para conversión de audio y subidas de hasta 51 MiB contando el formulario. Si lo usan terceros, establece límites de acceso y explica dónde se procesa su audio.

## Ayuda y pruebas

- **Puerto ocupado.** Cierra la otra instancia o cambia la variable PORT. El servicio necesita una conexión de bucle local permitida por el equipo.
- **Error de sesión.** Guarda las conversiones terminadas y recarga la página después de reiniciar el servidor.
- **Motor no disponible.** Confirma que tienes Python 3.12 o posterior y los códecs señalados arriba. En Windows puedes volver a instalar los paquetes con las instrucciones manuales.
- **Pruebas.** Desde la carpeta del proyecto ejecuta INICIAR.cmd pruebas en Windows o .venv/bin/python -m unittest discover -s tests -v en Linux. La suite usa tonos sintéticos y el motor de conversión real.

## Estructura

- app.py contiene el servidor Flask y Waitress. La ruta POST /api/convert recibe el campo audio y devuelve una respuesta multipart con los dos archivos. El navegador crea enlaces de descarga locales.
- engine.py comprueba y decodifica la entrada, procesa el audio una vez, calcula la forma de onda y genera los dos formatos.
- templates/index.html, static/style.css y static/studio.js implementan la interfaz, la cola y el registro. Los iconos proceden de Lucide. La licencia está en LICENCIA-ICONOS.txt.
- [Flask con Waitress](https://flask.palletsprojects.com/en/stable/deploying/waitress/) · [Filtros de FFmpeg](https://ffmpeg.org/ffmpeg-filters.html) · [Autenticación de Caddy](https://caddyserver.com/docs/caddyfile/directives/basic_auth) · [Proxy de Caddy](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy)
