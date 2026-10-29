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

// Escala de respuesta del ASRS v1.1 en español (5 opciones), igual que la
// versión en papel que se usa en el estudio.
const ESCALA_ASRS = ['Nunca', 'Raramente', 'Algunas veces', 'A menudo', 'Muy a menudo'];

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


// ==================================================================
// ACTUALIZAR EL ASRS EN EL CUESTIONARIO YA CREADO
// ==================================================================
//
// Ejecuta la función actualizarASRS (NO vuelvas a ejecutar crearFormularios,
// eso crearía formularios nuevos con enlaces distintos). Busca en tu Drive
// el formulario "Fenotipado Digital · Cuestionario inicial" y reemplaza el
// texto provisional de las Partes A y B por los 18 reactivos de la Escala
// de Autoinforme para TDAH en Adultos (ASRS-v1.1) en español. Los enlaces
// prellenados no cambian.

const INSTRUCCIONES_ASRS =
  'Por favor, responda las siguientes preguntas evaluándose a sí mismo según cada uno de ' +
  'los criterios. A medida que conteste cada pregunta, marque la opción que mejor describa ' +
  'cómo se ha sentido y cómo se ha comportado durante los últimos seis meses.';

const ASRS_PARTE_A = [
  '1. ¿Con qué frecuencia tiene dificultades para terminar los detalles finales de un proyecto, una vez que ya ha completado las partes más difíciles?',
  '2. ¿Con qué frecuencia tiene dificultad para poner las cosas en orden cuando debe realizar una tarea que requiere organización?',
  '3. ¿Con qué frecuencia tiene problemas para recordar citas u obligaciones?',
  '4. Cuando tiene una tarea que requiere mucho esfuerzo mental, ¿con qué frecuencia la evita o retrasa comenzarla?',
  '5. ¿Con qué frecuencia se mueve o se inquieta con las manos o los pies cuando tiene que permanecer sentado durante mucho tiempo?',
  '6. ¿Con qué frecuencia se siente excesivamente activo y con la necesidad de hacer cosas, como si estuviera “impulsado por un motor”?'
];

const ASRS_PARTE_B = [
  '7. ¿Con qué frecuencia comete errores por descuido cuando tiene que trabajar en un proyecto aburrido o difícil?',
  '8. ¿Con qué frecuencia tiene dificultad para mantener la atención cuando realiza un trabajo aburrido o repetitivo?',
  '9. ¿Con qué frecuencia tiene dificultad para concentrarse en lo que las personas le dicen, incluso cuando le están hablando directamente?',
  '10. ¿Con qué frecuencia pierde cosas o tiene dificultad para encontrarlas en casa o en el trabajo?',
  '11. ¿Con qué frecuencia se distrae por la actividad o el ruido que hay a su alrededor?',
  '12. ¿Con qué frecuencia se levanta de su asiento en reuniones u otras situaciones en las que se espera que permanezca sentado?',
  '13. ¿Con qué frecuencia se siente inquieto o nervioso?',
  '14. ¿Con qué frecuencia tiene dificultad para relajarse y descansar cuando dispone de tiempo para sí mismo?',
  '15. ¿Con qué frecuencia se encuentra hablando demasiado cuando está en situaciones sociales?',
  '16. Cuando está en una conversación, ¿con qué frecuencia se sorprende terminando las frases de las personas con las que habla antes de que ellas mismas las terminen?',
  '17. ¿Con qué frecuencia tiene dificultad para esperar su turno en situaciones en las que se requiere hacerlo?',
  '18. ¿Con qué frecuencia interrumpe a otras personas cuando están ocupadas?'
];

function buscarFormulario_(titulo) {
  const archivos = DriveApp.getFilesByName(titulo);
  const encontrados = [];
  while (archivos.hasNext()) {
    const archivo = archivos.next();
    if (!archivo.isTrashed()) encontrados.push(archivo);
  }
  if (encontrados.length === 0) {
    throw new Error('No encontré en tu Drive el formulario "' + titulo + '".');
  }
  if (encontrados.length > 1) {
    throw new Error('Hay ' + encontrados.length + ' formularios llamados "' + titulo +
      '". Deja solo uno (manda los demás a la papelera) y vuelve a ejecutar.');
  }
  return FormApp.openById(encontrados[0].getId());
}

function actualizarASRS() {
  const form = buscarFormulario_('Fenotipado Digital · Cuestionario inicial');

  const partes = {
    'ASRS v1.1 · Parte A': ASRS_PARTE_A,
    'ASRS v1.1 · Parte B': ASRS_PARTE_B
  };

  let actualizados = 0;

  form.getItems(FormApp.ItemType.GRID).forEach(function (item) {
    const filas = partes[item.getTitle()];
    if (!filas) return;
    item.asGridItem()
      .setHelpText(INSTRUCCIONES_ASRS)
      .setRows(filas)
      .setColumns(ESCALA_ASRS);
    actualizados++;
  });

  if (actualizados !== 2) {
    throw new Error('Esperaba encontrar las 2 partes del ASRS y encontré ' + actualizados +
      '. ¿Cambiaste el título de alguna?');
  }

  Logger.log('Listo: ASRS actualizado (Parte A: 6 reactivos, Parte B: 12 reactivos).');
  Logger.log('Revísalo aquí: ' + form.getEditUrl());
}

// ==================================================================
// ACTUALIZAR EL UEQ-S EN EL CUESTIONARIO FINAL YA CREADO
// ==================================================================
//
// Ejecuta la función actualizarUEQ (NO crearFormularios). Pone en los
// "Par 1" a "Par 8" del cuestionario final las palabras de la versión
// oficial en español del UEQ-S (documento "Items of the short version of
// the User Experience Questionnaire", ueq-online.org), en su orden
// oficial y con el polo positivo a la derecha.
//
// Puntuación: cada respuesta 1-7 se convierte a -3..+3 (respuesta - 4).
//   Calidad pragmática = promedio de los pares 1-4
//   Calidad hedónica   = promedio de los pares 5-8
//   Global             = promedio de los 8

const UEQS_ES = [
  ['obstructivo', 'impulsor de apoyo'],
  ['complicado', 'fácil'],
  ['ineficiente', 'eficiente'],
  ['confuso', 'claro'],
  ['aburrido', 'emocionante'],
  ['no interesante', 'interesante'],
  ['convencional', 'original'],
  ['convencional', 'novedoso']
];

function actualizarUEQ() {
  const form = buscarFormulario_('Fenotipado Digital · Cuestionario final');

  let actualizados = 0;

  form.getItems(FormApp.ItemType.SCALE).forEach(function (item) {
    const coincide = /^Par (\d)$/.exec(item.getTitle());
    if (!coincide) return;
    const par = UEQS_ES[Number(coincide[1]) - 1];
    if (!par) return;
    item.asScaleItem().setBounds(1, 7).setLabels(par[0], par[1]);
    actualizados++;
  });

  if (actualizados !== UEQS_ES.length) {
    throw new Error('Esperaba 8 pares ("Par 1" a "Par 8") y encontré ' + actualizados +
      '. ¿Cambiaste el título de alguno?');
  }

  Logger.log('Listo: UEQ-S actualizado (8 pares en español).');
  Logger.log('Revísalo aquí: ' + form.getEditUrl());
}

// ==================================================================
// ENVÍO AUTOMÁTICO DE RESPUESTAS AL SERVIDOR DEL ESTUDIO
// ==================================================================
//
// Con esto las respuestas llegan solas a tu panel de investigación, sin
// descargar CSV.
//
//   1. En tu PC: python -m server.manage forms-key   (copia la clave)
//   2. Pega la clave abajo en CLAVE_FORMULARIOS y revisa SERVIDOR_URL.
//   3. Guarda y ejecuta la función instalarEnvioAutomatico (una sola vez).
//      Google pedirá permiso para "conectarse a un servicio externo".
//
// Cada respuesta se envía al momento. Además, cada hora se reenvían todas
// (por si tu PC estaba apagada); el servidor ignora las que ya tenía.

const SERVIDOR_URL = 'https://fenotipado.tailbee0bf.ts.net';
const CLAVE_FORMULARIOS = 'PEGA_AQUI_LA_CLAVE_DE_FORMS_KEY';

const FORMULARIOS = {
  'Fenotipado Digital · Cuestionario inicial': 'inicial',
  'Fenotipado Digital · Cuestionario final': 'final'
};

function instalarEnvioAutomatico() {
  // Las claves reales miden 43 caracteres y no tienen espacios ni guiones bajos.
  if (CLAVE_FORMULARIOS.length < 30 || CLAVE_FORMULARIOS.indexOf('_CLAVE_') !== -1) {
    throw new Error('Primero pega en CLAVE_FORMULARIOS la clave de "python -m server.manage forms-key".');
  }

  // Quitar activadores anteriores de este proyecto para no duplicarlos
  ScriptApp.getProjectTriggers().forEach(function (t) {
    const f = t.getHandlerFunction();
    if (f === 'alEnviarRespuesta' || f === 'enviarRespuestasExistentes') {
      ScriptApp.deleteTrigger(t);
    }
  });

  Object.keys(FORMULARIOS).forEach(function (titulo) {
    const form = buscarFormulario_(titulo);
    ScriptApp.newTrigger('alEnviarRespuesta').forForm(form).onFormSubmit().create();
  });

  ScriptApp.newTrigger('enviarRespuestasExistentes').timeBased().everyHours(1).create();

  Logger.log('Envío automático activado para los dos cuestionarios.');
  enviarRespuestasExistentes();
}

// Se ejecuta sola cada vez que alguien envía un formulario.
function alEnviarRespuesta(e) {
  const kind = FORMULARIOS[e.source.getTitle()];
  if (!kind) return;
  enviarRespuesta_(kind, e.response);
}

// Reenvía todas las respuestas (el servidor descarta las repetidas).
function enviarRespuestasExistentes() {
  Object.keys(FORMULARIOS).forEach(function (titulo) {
    const form = buscarFormulario_(titulo);
    const kind = FORMULARIOS[titulo];
    let enviadas = 0;
    let errores = 0;
    form.getResponses().forEach(function (respuesta) {
      if (enviarRespuesta_(kind, respuesta)) { enviadas++; } else { errores++; }
    });
    Logger.log(titulo + ': ' + enviadas + ' enviadas, ' + errores + ' con error.');
  });
}

// Convierte una respuesta al mismo formato que la descarga en CSV:
// { "Título de la pregunta": "respuesta", "Cuadrícula [fila]": "opción" }
function respuestaComoTabla_(respuesta) {
  const answers = {};
  respuesta.getItemResponses().forEach(function (ir) {
    const item = ir.getItem();
    const titulo = item.getTitle();
    const valor = ir.getResponse();

    if (item.getType() === FormApp.ItemType.GRID) {
      const filas = item.asGridItem().getRows();
      filas.forEach(function (fila, i) {
        answers[titulo + ' [' + fila + ']'] = (valor && valor[i]) ? String(valor[i]) : '';
      });
    } else if (Array.isArray(valor)) {
      answers[titulo] = valor.join(', ');
    } else {
      answers[titulo] = valor === null || valor === undefined ? '' : String(valor);
    }
  });
  return answers;
}

function enviarRespuesta_(kind, respuesta) {
  const answers = respuestaComoTabla_(respuesta);
  const pid = String(answers['Número de participante'] || '').trim().toUpperCase();
  if (!/^P[0-9]{3,6}$/.test(pid)) return false;

  const r = UrlFetchApp.fetch(SERVIDOR_URL + '/api/forms/' + kind, {
    method: 'post',
    contentType: 'application/json',
    headers: { 'X-Forms-Key': CLAVE_FORMULARIOS },
    payload: JSON.stringify({
      participant_id: pid,
      response_id: respuesta.getId(),
      submitted_at: respuesta.getTimestamp().toISOString(),
      answers: answers
    }),
    muteHttpExceptions: true
  });

  const code = r.getResponseCode();
  if (code !== 200) {
    Logger.log('No se pudo enviar ' + pid + ' (' + kind + '): HTTP ' + code + ' ' + r.getContentText().slice(0, 200));
    return false;
  }
  return true;
}
