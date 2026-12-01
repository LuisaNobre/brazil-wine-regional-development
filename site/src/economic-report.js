// Mantém o recorte territorial ao retornar às consultas. O relatório é nacional.
import {parseTerritory, territoryQuery} from './state/territory.mjs';
const territory = parseTerritory(new URLSearchParams(location.search));
for (const link of document.querySelectorAll('.page-nav a:not([aria-current])')) {
  const url = new URL(link.href);
  territoryQuery(url.searchParams, territory);
  link.href = `${url.pathname}${url.search}${url.hash}`;
}

const mapContainer = document.getElementById('polos-map');
if (mapContainer) {
  const load = () => import('./polos-map.js').then(module => module.initPolosMap());
  if ('IntersectionObserver' in window) {
    const observer = new IntersectionObserver(entries => {
      if (entries.some(entry => entry.isIntersecting)) {observer.disconnect(); load();}
    }, {rootMargin:'250px'});
    observer.observe(mapContainer);
  } else load();
}
