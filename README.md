# VehicleIot

This project was generated using [Angular CLI](https://github.com/angular/angular-cli) version 22.2.3.

## Ejecutar el sistema

El backend Python lee el puerto serial del Arduino y expone la API en el puerto 5000. La aplicación Angular consulta esa API mediante el proxy de desarrollo.

1. Conecta el Arduino por USB y cierra el Monitor Serial del IDE si está abierto; el puerto serial solo puede ser usado por un programa a la vez.
2. En una terminal, inicia el backend:

   ```bash
   python -m pip install pyserial flask flask-cors
   python backend.py
   ```

3. En otra terminal, inicia Angular:

   ```bash
   npm start
   ```

Abre `http://localhost:4200/`. El proxy de `proxy.conf.json` está configurado para todas las ejecuciones de `ng serve` y reenvía `/api` a `http://127.0.0.1:5000`. Si hay más de un puerto serial conectado y se elige el incorrecto, configura `ARDUINO_PORT` con el puerto del Arduino (por ejemplo, `COM3`) antes de iniciar el backend.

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
