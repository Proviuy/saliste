# saliste

Saliste es una aplicación web que reúne eventos, fiestas, conciertos y otros planes de Maldonado y la costa. Permite explorar flyers, fechas, ubicaciones y, cuando es posible verificarlo, consultar el precio de la entrada individual disponible más barata y acceder a la página oficial de compra.

**Página:** [proviuy.github.io/saliste](https://proviuy.github.io/saliste/)

## Cómo instalarla en el celular

### iPhone (iOS)

1. Abrí [Saliste](https://proviuy.github.io/saliste/) en **Safari**.
2. Tocá el botón **Compartir**.
3. Elegí **Agregar a pantalla de inicio**.
4. Tocá **Agregar**.

### Android

1. Abrí [Saliste](https://proviuy.github.io/saliste/) en **Google Chrome**.
2. Tocá los tres puntos (⋮).
3. Elegí **Instalar aplicación** o **Agregar a pantalla principal**, según tu dispositivo.
4. Confirmá la instalación.

También podés usarla directamente desde el navegador, sin instalar nada.

## ¿Por qué hice esto?

Porque me encanta la joda y quería tener todos los eventos de todas las plataformas de venta disponibles en un solo lugar.

No soy programador: le pedí ayuda a ChatGPT para hacer esta app. Está pensada para mi uso personal, pero la comparto por si a alguien le sirve.

## ¿De dónde sale la información?

La app reúne información pública de estas tres plataformas:

- [RedTickets](https://redtickets.uy/)
- [Passline](https://home.passline.com/)
- [Entraste](https://app.entraste.com/)

Está centrada en las localidades de **Punta del Este, Maldonado, La Barra, Manantiales, Balneario Buenos Aires y José Ignacio**.

El proyecto es independiente y sin fines de lucro. Saliste no está afiliada a estas plataformas ni vende entradas: al elegir un evento, te dirige a la página oficial de compra. Los flyers y sus derechos corresponden a sus respectivos titulares y se enlazan desde las fuentes originales.

## Precios y disponibilidad

Se busca mostrar la entrada individual pública más barata que esté disponible, sin contar entradas agotadas, puntos bancarios, invitaciones, cortesías o promociones que obliguen a comprar varias entradas. Las entradas gratuitas solo se identifican como tales si realmente están abiertas a todo el público. Los precios están expresados en su moneda original; pueden cambiar y no necesariamente incluyen gastos de servicio.

La primera versión contiene una selección de eventos y precios revisados manualmente el 24/12/2026. No cuenta todavía con una conexión automática autorizada a las tres plataformas; no garantiza una cartelera completa ni disponibilidad en tiempo real. Si un precio no se pudo verificar, aparece “Consultar precio”. Verificá siempre los detalles y el precio final en la ticketera.

## Desarrollo

Aplicación estática, sin dependencias de producción. Para probar localmente:

```sh
python3 -m http.server 8080
```

Abrí http://localhost:8080. Los eventos están en `events.json`. Su fecha de revisión no debe cambiar si no se verificaron nuevamente. Los tests de la lógica de precios y filtros se ejecutan con `node --test`.

Hecho por **Provi**.
