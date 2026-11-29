#!/usr/bin/env node
/**
 * Verificación funcional de la máquina de estados del cuestionario secuencial.
 *
 *Comprueba el HTML generado sin navegador: monta un DOM mínimo, ejecuta la JS
 * de la variante alumno y verifica que «Siguiente» solo se habilita con
 * respuesta + justificación válida, que la entrega aparece en la última y que
 * el borrador restaura la pregunta en curso.
 *
 * Uso: node execution/harness_secuencial.js <alumno.html>
 * Sale 0 con un JSON de resumen; 1 con el error en stderr.
 */
'use strict';

const fs = require('fs');
const vm = require('vm');
const assert = require('assert');

const ruta = process.argv[2];
if (!ruta) {
  console.error('falta la ruta al HTML de alumno');
  process.exit(1);
}
const html = fs.readFileSync(ruta, 'utf8');
const bloques = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m => m[1]);
assert.strictEqual(bloques.length, 2, 'el HTML debe traer dos bloques script');

let comprobaciones = 0;
function check(condicion, mensaje) {
  comprobaciones += 1;
  assert.ok(condicion, mensaje);
}

function crear(storage) {
  const ids = new Map();
  function basico(id) {
    return {
      id, value: '', checked: false, disabled: false, hidden: false,
      textContent: '', className: '', _h: {},
      classList: { toggle() {}, add() {} },
      addEventListener(t, f) { this._h[t] = f; },
      dispatch(t) { if (this._h[t]) this._h[t]({ target: this }); },
      focus() {}, scrollIntoView() {}, closest() { return null; },
      querySelector() { return null; }, querySelectorAll() { return []; },
    };
  }
  ['contador', 'cuestionario', 'aviso-datos', 'estudiante-nombre',
   'estudiante-cedula', 'estudiante-grupo', 'siguiente', 'entrega',
   'progreso-texto', 'enviar', 'estado-entrega', 'borrador-estado']
    .forEach(id => ids.set(id, basico(id)));
  const radios = [];
  for (let n = 1; n <= 10; n++) {
    const sec = basico('p' + n);
    const opciones = ['A', 'B'].map(v => {
      const r = basico('q' + n + v);
      r.type = 'radio';
      r.name = 'q' + n;
      r.value = v;
      r.closest = () => sec;
      radios.push(r);
      return r;
    });
    sec.querySelector = sel => {
      if (sel === 'input:checked') return opciones.find(r => r.checked) || null;
      const m = /^input\[value="([^"]+)"\]$/.exec(sel);
      return m ? opciones.find(r => r.value === m[1]) || null : null;
    };
    sec.querySelectorAll = sel =>
      sel === 'input' ? opciones
        : sel === 'input:checked' ? opciones.filter(r => r.checked) : [];
    ids.set('p' + n, sec);
    ids.set('j' + n, basico('j' + n));
  }
  const form = ids.get('cuestionario');
  form.dispatchChange = target => {
    if (form._h.change) form._h.change({ target });
  };
  form.querySelectorAll = sel => {
    if (sel === 'input:checked') return radios.filter(r => r.checked);
    if (sel.includes('textarea')) return [...ids.values()].filter(e => /^j\d+$/.test(e.id));
    return radios;
  };
  const ctx = {
    document: {
      getElementById: id => ids.get(id) || null,
      querySelector: () => null,
      querySelectorAll: () => [],
    },
    localStorage: {
      _m: storage,
      getItem(k) { return Object.prototype.hasOwnProperty.call(this._m, k) ? this._m[k] : null; },
      setItem(k, v) { this._m[k] = String(v); },
      removeItem(k) { delete this._m[k]; },
    },
    window: { addEventListener() {} },
    console, Math, Date, Set, Object, JSON, Number, String, Boolean, Array,
    fetch: async () => ({ ok: true, status: 200, json: async () => ({}) }),
    setTimeout, clearTimeout,
  };
  ctx.globalThis = ctx;
  vm.createContext(ctx);
  vm.runInContext(bloques[1], ctx);
  return { ctx, ids, radios, storage, form };
}

try {
  const storage = {};
  const { ids, radios, form } = crear(storage);
  const sig = ids.get('siguiente');
  const entrega = ids.get('entrega');
  const progreso = ids.get('progreso-texto');
  const nom = ids.get('estudiante-nombre');
  const ced = ids.get('estudiante-cedula');
  const grp = ids.get('estudiante-grupo');
  const textoLargo = 'Evidence: ejecuté openssl x509 -in cert.pem -noout -text y cotejé emisor validez firma.';

  check(sig.disabled === true, 'Siguiente nace deshabilitado');
  check(ids.get('p2').hidden === true, 'p2 nace oculta');
  check(entrega.hidden === true, 'la entrega nace oculta');
  check(progreso.textContent === 'Pregunta 1 de 10', 'el progreso anuncia la primera');

  // Sin datos del estudiante, ni con respuesta y justificación se avanza.
  ids.get('j1').value = textoLargo;
  ids.get('j1').dispatch('input');
  radios[0].checked = true;
  form.dispatchChange(radios[0]);
  check(sig.disabled === true, 'sin datos no avanza');
  check(radios[0].checked === false, 'sin datos no se marca la respuesta');

  // Con datos pero justificación corta, sigue bloqueado.
  nom.value = 'Ana'; nom.dispatch('input');
  ced.value = '1234567'; ced.dispatch('input');
  grp.value = '2'; grp.dispatch('input');
  ids.get('j1').value = 'corto';
  ids.get('j1').dispatch('input');
  const r1 = radios.find(r => r.name === 'q1' && r.value === 'A');
  r1.checked = true;
  form.dispatchChange(r1);
  check(sig.disabled === true, 'la justificación corta no habilita');

  // Con justificación válida, se habilita.
  ids.get('j1').value = textoLargo;
  ids.get('j1').dispatch('input');
  check(sig.disabled === false, 'respuesta + justificación válidas habilitan');

  sig.dispatch('click');
  check(ids.get('p1').hidden === true, 'la pregunta 1 se oculta al avanzar');
  check(ids.get('p2').hidden === false, 'la pregunta 2 se revela');
  check(progreso.textContent === 'Pregunta 2 de 10', 'el progreso avanza a 2');
  check(sig.disabled === true, 'la pregunta 2 empieza sin respuesta');
  check(entrega.hidden === true, 'la entrega sigue oculta');
  check(radios.find(r => r.name === 'q1').disabled === true, 'la pregunta 1 queda fijada');
  const guardado = JSON.parse(Object.values(storage)[0]);
  check(guardado.actual === 2, 'el borrador guarda la pregunta actual');

  // Hasta la última: solo en la 10 aparece la entrega y se habilita Enviar.
  for (let n = 2; n <= 10; n++) {
    ids.get('j' + n).value = textoLargo;
    ids.get('j' + n).dispatch('input');
    const r = radios.find(x => x.name === 'q' + n && x.value === 'A');
    r.checked = true;
    form.dispatchChange(r);
    if (n < 10) {
      check(sig.disabled === false, 'la pregunta ' + n + ' habilita Siguiente');
      sig.dispatch('click');
    }
  }
  check(ids.get('p10').hidden === false, 'la pregunta 10 queda visible');
  check(sig.hidden === true, 'Siguiente desaparece en la última');
  check(entrega.hidden === false, 'la entrega aparece en la última');
  check(ids.get('enviar').disabled === false, 'Enviar se habilita al final');

  // Reabrir con el borrador de la pregunta 2: retoma ahí, no en la 1.
  const storage2 = {};
  storage2[Object.keys(storage)[0]] = JSON.stringify(guardado);
  const segunda = crear(storage2);
  check(segunda.ids.get('p2').hidden === false, 'el borrador restaura la pregunta 2');
  check(segunda.ids.get('p1').hidden === true, 'la pregunta 1 no se muestra al restaurar');
  check(segunda.ids.get('progreso-texto').textContent === 'Pregunta 2 de 10',
    'el progreso se restaura');

  // Un borrador de la versión clásica (v1) se descarta.
  const storage3 = {};
  storage3[Object.keys(storage)[0]] = JSON.stringify({ ...guardado, v: 1 });
  const tercera = crear(storage3);
  check(tercera.ids.get('p1').hidden === false, 'el borrador v1 se descarta');

  console.log(JSON.stringify({ status: 'ok', comprobaciones }));
} catch (error) {
  console.error(String(error && error.message || error));
  process.exit(1);
}
