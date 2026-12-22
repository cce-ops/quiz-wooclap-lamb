/* quiz.js — lógica de la herramienta Quiz Wooclap (solo profesorado) */
(function () {
  "use strict";

  var $ = function (id) { return document.getElementById(id); };
  var estado = {
    archivos: [],
    textoExtraido: "",
    cuestionario: null,
    nombreArchivo: "",
  };

  var TOKEN = window.sessionToken || "demo";
  var BASE = TOKEN === "demo" ? "/demo" : "/tools";
  function apiUrl(path) {
    return BASE + path + (TOKEN === "demo" ? "" : "?session=" + encodeURIComponent(TOKEN));
  }

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function showMsg(texto, error) {
    var b = $("banner");
    if (!b) return;
    b.textContent = texto;
    b.className = "banner " + (error ? "error" : "ok");
    b.style.display = "block";
  }

  function hideMsg() {
    var b = $("banner");
    if (b) b.style.display = "none";
  }

  // ---------- Subida de archivos ----------
  function leerArchivos(fileList) {
    Array.prototype.forEach.call(fileList || [], function (f) {
      var reader = new FileReader();
      reader.onload = async function () {
        var ext = (f.name.split(".").pop() || "").toLowerCase();
        var arrayBuffer = reader.result;
        var bytes = new Uint8Array(arrayBuffer);
        try {
          var resp = await fetch(apiUrl("/subir"), {
            method: "POST",
            body: (function () {
              var fd = new FormData();
              fd.append("file", new Blob([bytes], { type: f.type || "application/octet-stream" }), f.name);
              return fd;
            })(),
          });
          var d = await resp.json();
          if (!d.ok) {
            showMsg("Error al subir " + f.name + ": " + (d.error || "desconocido"), true);
            return;
          }
          estado.archivos.push({ nombre: f.name, texto: d.texto_previo || "", chars: d.chars || 0 });
          estado.nombreArchivo = f.name;
          renderListaArchivos();
          if (d.texto) {
            estado.textoExtraido += (estado.textoExtraido ? "\n\n" : "") + d.texto;
            $("texto-extraido").value = estado.textoExtraido;
          }
          showMsg("Archivo añadido: " + f.name + " (" + d.chars + " chars)", false);
        } catch (e) {
          showMsg("Error al subir " + f.name + ": " + e.message, true);
        }
      };
      if (["pdf", "docx", "doc"].indexOf(ext) >= 0) {
        reader.readAsArrayBuffer(f);
      } else {
        reader.readAsText(f);
      }
    });
  }

  var input = $("file-input");
  if (input) {
    input.addEventListener("change", function () {
      leerArchivos(input.files);
      input.value = "";
    });
    input.addEventListener("click", function (e) { e.stopPropagation(); });
  }

  var dz = $("dropzone");
  if (dz) {
    dz.addEventListener("click", function (e) {
      if (input && e.target !== input) input.click();
    });
    dz.addEventListener("dragover", function (e) { e.preventDefault(); });
    dz.addEventListener("drop", function (e) {
      e.preventDefault();
      leerArchivos(e.dataTransfer ? e.dataTransfer.files : []);
    });
  }

  function renderListaArchivos() {
    var cont = $("lista-archivos");
    if (!cont) return;
    if (!estado.archivos.length) {
      cont.innerHTML = '<div class="small">No hay archivos subidos.</div>';
      return;
    }
    cont.innerHTML = estado.archivos.map(function (f) {
      return '<div style="padding:6px;border-bottom:1px solid #e5e7eb;display:flex;justify-content:space-between;align-items:center">' +
        '<span style="font-size:13px">📄 ' + esc(f.nombre) + '</span>' +
        '<span class="small" style="color:#6b7280">' + f.chars + ' chars</span>' +
        '</div>';
    }).join("");
  }

  // ---------- Generar con IA ----------
  var btnGenerar = $("btn-generar");
  var btnGenerarTexto = $("btn-generar-texto");
  if (btnGenerar) {
    btnGenerar.addEventListener("click", function () {
      if (!estado.archivos.length && !estado.textoExtraido) {
        showMsg("Sube al menos un documento primero.", true);
        return;
      }
      generarConIA();
    });
  }
  if (btnGenerarTexto) {
    btnGenerarTexto.addEventListener("click", function () {
      if (!estado.textoExtraido) {
        showMsg("No hay texto extraído. Sube un documento primero.", true);
        return;
      }
      generarConIA();
    });
  }

  async function generarConIA() {
    var btn = btnGenerar || btnGenerarTexto;
    if (btn) btn.disabled = true;
    showMsg("Generando preguntas con IA…", false);
    try {
      var numPreguntas = parseInt($("num-preguntas").value, 10) || 5;
      var instrucciones = $("instrucciones") ? $("instrucciones").value : "";
      var resp = await fetch(apiUrl("/generar"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          texto: $("texto-extraido").value || estado.textoExtraido,
          num_preguntas: numPreguntas,
          instrucciones: instrucciones,
        }),
      });
      var d = await resp.json();
      if (!d.ok) {
        showMsg("Error: " + (d.error || "desconocido"), true);
        return;
      }
      estado.cuestionario = d.cuestionario;
      renderCuestionario();
      showMsg("Preguntas generadas: " + (estado.cuestionario.preguntas || []).length, false);
    } catch (e) {
      showMsg("Error: " + e.message, true);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  // ---------- Renderizar cuestionario ----------
  function renderCuestionario() {
    var cont = $("resultado-quiz");
    if (!cont) return;
    if (!estado.cuestionario || !estado.cuestionario.preguntas || !estado.cuestionario.preguntas.length) {
      cont.innerHTML = '<div class="small">No hay preguntas generadas.</div>';
      return;
    }

    var html = '<div class="quiz-card"><h3 style="font-size:15px;margin-top:0">📋 Cuestionario Generado</h3>';
    html += '<div class="campo"><label>Título</label><input type="text" id="edit-titulo" value="' + esc(estado.cuestionario.titulo || "") + '" style="width:100%" /></div>';
    html += '<div class="campo"><label>Asignatura</label><input type="text" id="edit-asignatura" value="' + esc(estado.cuestionario.asignatura || "") + '" style="width:100%" /></div>';

    estado.cuestionario.preguntas.forEach(function (p, idx) {
      html += '<div class="pregunta">';
      html += '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">';
      html += '<strong>Pregunta ' + (idx + 1) + '</strong>';
      html += '<button class="btn btn-sm" style="padding:2px 8px;font-size:11px" onclick="eliminarPregunta(' + idx + ')">🗑️</button>';
      html += '</div>';
      html += '<div class="campo"><label>Enunciado</label><textarea class="edit-enunciado" data-idx="' + idx + '" rows="2">' + esc(p.enunciado || "") + '</textarea></div>';
      html += '<div class="opciones">';
      (p.opciones || []).forEach(function (o, oi) {
        html += '<div class="opcion" style="display:flex;align-items:center;gap:8px;margin:4px 0">';
        html += '<label style="display:flex;align-items:center"><input type="radio" name="correcta-' + idx + '" value="' + esc(o.id) + '" ' + (o.id === p.opcion_correcta ? "checked" : "") + ' style="margin:0" /> ' + esc(o.id.toUpperCase()) + '.</label>';
        html += '<input type="text" class="edit-opcion" data-idx="' + idx + '" data-oi="' + oi + '" value="' + esc(o.texto || "") + '" style="flex:1" />';
        html += '</div>';
      });
      html += '<div class="campo"><label>Justificación</label><textarea class="edit-justificacion" data-idx="' + idx + '" rows="2">' + esc(p.justificacion || "") + '</textarea></div>';
      html += '</div>';
    });

    html += '<div class="btn-group" style="margin-top:12px">';
    html += '<button class="btn pri" id="btn-exportar-final">📥 Exportar a Wooclap (.xlsx)</button>';
    html += '</div>';
    html += '</div>';
    cont.innerHTML = html;

    // Reasignar eventos de los inputs dinámicos
    var inputsEnunciado = cont.querySelectorAll(".edit-enunciado");
    inputsEnunciado.forEach(function (inp) {
      inp.addEventListener("input", function () {
        var idx = parseInt(inp.dataset.idx, 10);
        if (estado.cuestionario.preguntas[idx]) estado.cuestionario.preguntas[idx].enunciado = inp.value;
      });
    });

    var inputsOpcion = cont.querySelectorAll(".edit-opcion");
    inputsOpcion.forEach(function (inp) {
      inp.addEventListener("input", function () {
        var idx = parseInt(inp.dataset.idx, 10);
        var oi = parseInt(inp.dataset.oi, 10);
        if (estado.cuestionario.preguntas[idx] && estado.cuestionario.preguntas[idx].opciones[oi]) {
          estado.cuestionario.preguntas[idx].opciones[oi].texto = inp.value;
        }
      });
    });

    var inputsJust = cont.querySelectorAll(".edit-justificacion");
    inputsJust.forEach(function (inp) {
      inp.addEventListener("input", function () {
        var idx = parseInt(inp.dataset.idx, 10);
        if (estado.cuestionario.preguntas[idx]) estado.cuestionario.preguntas[idx].justificacion = inp.value;
      });
    });

    var radios = cont.querySelectorAll('input[type="radio"]');
    radios.forEach(function (r) {
      r.addEventListener("change", function () {
        var idx = parseInt(r.name.split("-")[1], 10);
        if (estado.cuestionario.preguntas[idx]) estado.cuestionario.preguntas[idx].opcion_correcta = r.value;
      });
    });

    var btnExportarFinal = $("btn-exportar-final");
    if (btnExportarFinal) {
      btnExportarFinal.addEventListener("click", function () {
        exportarExcel();
      });
    }
  }

  window.eliminarPregunta = function (idx) {
    if (!confirm("¿Eliminar esta pregunta?")) return;
    estado.cuestionario.preguntas.splice(idx, 1);
    renderCuestionario();
  };

  // ---------- Exportar a Excel ----------
  function exportarExcel() {
    if (!estado.cuestionario || !estado.cuestionario.preguntas || !estado.cuestionario.preguntas.length) {
      showMsg("No hay cuestionario para exportar.", true);
      return;
    }
    fetch(apiUrl("/exportar"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ cuestionario: estado.cuestionario }),
    })
      .then(function (r) {
        if (!r.ok) return r.json().then(function (d) { throw new Error(d.error || "Error al exportar"); });
        return r.blob();
      })
      .then(function (blob) {
        var url = URL.createObjectURL(blob);
        var a = document.createElement("a");
        a.href = url;
        a.download = (estado.nombreArchivo || "cuestionario").replace(/\.[^/.]+$/, "") + "-cuestionario.xlsx";
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(url);
        showMsg("Archivo Excel descargado.", false);
      })
      .catch(function (e) {
        showMsg("Error al exportar: " + e.message, true);
      });
  }

  var btnExportar = $("btn-exportar");
  if (btnExportar) {
    btnExportar.addEventListener("click", function () {
      exportarExcel();
    });
  }
})();
