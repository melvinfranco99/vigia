const systemTheme = window.matchMedia('(prefers-color-scheme: dark)');
let preference;
try {
  preference = localStorage.getItem('vigia-theme');
} catch {}

function applyTheme() {
  const dark = preference ? preference === 'dark' : systemTheme.matches;
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
  document.getElementById('theme')?.setAttribute('aria-pressed', String(dark));
}
applyTheme();
systemTheme.addEventListener('change', applyTheme);

document.addEventListener('DOMContentLoaded', () => {
  applyTheme();
  document.getElementById('theme').addEventListener('click', () => {
    preference = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
    applyTheme();
    try {
      localStorage.setItem('vigia-theme', preference);
    } catch {}
  });

  for (const button of document.querySelectorAll('.command button')) {
    const code = button.previousElementSibling;
    button.setAttribute('aria-live', 'polite');
    let timer;
    button.addEventListener('click', async () => {
      clearTimeout(timer);
      try {
        await navigator.clipboard.writeText(code.textContent);
        button.textContent = 'Copiado';
      } catch {
        const range = document.createRange();
        range.selectNodeContents(code);
        const selection = window.getSelection();
        selection.removeAllRanges();
        selection.addRange(range);
        button.textContent = 'Copia el texto seleccionado';
      }
      timer = setTimeout(() => { button.textContent = 'Copiar'; }, 3000);
    });
  }
});
