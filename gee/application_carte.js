/**
 * SNSF-CFCL — Application Earth Engine : couverture, pertes et gains Hansen avec contours des CFCL
 * Langage : JavaScript (Code Editor de Google Earth Engine)
 * Jeu de données : UMD/hansen/global_forest_change_2025_v1_13 (treecover2000, lossyear 1-25 = 2001-2025, gain 2000-2012)
 * Rôle : affichage seulement. Le calcul des surfaces par CFCL est dans cfcl_couverture_forestiere.js.
 * Usage : publier le script comme application (Apps > New App) ; l'URL est ensuite indiquée dans data/config.json du site.
 * Prérequis : la table cfcl_gee_planaire doit être partagée en lecture publique (Assets > Share > « Anyone can read »),
 *   sinon l'application s'affiche sans les contours pour les visiteurs.
 */
var ASSET_CFCL = 'projects/samuel-500506/assets/cfcl_gee_planaire';
var GFC = ee.Image('UMD/hansen/global_forest_change_2025_v1_13');
var cfcl = ee.FeatureCollection(ASSET_CFCL);
// Une catégorie absente de cette liste ne serait pas dessinée : la liste reprend toutes celles de update_cfcl.py
var COUL = {'Attribuée, PSG approuvé': '1f5e3b', 'Attribuée, sans PSG approuvé': 'd97706',
            'Attribuée, PSG inconnu': '475569', 'En cours (IFC)': '2563eb', 'Autre statut': '6b7280'};

var carte = ui.Map(); carte.setCenter(23.7, -2.9, 6); carte.setOptions('SATELLITE');
carte.setControlVisibility({ layerList: true, mapTypeControl: false });

function couches(seuil, an0, an1) {
  carte.layers().reset();
  var couvert = GFC.select('treecover2000');
  carte.addLayer(couvert.gte(seuil).selfMask(), { palette: ['2f7d52'], opacity: 0.55 }, 'Forêt 2000 (couvert ≥ ' + seuil + ' %)');
  var perte = GFC.select('lossyear');
  var p = perte.updateMask(couvert.gte(seuil).and(perte.gte(an0 - 2000)).and(perte.lte(an1 - 2000)));
  carte.addLayer(p, { min: 1, max: 25, palette: ['ffffb2', 'fecc5c', 'fd8d3c', 'f03b20', 'bd0026'] }, 'Pertes ' + an0 + '–' + an1);
  carte.addLayer(GFC.select('gain').selfMask(), { palette: ['2563eb'] }, 'Gain 2000–2012', false);
  Object.keys(COUL).forEach(function (cat) {
    var sub = cfcl.filter(ee.Filter.eq('categorie', cat));
    carte.addLayer(sub.style({ color: COUL[cat], fillColor: COUL[cat] + '22', width: 2 }), {}, 'CFCL : ' + cat);
  });
}

var titre = ui.Label('SNSF-CFCL · Couverture forestière, pertes et gains', { fontWeight: 'bold', fontSize: '15px' });
var note = ui.Label('Hansen GFC v1.13. Perte = perturbation du couvert, pas nécessairement déforestation. Gain : 2000–2012 seulement.', { fontSize: '11px', color: '555555' });
var echelle = ui.Label('Zoomez pour lire les pertes : à l’échelle du pays, elles paraissent beaucoup plus étendues qu’elles ne le sont.', { fontSize: '11px', color: 'b45309' });
var selSeuil = ui.Select({ items: ['10', '30', '50'], value: '30', onChange: maj });
var sl0 = ui.Slider({ min: 2001, max: 2025, value: 2001, step: 1, style: { stretch: 'horizontal' }, onChange: maj });
var sl1 = ui.Slider({ min: 2001, max: 2025, value: 2025, step: 1, style: { stretch: 'horizontal' }, onChange: maj });
function maj() {
  var a0 = Math.min(sl0.getValue(), sl1.getValue()), a1 = Math.max(sl0.getValue(), sl1.getValue());
  couches(Number(selSeuil.getValue()), a0, a1);
}
var legende = ui.Label('Pertes : jaune = 2001 → rouge foncé = 2025', { fontSize: '11px' });
var panneau = ui.Panel([titre, note, echelle, ui.Label('Seuil de couvert arboré 2000 (%)'), selSeuil,
  ui.Label('Pertes : de l’année'), sl0, ui.Label('à l’année'), sl1, legende],
  ui.Panel.Layout.flow('vertical'), { width: '330px', position: 'top-left' });
ui.root.clear(); ui.root.add(carte); carte.add(panneau);
maj();
