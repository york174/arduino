# VehicleIot

This project was generated using [Angular CLI](https://github.com/angular/angular-cli) version 22.2.3.

## Ejecutar el sistema

El backend Python lee el puerto serial del Arduino y expone la API en el puerto 5000. La aplicación Angular consulta esa API mediante el proxy de desarrollo.

1. Conecta el Arduino por USB y cierra el Monitor Serial del IDE si está abierto; el puerto serial solo puede ser usado por un programa a la vez.
2. Instala las dependencias e inicia el backend:

   ```bash
   python -m pip install -r requirements.txt
   python backend.py
   ```

3. En otra terminal, inicia Angular:

   ```bash
   npm start
   ```

Abre `http://localhost:4200/`. El proxy de `proxy.conf.json` está configurado para todas las ejecuciones de `ng serve` y reenvía `/api` a `http://127.0.0.1:5000`. Si hay más de un puerto serial conectado y se elige el incorrecto, configura `ARDUINO_PORT` con el puerto del Arduino (por ejemplo, `COM3`) antes de iniciar el backend.

## Reconocimiento de placas

La sección **Reconocer placas** del dashboard usa `mi_modelo_placa.pt` para detectar placas y guardar una captura por vehículo en `capturas_placas/`. Inicia o detén la detección desde esa sección. De forma predeterminada, busca automáticamente una cámara disponible en los índices 0 a 9 y usa la primera que transmite video; conecta la cámara antes de iniciar el detector. Para seleccionar una cámara concreta, configura `PLATE_VIDEO_SOURCE` con su índice (por ejemplo, `1`). Para analizar un video, configura esa variable con su ruta, por ejemplo `carros.mp4`. Si el modelo tiene otro nombre o ubicación, configura `PLATE_MODEL_PATH`.

Las capturas se guardan cuando la detección alcanza una confianza de 0.65 y un ancho mínimo de 90 píxeles. El sistema detecta y captura la placa, pero no realiza OCR ni extrae el texto de la matrícula.

## Desplegar en Render

El archivo `render.yaml` configura un único servicio Docker que compila Angular y ejecuta Flask bajo Gunicorn en el mismo dominio. Para desplegarlo, sube el proyecto a GitHub y en Render crea un **Blueprint** conectado a ese repositorio; Render detectará `render.yaml` y construirá el servicio.

En Render, el dashboard y la API estarán disponibles desde la URL del servicio. El backend usa `HARDWARE_ENABLED=false` allí porque Render no puede acceder al puerto USB ni a la cámara de tu computadora. El sistema web se inicia, pero para usar esos dispositivos ejecuta el backend localmente en un equipo conectado a ellos. No habilites acceso público al puerto serial sin protección.

El sistema de archivos de Render puede ser temporal: el `registro_aforo.csv` local puede perderse al reiniciar o volver a desplegar. Para conservar datos de forma permanente, configura un almacenamiento persistente o guarda los registros en una base de datos.

## Code scaffolding

Angular CLI includes powerful code scaffolding tools. To generate a new component, run:

```bash
ng generate component component-name
```

For a complete list of available schematics (such as `components`, `directives`, or `pipes`), run:

```bash
ng generate --help
```

## Building

To build the project run:

```bash
ng build
```

This will compile your project and store the build artifacts in the `dist/` directory. By default, the production build optimizes your application for performance and speed.

## Running unit tests

To execute unit tests with the [Vitest](https://vitest.dev/) test runner, use the following command:

```bash
ng test
```

## Running end-to-end tests

For end-to-end (e2e) testing, run:

```bash
ng e2e
```

Angular CLI does not come with an end-to-end testing framework by default. You can choose one that suits your needs.

## Additional Resources

For more information on using the Angular CLI, including detailed command references, visit the [Angular CLI Overview and Command Reference](https://angular.dev/tools/cli) page.
