// Prueba del handler HTTP sin red: se sustituye `globalThis.fetch` por un
// doble que simula la API de GitHub (404 al leer, 201 al escribir). Es la
// única forma de ejercitar la respuesta 200 real sin tocar el repo privado ni
// quemar el intento de un alumno.

import test from "node:test";
import assert from "node:assert/strict";

import worker from "../src/index.js";

const CLAVE = { 1: "A", 2: "B", 3: "C", 4: "D", 5: "E", 6: "A", 7: "B", 8: "C", 9: "D", 10: "E" };
const JUSTIFICACION =
  "Esta justificación tiene más de cuarenta caracteres para pasar el mínimo.";

function entorno(extra = {}) {
  return {
    CLAVE_JSON: JSON.stringify(CLAVE),
    CUESTIONARIO_ID: "rol_rojo_cuestionario",
    GRUPOS: "4",
    ORIGENES: "https://example.test",
    CEDULAS: "12345678",
    ITEMS_JUSTIFICACION: "1,2,3,4,5,6,7,8,9,10",
    MIN_JUSTIFICACION: "40",
    REPO_RESULTADOS: "owner/resultados",
    GITHUB_TOKEN: "token-de-prueba",
    VENTANA_INICIO: "2026-01-01T00:00:00Z",
    VENTANA_FIN: "2099-01-01T00:00:00Z",
    ...extra,
  };
}

function cuerpo(respuestas, extra = {}) {
  const justificaciones = {};
  for (let n = 1; n <= 10; n += 1) justificaciones[String(n)] = JUSTIFICACION;
  return {
    cuestionario: "rol_rojo_cuestionario",
    nombre: "Ana María Pérez",
    cedula: "12345678",
    grupo: 1,
    respuestas,
    justificaciones,
    duracion_s: 900,
    pegas: 0,
    ...extra,
  };
}

function peticion(datos) {
  return new Request("https://worker.test/", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Origin: "https://example.test",
    },
    body: JSON.stringify(datos),
  });
}

async function conFetchSimulado(accion) {
  const original = globalThis.fetch;
  const llamadas = [];
  globalThis.fetch = async (url, opciones = {}) => {
    llamadas.push({ url: String(url), metodo: opciones.method || "GET" });
    if ((opciones.method || "GET") === "GET") {
      return new Response("{}", { status: 404 });
    }
    return new Response("{}", { status: 201 });
  };
  try {
    return { resultado: await accion(), llamadas };
  } finally {
    globalThis.fetch = original;
  }
}

test("POST aceptado: devuelve la calificación preliminar y no la clave", async () => {
  const respuestas = { ...CLAVE, 3: "A", 7: "A", 9: "A" };
  const { resultado } = await conFetchSimulado(() =>
    worker.fetch(peticion(cuerpo(respuestas)), entorno())
  );
  assert.equal(resultado.status, 200);
  const datos = await resultado.json();
  assert.deepEqual(datos, {
    recibido: true,
    aciertos: 7,
    total: 10,
    nota: 7,
  });
  const texto = JSON.stringify(datos);
  assert.ok(!texto.includes("clave"), "la respuesta no debe nombrar la clave");
  assert.ok(!texto.includes("respuestas"), "la respuesta no debe traer el detalle");
  assert.equal(
    resultado.headers.get("Access-Control-Allow-Origin"),
    "https://example.test"
  );
});

test("POST de una cédula no inscrita: 403 y no escribe en GitHub", async () => {
  const { resultado, llamadas } = await conFetchSimulado(() =>
    worker.fetch(peticion(cuerpo(CLAVE, { cedula: "99999999" })), entorno())
  );
  assert.equal(resultado.status, 403);
  assert.equal(llamadas.length, 0, "no debe tocar la API de GitHub");
});

test("POST fuera de la ventana: 403 sin leer la clave ni escribir", async () => {
  const cerrado = entorno({
    VENTANA_INICIO: "2026-01-01T00:00:00Z",
    VENTANA_FIN: "2026-01-02T00:00:00Z",
  });
  const { resultado, llamadas } = await conFetchSimulado(() =>
    worker.fetch(peticion(cuerpo(CLAVE)), cerrado)
  );
  assert.equal(resultado.status, 403);
  const datos = await resultado.json();
  assert.equal(datos.error, "fuera de la ventana del examen");
  assert.equal(llamadas.length, 0);
});

test("POST con justificación corta: 400 y no escribe", async () => {
  const datos = cuerpo(CLAVE);
  datos.justificaciones["5"] = "corta";
  const { resultado, llamadas } = await conFetchSimulado(() =>
    worker.fetch(peticion(datos), entorno())
  );
  assert.equal(resultado.status, 400);
  assert.equal(llamadas.length, 0);
});
