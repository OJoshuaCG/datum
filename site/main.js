// Comportamiento del sitio: menú móvil, ampliar captura, copiar código y revelado al hacer scroll.
// Sin dependencias ni build: el sitio se publica tal cual desde `site/`.
(function () {
  var REVEAL_THRESHOLD = 0.12;
  var COPY_FEEDBACK_MS = 1600;

  // i18n.js expone el traductor; si no cargó, los textos quedan en español.
  function translated(text) {
    return typeof window.datumTranslate === 'function' ? window.datumTranslate(text) : text;
  }

  // Menú de las áreas en pantallas angostas: un disclosure con Escape para cerrar.
  function setupMobileMenu() {
    var toggle = document.getElementById('menu-toggle');
    var menu = document.getElementById('mobile-nav');
    if (!toggle || !menu) return;

    function setOpen(isOpen) {
      menu.hidden = !isOpen;
      toggle.setAttribute('aria-expanded', String(isOpen));
    }

    toggle.addEventListener('click', function () {
      setOpen(menu.hidden);
    });
    document.addEventListener('keydown', function (event) {
      if (event.key !== 'Escape' || menu.hidden) return;
      setOpen(false);
      toggle.focus();
    });
    menu.addEventListener('click', function (event) {
      if (event.target.closest('a')) setOpen(false);
    });
  }

  function setupLightbox() {
    var dialog = document.getElementById('lightbox');
    if (!dialog || typeof dialog.showModal !== 'function') return;

    var dialogImage = dialog.querySelector('img');
    document.getElementById('lightbox-close').addEventListener('click', function () {
      dialog.close();
    });
    // Clic en el fondo (fuera de la imagen) cierra, como se espera de una galería.
    dialog.addEventListener('click', function (event) {
      if (event.target === dialog) dialog.close();
    });

    document.querySelectorAll('[data-zoomable]').forEach(function (zoomable) {
      function openLightbox() {
        dialogImage.src = zoomable.currentSrc || zoomable.src;
        dialogImage.alt = zoomable.alt;
        dialog.showModal();
      }
      zoomable.tabIndex = 0;
      zoomable.setAttribute('role', 'button');
      zoomable.addEventListener('click', openLightbox);
      zoomable.addEventListener('keydown', function (event) {
        if (event.key !== 'Enter' && event.key !== ' ') return;
        event.preventDefault();
        openLightbox();
      });
    });
  }

  function setupCopyButtons() {
    document.querySelectorAll('[data-copy-target]').forEach(function (button) {
      var label = button.querySelector('[data-copy-label]');
      button.addEventListener('click', function () {
        var source = document.getElementById(button.getAttribute('data-copy-target'));
        var originalLabel = label.textContent;
        navigator.clipboard
          .writeText(source.innerText.trim())
          .then(function () {
            label.textContent = translated('Copiado');
          })
          .catch(function () {
            label.textContent = translated('No se pudo copiar');
          })
          .then(function () {
            setTimeout(function () {
              label.textContent = originalLabel;
            }, COPY_FEEDBACK_MS);
          });
      });
    });
  }

  function setupReveal() {
    var revealables = document.querySelectorAll('.reveal');
    var prefersReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (prefersReducedMotion || !('IntersectionObserver' in window)) {
      revealables.forEach(function (element) {
        element.classList.add('is-visible');
      });
      return;
    }

    var observer = new IntersectionObserver(
      function (entries) {
        entries.forEach(function (entry) {
          if (!entry.isIntersecting) return;
          entry.target.classList.add('is-visible');
          observer.unobserve(entry.target);
        });
      },
      { threshold: REVEAL_THRESHOLD }
    );
    revealables.forEach(function (element) {
      observer.observe(element);
    });
  }

  setupMobileMenu();
  setupLightbox();
  setupCopyButtons();
  setupReveal();
})();
