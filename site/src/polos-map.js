// Cartografia local; os valores são os mesmos agregados municipais do artigo.
export async function initPolosMap() {
  const container = document.getElementById('polos-map');
  const status = document.getElementById('polos-map-status');
  const select = document.getElementById('polos-city');
  const actions = ['polos-fit', 'polos-serra', 'polos-brasil'].map(id => document.getElementById(id));
  select.disabled = true;
  actions.forEach(button => {button.disabled = true;});
  try {
    if (!globalThis.maplibregl) throw new Error('MapLibre indisponível');
    const read = async path => {
      const response = await fetch(new URL(path, import.meta.url));
      if (!response.ok) throw new Error(`Cartografia indisponível: ${response.status}`);
      return response.json();
    };
    const [boundaries, selected] = await Promise.all([
      read('../public/data/municipios-br.geojson'),
      read('../public/data/analise-economica/polos-mapa.geojson'),
    ]);
    const points = {type:'FeatureCollection', features:selected.features.map(feature => ({
      type:'Feature', geometry:{type:'Point', coordinates:feature.properties.posicao_aproximada}, properties:feature.properties,
    }))};
    const map = new maplibregl.Map({
      container, center:[-47,-25], zoom:4.5, minZoom:2, maxZoom:12,
      attributionControl:false, scrollZoom:false,
      style:{version:8, sources:{
        brasil:{type:'geojson', data:boundaries},
        polos:{type:'geojson', data:selected},
        pontos:{type:'geojson', data:points},
      }, layers:[
        {id:'fundo', type:'background', paint:{'background-color':'#f4f1f4'}},
        {id:'brasil-area', type:'fill', source:'brasil', paint:{'fill-color':'#e5e3e5','fill-opacity':1}},
        {id:'brasil-limites', type:'line', source:'brasil', paint:{'line-color':'#ccc7cd','line-width':.45}},
        {id:'polos-area', type:'fill', source:'polos', paint:{'fill-color':'#722b49','fill-opacity':.3}},
        {id:'polos-limites', type:'line', source:'polos', paint:{'line-color':'#722b49','line-width':1.4}},
        {id:'polos-selecao', type:'line', source:'polos', filter:['==',['get','codigo_ibge'],''], paint:{'line-color':'#42172a','line-width':3}},
        {id:'polos-pontos', type:'circle', source:'pontos', paint:{'circle-color':'#722b49','circle-radius':6,'circle-stroke-color':'#ffffff','circle-stroke-width':1.8}},
      ]},
    });
    map.addControl(new maplibregl.NavigationControl({showCompass:false}), 'top-right');
    map.addControl(new maplibregl.ScaleControl({unit:'metric'}));
    map.addControl(new maplibregl.AttributionControl({compact:false, customAttribution:'Malha municipal: IBGE · Vinícolas: MAPA, Anuário 2026'}));
    const allBounds = new maplibregl.LngLatBounds();
    const serraBounds = new maplibregl.LngLatBounds();
    selected.features.forEach(feature => {
      allBounds.extend(feature.properties.posicao_aproximada);
      if (feature.properties.uf === 'RS') serraBounds.extend(feature.properties.posicao_aproximada);
      const option = document.createElement('option');
      option.value = feature.properties.codigo_ibge;
      option.textContent = `${feature.properties.municipio} · ${feature.properties.uf}`;
      select.append(option);
    });
    const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
    const fit = bounds => map.fitBounds(bounds, {padding:55, maxZoom:10, duration:reduced ? 0 : 600});
    let popup;
    const show = (code, fly=true) => {
      popup?.remove();
      select.value = code;
      map.setFilter('polos-selecao', ['==',['get','codigo_ibge'],code]);
      if (!code) {fit(allBounds); status.textContent='14 municípios selecionados em RS, SC, SP e ES.'; return;}
      const feature = selected.features.find(f => f.properties.codigo_ibge === code);
      const p = feature.properties;
      const box = document.createElement('div');
      const title = document.createElement('strong');
      title.textContent = `${p.municipio} · ${p.uf}`;
      const count = document.createElement('p');
      count.textContent = `${p.n_anuario.toLocaleString('pt-BR')} vinícolas registradas · Anuário 2026 (referência 2025)`;
      box.append(title,count);
      popup = new maplibregl.Popup({maxWidth:'290px',focusAfterOpen:false}).setLngLat(p.posicao_aproximada).setDOMContent(box).addTo(map);
      status.textContent = `${title.textContent}: ${count.textContent}.`;
      if (fly) map.flyTo({center:p.posicao_aproximada,zoom:9,duration:reduced ? 0 : 600});
    };
    map.on('load', () => {
      fit(allBounds);
      select.disabled = false;
      actions.forEach(button => {button.disabled=false;});
      container.dataset.ready = 'true';
      status.textContent='14 municípios selecionados em RS, SC, SP e ES. Amplie o mapa ou escolha um município na lista.';
    });
    map.on('click','polos-pontos', e => show(e.features[0].properties.codigo_ibge,false));
    map.on('click','polos-area', e => show(e.features[0].properties.codigo_ibge,false));
    for (const layer of ['polos-pontos','polos-area']) {
      map.on('mouseenter',layer,() => {map.getCanvas().style.cursor='pointer';});
      map.on('mouseleave',layer,() => {map.getCanvas().style.cursor='';});
    }
    select.addEventListener('change', () => show(select.value));
    document.getElementById('polos-fit').addEventListener('click', () => show(''));
    document.getElementById('polos-serra').addEventListener('click', () => {popup?.remove(); fit(serraBounds);});
    document.getElementById('polos-brasil').addEventListener('click', () => {popup?.remove(); fit([[-74,-34],[-34,6]]);});
  } catch (error) {
    container.textContent='Mapa indisponível neste navegador. Consulte os municípios na tabela abaixo.';
    status.textContent='A tabela preserva todos os municípios e seus valores.';
    console.warn('Não foi possível abrir o mapa dos polos.', error);
  }
}
