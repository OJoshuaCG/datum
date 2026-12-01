// Cambio de idioma español <-> inglés. El HTML está en español (idioma base, también sin
// JavaScript). Cada página carga antes su diccionario (`i18n/<página>.js`, generado por
// site_src/build.py) en `window.DATUM_EN`, indexado por el texto en español normalizado.
//
// Se traduce por ELEMENTO (`data-i18n`, reemplazando su contenido) y por atributo
// (`data-i18n-attrs="alt,aria-label"`), no nodo de texto por nodo: así un párrafo con <code>
// o <strong> adentro se traduce entero y conserva su marcado.
(function () {
  var STORAGE_KEY = 'datum-lang';
  var EN = window.DATUM_EN || {};
  var originalHtml = new WeakMap();
  var originalAttrs = new WeakMap();
  var current = 'es';

  function norm(value) {
    return value.replace(/\s+/g, ' ').trim();
  }

  function translate(spanish, lang) {
    if (lang === 'es') return spanish;
    var key = norm(spanish);
    return Object.prototype.hasOwnProperty.call(EN, key) ? EN[key] : spanish;
  }

  // Para los textos que main.js pone en tiempo de ejecución (p. ej. «Copiado»).
  window.datumTranslate = function (text) {
    return translate(text, current);
  };

  function apply(lang) {
    current = lang;
    document.documentElement.setAttribute('lang', lang);

    document.querySelectorAll('[data-i18n]').forEach(function (element) {
      if (!originalHtml.has(element)) originalHtml.set(element, element.innerHTML);
      element.innerHTML = translate(originalHtml.get(element), lang);
    });

    document.querySelectorAll('[data-i18n-attrs]').forEach(function (element) {
      var saved = originalAttrs.get(element) || {};
      element
        .getAttribute('data-i18n-attrs')
        .split(',')
        .forEach(function (attr) {
          if (!element.hasAttribute(attr)) return;
          if (!(attr in saved)) saved[attr] = element.getAttribute(attr);
          element.setAttribute(attr, translate(saved[attr], lang));
        });
      originalAttrs.set(element, saved);
    });

    // El botón muestra el idioma al que se cambiaría.
    var label = document.getElementById('lang-label');
    if (label) label.textContent = lang === 'es' ? 'EN' : 'ES';
  }

  function initial() {
    try {
      var saved = localStorage.getItem(STORAGE_KEY);
      if (saved === 'es' || saved === 'en') return saved;
    } catch (e) {
      // Almacenamiento bloqueado: se usa el idioma del navegador.
    }
    return /^en/i.test(navigator.language || '') ? 'en' : 'es';
  }

  var button = document.getElementById('lang-toggle');
  if (button) {
    button.addEventListener('click', function () {
      var next = current === 'es' ? 'en' : 'es';
      apply(next);
      try {
        localStorage.setItem(STORAGE_KEY, next);
      } catch (e) {
        // Sin almacenamiento, el cambio vale solo para esta visita.
      }
    });
  }

  var startLang = initial();
  if (startLang !== 'es') apply(startLang);
})();
