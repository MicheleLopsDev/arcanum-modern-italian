const nav = document.querySelector('nav');
const toggle = document.querySelector('.toggle');
const strip = document.querySelector('.strip');
const shots = [...strip.querySelectorAll('a')];
const viewer = document.querySelector('#screenshots');
const photo = viewer.querySelector('img');
const caption = viewer.querySelector('span');
const calm = matchMedia('(prefers-reduced-motion: reduce)');
let current = 0;

function showMenu(open) {
  nav.classList.toggle('open', open);
  toggle.setAttribute('aria-expanded', String(open));
  toggle.querySelector('use').setAttribute('href', open ? '#cross' : '#menu');
}
toggle.addEventListener('click', () => showMenu(!nav.classList.contains('open')));
nav.addEventListener('click', () => showMenu(false));
document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && nav.classList.contains('open')) {
    showMenu(false);
    toggle.focus();
  }
});
function highlight() {
  if (location.hash === '#languages') document.querySelector('#languages').open = true;
  const active = {'#steam-deck':'#install', '#combat':'#features', '#languages':'#faq'}[location.hash] || location.hash || '#top';
  for (const link of nav.querySelectorAll('a')) {
    if (link.hash === active) link.setAttribute('aria-current', 'location');
    else link.removeAttribute('aria-current');
  }
}
window.addEventListener('hashchange', highlight);
highlight();

function slide(direction) {
  const end = strip.scrollWidth - strip.clientWidth;
  const step = shots[1].offsetLeft - shots[0].offsetLeft;
  const left = strip.scrollLeft;
  let next = left + direction * step;
  if (direction > 0 && left >= end - 2) next = 0;
  if (direction < 0 && left <= 2) next = end;
  strip.scrollTo({left:next, behavior:calm.matches ? 'instant' : 'smooth'});
}
function show(index) {
  current = (index + shots.length) % shots.length;
  const shot = shots[current];
  photo.alt = shot.querySelector('img').alt;
  photo.src = shot.href;
  caption.textContent = shot.textContent + ' · ' + (current + 1) + ' / ' + shots.length;
}
for (const direction of [-1,1]) {
  const selector = direction === -1 ? '.prev' : '.next';
  const button = document.querySelector('.gallery ' + selector);
  button.hidden = false;
  button.addEventListener('click', () => slide(direction));
  viewer.querySelector(selector).addEventListener('click', () => show(current + direction));
}
document.querySelectorAll('.strip a, .combat a').forEach(shot => shot.addEventListener('click', event => {
  if (event.metaKey || event.ctrlKey || event.shiftKey || !viewer.showModal) return;
  event.preventDefault();
  show(shots.findIndex(item => item.href === shot.href));
  viewer.showModal();
}));
viewer.addEventListener('keydown', event => {
  if (event.key === 'ArrowRight') show(current + 1);
  if (event.key === 'ArrowLeft') show(current - 1);
});
viewer.addEventListener('click', event => {
  if (event.target === viewer || event.target.closest('.close')) viewer.close();
});
let start;
photo.addEventListener('touchstart', event => {start = event.touches[0].clientX}, {passive:true});
photo.addEventListener('touchend', event => {
  const dx = event.changedTouches[0].clientX - start;
  if (Math.abs(dx) > 60) show(current + (dx > 0 ? -1 : 1));
});
toggle.hidden = false;
document.documentElement.classList.add('enhanced');

const film = document.querySelector('#film');
document.querySelector('.trailer').addEventListener('click', event => {
  if (event.metaKey || event.ctrlKey || event.shiftKey || !film.showModal) return;
  event.preventDefault();
  const player = document.createElement('iframe');
  player.title = 'Arcanum Renaissance trailer';
  player.allow = 'autoplay; encrypted-media; picture-in-picture; fullscreen';
  player.src = 'https://www.youtube-nocookie.com/embed/O50LVRPCGFI?autoplay=1&rel=0';
  film.querySelector('a').before(player);
  film.showModal();
});
film.addEventListener('click', event => {
  if (event.target === film || event.target.closest('.close')) film.close();
});
film.addEventListener('close', () => film.querySelector('iframe')?.remove());
