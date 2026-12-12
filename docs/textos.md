# Cómo se escriben los textos de la app

Norma para todo texto que ve el operador: botones, menús, títulos, ayudas, avisos, errores,
estados y descripciones emergentes. Decisión del 12/12/2026: textos **neutros, como los de
cualquier aplicación**, con trato de **tú**. Reemplaza la del 15/11/2026 (trato de usted).

Se basa en la guía de estilo de Microsoft para el español neutro (*Spanish (Neutral) Style
Guide*, `download.microsoft.com/…/spa-neu-StyleGuide.pdf`): secciones 3 (*Microsoft voice*),
5.1.5 (*Capitalization*), 5.1.13 (*Pronouns*) y 6.3.1 (*Error messages*). Lo que la guía no
cubre lo decide el glosario de abajo.

## Las reglas

1. **Lo impersonal primero.** La guía prefiere la forma impersonal a repetir «tú». Antes de
   hablarle al operador, decir lo que pasa: «No se pudo guardar», «Sin conexión con el catálogo».
2. **Botones, menús y comandos en infinitivo**: «Guardar», «Copiar disco», «Enviar a Convertir»,
   «Elegir carpeta…». Nunca imperativo en un botón.
3. **Títulos y nombres de secciones con sustantivos**: «Carpetas», «Opciones avanzadas»,
   «Conexión al catálogo».
4. **Cuando hay que indicar qué hacer, tú** (imperativo de tú, nunca voseo ni usted):
   «Elige una carpeta», «Haz clic en «Copiar»», «Vuelve a intentarlo», «Conecta el disco».
   Posesivos: «tu», «tus». Sin «por favor».
5. **Errores en dos partes separadas por punto**: qué pasó y qué hacer.
   «No se pudo abrir la imagen. Comprueba que el archivo siga en su carpeta.»
   - «No se puede…» / «No se pudo…» (el pasado si importa que ya ocurrió).
   - «No se encuentra…» para lo que falta.
   - «… no disponible» sin verbo: «Vista previa no disponible».
   - Nada de «ha ocurrido», «ocurrió», «falló» ni signos de exclamación.
6. **Mayúscula solo en la primera palabra** (y nombres propios): «Copiar disco», no «Copiar Disco».
7. **Frases cortas y completas.** Nada de etiquetas abreviadas que no se entienden solas
   («3 elegidas adentro» → «3 subcarpetas marcadas»). Sin muletillas ni frases de charla.
8. **Sin regionalismos**: escribir como lo entendería cualquier hispanohablante.
   No: tildar, destildar, grilla, de a dos, adentro, acá, recién, chequear, anda/andar, a mano, bajar
   (por descargar), mandar (por enviar). Sí: marcar, desmarcar, cuadrícula, de dos en dos, dentro,
   aquí, hace un momento, comprobar, funcionar, manualmente, descargar, enviar.
9. **Sin jerga técnica** (sigue igual): nada de IP, rutas del sistema, nombres de programas
   internos, códigos ni errores crudos. Fechas como 15/11/2026.
10. **Un verbo por concepto** (glosario abajo). Si un botón dice «Quitar», el texto que lo
    explica también dice «Quitar».

## Glosario

| Usar | No usar | Cuándo |
|---|---|---|
| Seleccionar | marcar, tildar | elegir elementos en la cuadrícula o en una lista |
| Elegir | escoger | tomar una opción entre varias (carpeta, fondo, modo) |
| Marcar / desmarcar | tildar / destildar | casillas |
| Quitar | sacar, borrar | sacar de una lista, del catálogo o de la cuadrícula sin tocar el archivo |
| Eliminar | borrar | borrar archivos de verdad |
| Agregar | añadir, sumar | poner en una lista |
| Descargar | bajar | traer de internet o del NAS |
| Enviar | mandar | pasar a otra pestaña u otro equipo |
| Hacer clic | tocar, pulsar, cliquear | ratón |
| Arrastrar | | |
| Cuadrícula | grilla | la vista de miniaturas |
| Puntero | mouse, cursor | «Deja el puntero sobre…» |
| Elemento | ítem | foto o video de la cuadrícula, cuando no importa cuál |
| Etiqueta, lugar, evento, persona | tag | |
| Volver a intentarlo | reintentar (en frases) | el botón sí puede decir «Reintentar» |
| Grabadora | HyperDeck, discos | el grabador de video y su pestaña |
| Servidor | NAS, TrueNAS | el equipo de la iglesia donde están los archivos y el catálogo (decisión del 12/12/2026) |
| Restablecer | volver a lo estándar | dejar las opciones como vienen |

## Ejemplos

| Antes | Ahora |
|---|---|
| Seleccione uno o varios elementos y elija «Enviar a Convertir». | Selecciona uno o varios elementos y elige «Enviar a Convertir». |
| Esa carpeta no está entre las que se catalogan. Tíldela antes en las opciones avanzadas (⚙). | Esa carpeta no se cataloga. Márcala antes en las opciones avanzadas (⚙). |
| Se agrupan de a dos según el orden de la grilla. | Se agrupan de dos en dos según el orden de la cuadrícula. |
| La descarga quedó incompleta. Intente nuevamente. | Descarga incompleta. Vuelve a intentarlo. |
| No hay nada que coincida con la búsqueda. Pruebe con otra palabra o elija «Todo» arriba. | No hay resultados. Prueba con otra palabra o elige «Todo». |

`tests_ui.py` (`TestRegistroDeLosTextos`) falla si en un texto de la app aparece voseo, usted
o una de las palabras de la regla 8.
