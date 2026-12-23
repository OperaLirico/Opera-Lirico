// The printed plate always shows all anchors, even when a cue is selected.
const sheet = document.querySelector('main');
const cues = sheet.querySelectorAll('[data-cue]');
function select(cue) {
  sheet.classList.toggle('focused', !!cue);
  for (const button of cues) button.setAttribute('aria-pressed', String(button.dataset.cue === cue));
  for (const mark of sheet.querySelectorAll('[data-mark]')) {
    mark.classList.toggle('selected', mark.dataset.mark === cue);
  }
  align();
}
// Keep printed layout and plain HTML usable. On phones pan the magnified
// staff to the selected measure instead of enlarging the whole page.
const zoom = document.querySelector('#magnify');
const strips = [];
for (const staff of sheet.querySelectorAll('.system > .staff')) {
  const box = document.createElement('div');
  box.className = 'strip';
  staff.replaceWith(box);
  box.append(staff);
  strips.push(box);
}
function align() {
  for (const box of strips) {
    const mark = box.querySelector('.selected');
    box.scrollLeft = mark ? mark.offsetLeft - (box.clientWidth - mark.offsetWidth) / 2 : 0;
  }
}
zoom.hidden = false;
zoom.addEventListener('click', () => {
  const active = sheet.classList.toggle('magnified');
  zoom.setAttribute('aria-pressed',String(active));
  zoom.textContent = active ? '还原谱面' : '放大谱面';
  align();
});
select('');
for (const button of cues) {
  button.addEventListener('click', () => select(button.getAttribute('aria-pressed') === 'true' ? '' : button.dataset.cue));
}
