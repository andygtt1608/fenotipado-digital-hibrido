/**
 * Crea en tu Google Drive los dos formularios del estudio de Fenotipado Digital:
 *
 *   1. Cuestionario inicial: número de participante, datos sociodemográficos,
 *      consentimiento expreso para datos de salud y escala ASRS v1.1.
 *   2. Cuestionario final: número de participante y UEQ-S (experiencia de uso).
 *
 * CÓMO USARLO
 *   1. Entra a https://script.google.com con tu cuenta y crea un "Proyecto nuevo".
 *   2. Borra el contenido y pega este archivo completo. Guarda (Ctrl+S).
 *   3. Arriba, elige la función crearFormularios y da clic en "Ejecutar".
 *      La primera vez Google pedirá permisos para crear formularios: acéptalos.
 *   4. Abre "Registro de ejecución": ahí aparecen los enlaces para editar cada
 *      formulario y los ENLACES PRELLENADOS para compilar el .exe.
 *
 * ANTES DE USARLOS CON PARTICIPANTES
 *   - ASRS: los 18 reactivos se crean con un texto provisional. Reemplázalos por
 *     el texto OFICIAL de la versión en español del ASRS v1.1 de la OMS (y cita la
 *     validación en español que uses en tu tesis).
 *   - UEQ-S: los 8 pares de adjetivos se crean con un texto provisional. Usa la
 *     versión oficial en español de https://www.ueq-online.org.
 *   No se incluyen aquí los textos de los instrumentos para que uses la versión
 *   oficial y validada, que es la que debes citar.
 */

// Escala oficial de respuesta del ASRS v1.1 (5 opciones)
const ESCALA_ASRS = ['Nunca', 'Rara vez', 'Algunas veces', 'Con frecuencia', 'Muy frecuentemente'];

// Valor de ejemplo válido para generar el enlace prellenado; se reemplaza por
// {participant_id}, que la app sustituye por el número real del participante.
const PID_EJEMPLO = 'P999999';

function crearFormularios() {
  const inicial = crearCuestionarioInicial_();
  const final = crearCuestionarioFinal_();

  Logger.log('================ CUESTIONARIO INICIAL ================');
  Logger.log('Editar:  ' + inicial.form.getEditUrl());
  Logger.log('Enlace prellenado para --formulario-inicial:');
  Logger.log(enlacePrellenado_(inicial.form, inicial.itemId));
  Logger.log('');
  Logger.log('================ CUESTIONARIO FINAL ==================');
  Logger.log('Editar:  ' + final.form.getEditUrl());
  Logger.log('Enlace prellenado para --formulario-final:');
  Logger.log(enlacePrellenado_(final.form, final.itemId));
}

// ------------------------------------------------------------------
// Utilidades
// ------------------------------------------------------------------

function preguntaParticipante_(form) {
  return form.addTextItem()
    .setTitle('Número de participante')
    .setHelpText('Lo muestra la aplicación del estudio (por ejemplo, P012). No escribas tu nombre.')
    .setRequired(true)
    .setValidation(
      FormApp.createTextValidation()
        .setHelpText('Escribe la letra P seguida de tu número, por ejemplo P012.')
        .requireTextMatchesPattern('^P[0-9]{3,6}$')
        .build()
    );
}

function enlacePrellenado_(form, itemId) {
  const item = form.getItemById(itemId).asTextItem();
  const url = form.createResponse()
    .withItemResponse(item.createResponse(PID_EJEMPLO))
    .toPrefilledUrl();
  return url.replace(PID_EJEMPLO, '{participant_id}');
}

function configurarFormulario_(form, descripcion) {
  form.setDescription(descripcion)
    .setCollectEmail(false)
    .setProgressBar(true)
    .setShowLinkToRespondAgain(false)
    .setAllowResponseEdits(false);
}

// ------------------------------------------------------------------
// 1. Cuestionario inicial
// ------------------------------------------------------------------

function crearCuestionarioInicial_() {
  const form = FormApp.create('Fenotipado Digital · Cuestionario inicial');

  configurarFormulario_(form,
    'Este cuestionario forma parte del estudio de Fenotipado Digital (Universidad Autónoma de ' +
    'Aguascalientes). Toma unos 5 minutos. Tus respuestas se identifican solo con tu número de ' +
    'participante; no escribas tu nombre en ninguna parte. El aviso de privacidad completo está ' +
    'en la aplicación del estudio.');

  form.setConfirmationMessage(
    '¡Gracias! Ya puedes volver a la aplicación y comenzar la primera tarea.');

  // ---- Página 1: identificación
  const pid = preguntaParticipante_(form);

  // ---- Página 2: datos sociodemográficos
  form.addPageBreakItem()
    .setTitle('Datos generales')
    .setHelpText('Se usan para describir a las personas participantes de forma agregada.');

  form.addTextItem()
    .setTitle('Edad (años)')
    .setRequired(true)
    .setValidation(
      FormApp.createTextValidation()
        .setHelpText('Escribe tu edad en años (18 o más).')
        .requireNumberBetween(18, 99)
        .build()
    );

  form.addMultipleChoiceItem()
    .setTitle('Género')
    .setChoiceValues(['Mujer', 'Hombre', 'No binario', 'Prefiero no decir'])
    .showOtherOption(true)
    .setRequired(true);

  form.addTextItem()
    .setTitle('Programa o carrera que estudias')
    .setRequired(true);

  form.addListItem()
    .setTitle('Semestre o nivel actual')
    .setChoiceValues(['1-2', '3-4', '5-6', '7-8', '9 o más', 'Posgrado', 'Otro'])
    .setRequired(true);

  form.addMultipleChoiceItem()
    .setTitle('Modalidad en la que estudias principalmente')
    .setChoiceValues(['Presencial', 'En línea', 'Mixta / híbrida'])
    .setRequired(true);

  form.addMultipleChoiceItem()
    .setTitle('En un día típico, ¿cuántas horas usas la computadora?')
    .setChoiceValues(['Menos de 2', '2 a 4', '5 a 7', '8 o más'])
    .setRequired(true);

  // Covariables relevantes para las métricas de teclado y mouse
  form.addSectionHeaderItem()
    .setTitle('Sobre cómo usas la computadora')
    .setHelpText('Estas respuestas ayudan a interpretar correctamente tus datos de teclado y mouse.');

  form.addMultipleChoiceItem()
    .setTitle('¿Con qué mano usas el mouse?')
    .setChoiceValues(['Derecha', 'Izquierda', 'Ambas'])
    .setRequired(true);

  form.addMultipleChoiceItem()
    .setTitle('¿Cómo escribes en el teclado?')
    .setChoiceValues([
      'Sin mirar el teclado (mecanografía)',
      'Mirando el teclado a veces',
      'Mirando el teclado casi siempre'
    ])
    .setRequired(true);

  form.addMultipleChoiceItem()
    .setTitle('¿Con qué harás las tareas del estudio?')
    .setChoiceValues([
      'Computadora de escritorio con mouse',
      'Laptop con mouse externo',
      'Laptop con touchpad'
    ])
    .setRequired(true);

  // ---- Página 3: consentimiento expreso para datos de salud
  const paginaConsentimiento = form.addPageBreakItem()
    .setTitle('Preguntas sobre atención (datos de salud)');

  const consentimiento = form.addMultipleChoiceItem()
    .setTitle('Consentimiento expreso para datos sensibles')
    .setHelpText(
      'Las siguientes preguntas tratan sobre síntomas de atención e hiperactividad y sobre ' +
      'diagnóstico de TDAH. Son datos relacionados con la salud y se consideran datos personales ' +
      'sensibles. Se usarán solo con fines estadísticos de investigación, identificados con tu ' +
      'número de participante. La escala ASRS es un instrumento de autorreporte: no es un ' +
      'diagnóstico. Responderlas es voluntario.')
    .setRequired(true);

  // ---- Página 4: salud y ASRS
  const paginaSalud = form.addPageBreakItem()
    .setTitle('Diagnóstico y síntomas')
    .setHelpText('Responde con sinceridad; no hay respuestas correctas ni incorrectas.');

  form.addMultipleChoiceItem()
    .setTitle('¿Algún profesional de la salud te ha diagnosticado TDAH?')
    .setChoiceValues(['Sí', 'No', 'Estoy en proceso de evaluación', 'Prefiero no decir'])
    .setRequired(true);

  form.addMultipleChoiceItem()
    .setTitle('¿Tomas actualmente algún medicamento para la atención o el TDAH?')
    .setChoiceValues(['Sí', 'No', 'Prefiero no decir'])
    .setRequired(true);

  form.addMultipleChoiceItem()
    .setTitle('Si tomas medicamento: ¿lo tomaste hoy, antes de hacer las tareas?')
    .setChoiceValues(['Sí', 'No', 'No tomo medicamento'])
    .setRequired(true);

  const reactivos = function (desde, hasta) {
    const filas = [];
    for (let i = desde; i <= hasta; i++) {
      filas.push('[REEMPLAZAR por el reactivo ' + i + ' oficial del ASRS v1.1 en español]');
    }
    return filas;
  };

  form.addGridItem()
    .setTitle('ASRS v1.1 · Parte A')
    .setHelpText('Piensa en cómo te has sentido y comportado durante los últimos 6 meses.')
    .setRows(reactivos(1, 6))
    .setColumns(ESCALA_ASRS)
    .setRequired(true);

  form.addGridItem()
    .setTitle('ASRS v1.1 · Parte B')
    .setHelpText('Piensa en cómo te has sentido y comportado durante los últimos 6 meses.')
    .setRows(reactivos(7, 18))
    .setColumns(ESCALA_ASRS)
    .setRequired(true);

  // Lógica de saltos: sin consentimiento se termina el formulario sin preguntas de salud
  consentimiento.setChoices([
    consentimiento.createChoice('Acepto responder las preguntas de salud', paginaSalud),
    consentimiento.createChoice('No acepto (terminar el cuestionario aquí)', FormApp.PageNavigationType.SUBMIT)
  ]);

  return { form: form, itemId: pid.getId() };
}

// ------------------------------------------------------------------
// 2. Cuestionario final (UEQ-S)
// ------------------------------------------------------------------

function crearCuestionarioFinal_() {
  const form = FormApp.create('Fenotipado Digital · Cuestionario final');

  configurarFormulario_(form,
    'Para terminar, cuéntanos cómo fue tu experiencia con la aplicación del estudio. ' +
    'Toma unos 2 minutos. No escribas tu nombre.');

  form.setConfirmationMessage('¡Gracias por completar el estudio!');

  const pid = preguntaParticipante_(form);

  form.addSectionHeaderItem()
    .setTitle('Experiencia con la aplicación (UEQ-S)')
    .setHelpText(
      'Para cada par de palabras, elige el punto que mejor describe la aplicación. ' +
      'Responde de forma espontánea; tu primera impresión es la importante.');

  // Guía en inglés de los 8 pares del UEQ-S (reemplazar por la versión oficial en español)
  const pares = [
    ['obstructive', 'supportive'],
    ['complicated', 'easy'],
    ['inefficient', 'efficient'],
    ['confusing', 'clear'],
    ['boring', 'exciting'],
    ['not interesting', 'interesting'],
    ['conventional', 'inventive'],
    ['usual', 'leading edge']
  ];

  pares.forEach(function (par, i) {
    form.addScaleItem()
      .setTitle('Par ' + (i + 1))
      .setBounds(1, 7)
      .setLabels('[REEMPLAZAR: ' + par[0] + ']', '[REEMPLAZAR: ' + par[1] + ']')
      .setRequired(true);
  });

  form.addParagraphTextItem()
    .setTitle('¿Algún comentario sobre la aplicación o las tareas? (opcional)');

  return { form: form, itemId: pid.getId() };
}
