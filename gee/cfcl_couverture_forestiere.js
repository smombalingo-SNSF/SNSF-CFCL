/**
 * SNSF-CFCL — Couverture forestière, pertes annuelles et gains par CFCL
 * Langage : JavaScript (Code Editor de Google Earth Engine)
 *
 * Jeu de données : Hansen Global Forest Change v1.13 (2000-2025)
 *   UMD/hansen/global_forest_change_2025_v1_13
 *   Bandes utilisées : treecover2000 (% de couvert arboré en 2000, 0-100),
 *   lossyear (0 = pas de perte ; 1-25 = perte détectée en 2001-2025),
 *   gain (1 = gain de couvert forestier sur 2000-2012 uniquement).
 *   Résolution native : environ 27,83 m (EPSG:4326). Aucun facteur d'échelle à appliquer.
 *
 * Entrée : table CFCL importée dans Earth Engine à partir de data/cfcl_gee.csv
 *   (colonnes attendues : id, nom, province, territoire, annee_attribution, categorie,
 *    psg_approuve, superficie_ha ; géométries en WGS 84, EPSG:4326).
 *   IMPORTANT : importer la table en interprétation PLANAIRE des arêtes (option avancée de l'import).
 *   Avec l'interprétation géodésique, 13 géométries de GeoCFCL sont lues comme le plan entier
 *   (coordonnées ±Infinity), ce qui fait échouer la réduction
 *   (« Unable to transform geometry into projection EPSG:4326 »). Cause probable : géométries invalides
 *   (anneaux qui se croisent, trous qui touchent le contour, fragments minuscules) ; non confirmée.
 * Sortie : trois CSV dans Google Drive (seuils 30, 10 et 50 %), une ligne par CFCL, sans géométrie,
 *   à déposer dans le dossier data/ du site.
 *
 * Version du 26/12/2026 : script d'origine complété. La méthode de calcul est inchangée. Ajouts :
 *   - colonnes seuil_couvert et surface_pixels_ha, présentes dans les fichiers publiés mais absentes du script retrouvé ;
 *   - colonne date_calcul, affichée par le site ;
 *   - les trois seuils en une seule exécution, avec les noms de fichiers attendus par le site ;
 *   - contrôle (section 7) comparant le calcul aux valeurs publiées.
 *
 * Hypothèses et limites (à citer dans toute publication) :
 *  - « Forêt » = pixel dont le couvert arboré 2000 est >= au seuil (%). Le seuil est un choix
 *    méthodologique : tester la sensibilité (par ex. 10, 30, 50).
 *  - « Perte » = perturbation avec remplacement du peuplement (inclut feux, exploitation, agriculture,
 *    plantations) ; ce n'est pas synonyme de déforestation.
 *  - Le gain n'est disponible que pour 2000-2012 : il ne permet pas de suivi de la repousse après 2012.
 *  - Les notes de la version 1.13 indiquent que la méthode a été modifiée par rapport à la v1.0 :
 *    la série 2001-2025 n'est pas strictement homogène (une v2.0 est annoncée sans date).
 *  - Les polygones qui se chevauchent sont comptés séparément pour chaque CFCL.
 *  - Les CFCL dont la géométrie est un point n'ont pas d'emprise : elles sont exclues des statistiques.
 *  - La colonne superficie_geom_ha permet de comparer la surface du polygone avec la superficie déclarée.
 */

// ===================== 1. PARAMÈTRES =====================
var ASSET_CFCL = 'projects/samuel-500506/assets/cfcl_gee_planaire'; // À MODIFIER : table importée en mode planaire
var GFC_ID = 'UMD/hansen/global_forest_change_2025_v1_13';
var SEUILS = [30, 10, 50];   // % de couvert arboré en 2000 pour définir la forêt ; 30 = référence, 10 et 50 = sensibilité
var ANNEE_BASE = 2000;       // lossyear = 1 correspond à 2001
var DERNIERE_ANNEE = 2025;   // dernière année de perte disponible dans v1.13
var NOMS = {30: 'cfcl_hansen', 10: 'cfcl_hansen_seuil10', 50: 'cfcl_hansen_seuil50'}; // noms lus par le site
// CFCL qui faisaient échouer la réduction avec l'import géodésique : testées séparément avant l'export
var IDS_A_TESTER = [67, 68, 86, 134, 156, 170, 208, 256, 272, 295, 340, 349, 377];

// ===================== 2. DONNÉES =====================
var gfc = ee.Image(GFC_ID);
var toutes = ee.FeatureCollection(ASSET_CFCL).map(function (f) {
  return f.set('type_geometrie', f.geometry().type());
});
var points = toutes.filter(ee.Filter.stringContains('type_geometrie', 'Point'));
var cfcl = toutes.filter(ee.Filter.stringContains('type_geometrie', 'Point').not());   // polygones uniquement

// Contrôles de lecture (messages dans la console, à droite)
toutes.size().evaluate(function (n, err) {
  if (err) { print('Erreur de lecture de la table CFCL :', err); return; }
  print('Entités dans la table :', n);
});
cfcl.size().evaluate(function (n) { print('dont CFCL à polygone (calculées) :', n); });
points.size().evaluate(function (n) { print('dont CFCL réduites à un point (exclues des statistiques) :', n); });
print('Première entité (vérifier les noms de propriétés) :', cfcl.first());

// ===================== 3. MASQUES ET SURFACES =====================
var couvert = gfc.select('treecover2000').unmask(0);
var perteAnnee = gfc.select('lossyear').unmask(0);
var gain = gfc.select('gain').unmask(0);
function foret(seuil) { return couvert.gte(seuil); } // 1 = forêt en 2000, 0 sinon
var ha = ee.Image.pixelArea().divide(10000);        // surface réelle de chaque pixel, en hectares

// ===================== 4. PILE DE BANDES (hectares par pixel) =====================
function pile(seuil) {
  var foret2000 = foret(seuil);
  // surface_pixels_ha : somme de tous les pixels du polygone, forêt ou non
  var bandes = [foret2000.multiply(ha).rename('foret_2000_ha'), couvert.gte(0).multiply(ha).rename('surface_pixels_ha')];
  for (var k = 1; k <= DERNIERE_ANNEE - ANNEE_BASE; k++) {
    // perte de l'année (ANNEE_BASE + k), uniquement sur les pixels forestiers en 2000
    bandes.push(foret2000.and(perteAnnee.eq(k)).multiply(ha).rename('perte_ha_' + (ANNEE_BASE + k)));
  }
  bandes.push(gain.multiply(ha).rename('gain_2000_2012_ha'));   // non filtré par le seuil de couvert
  return ee.Image.cat(bandes);
}

// ===================== 5. STATISTIQUES PAR CFCL =====================
// Reducer : somme des hectares sur chaque polygone ; un pixel coupé par la limite compte au prorata.
// Échelle : résolution native de Hansen (~27,83 m). reduceRegions ne comporte pas de paramètre maxPixels ;
// tileScale = 4 réduit les risques de dépassement de mémoire pour les grands polygones.
var echelle = gfc.projection().nominalScale();
var dateCalcul = ee.Date(Date.now()).format('YYYY-MM-dd');
function calcul(table, seuil) {
  return pile(seuil).reduceRegions({
    collection: table,
    reducer: ee.Reducer.sum(),
    scale: echelle,
    tileScale: 4
  }).map(function (f) {
    // superficie géométrique (ha) pour comparer avec la superficie déclarée dans GeoCFCL
    return f.set({ superficie_geom_ha: f.geometry().area({ maxError: 10 }).divide(10000),
                   seuil_couvert: seuil, date_calcul: dateCalcul });
  });
}

// ===================== 6. CONTRÔLES =====================
// Contrôles légers : les sommes de forêt sont à vérifier dans le CSV exporté.
print('Somme superficie déclarée (ha), CFCL à polygone :', cfcl.aggregate_sum('superficie_ha'));

// Test des CFCL qui échouaient avec l'import géodésique : la réduction doit réussir et les surfaces
// recalculées doivent être finies et proches des surfaces déclarées.
var aTester = cfcl.filter(ee.Filter.inList('id', IDS_A_TESTER));
pile(30).select('foret_2000_ha').reduceRegions({
  collection: aTester, reducer: ee.Reducer.sum().setOutputs(['foret_2000_ha']), scale: echelle, tileScale: 4 // une seule bande : sans setOutputs, le résultat s'appellerait « sum »
}).aggregate_sum('foret_2000_ha').evaluate(function (v, e) {
  print(e ? 'Test des 13 CFCL qui échouaient : ÉCHEC : ' + String(e).substring(0, 160)
          : 'Test des 13 CFCL qui échouaient : OK, forêt 2000 (ha) = ' + Math.round(v) + ' ; valeur publiée : 296791');
});
aTester.map(function (f) {
  return ee.Feature(null, {
    ligne: ee.String('id ').cat(ee.Number(f.get('id')).format('%d'))
      .cat(' | ').cat(ee.String(f.get('nom')))
      .cat(' | ').cat(ee.String(f.get('type_geometrie')))
      .cat(' | surface géométrie ha ').cat(ee.Number(f.geometry().area(10).divide(10000)).format('%.0f'))
      .cat(' | déclarée ha ').cat(ee.Number(f.get('superficie_ha')).format('%.0f'))
  });
}).aggregate_array('ligne').evaluate(function (lignes, err) {
  if (err) { print('Description impossible :', err); return; }
  print('Surface recalculée comparée à la surface déclarée :');
  lignes.forEach(function (l) { print(l); });
});

Map.centerObject(cfcl, 6);
Map.addLayer(cfcl.style({ color: '1f5e3b', fillColor: '1f5e3b44', width: 1 }), {}, 'CFCL à polygone');
Map.addLayer(points.style({ color: 'd97706', pointSize: 4 }), {}, 'CFCL réduites à un point');
Map.addLayer(foret(30).selfMask(), { palette: ['2f7d52'], opacity: 0.5 }, 'Forêt 2000 (seuil 30 %)', false);

// ===================== 7. COMPARAISON AVEC LES VALEURS PUBLIÉES =====================
// Hectares ; valeurs de data/cfcl_hansen*.csv en ligne le 26/12/2026. Écart attendu : proche de 0 %.
// Contrôle exécuté le 26/12/2026 : écarts nuls sur les 5 CFCL, aux trois seuils (surface, forêt, pertes et gain).
// Un écart sur une CFCL peut aussi venir d'un polygone modifié dans GeoCFCL depuis le dernier calcul.
var REF = [
  { id: '189', seuil: 10, surface: 3362.68904, foret: 3343.61677, perte: 1276.79045, gain: 3.80937 },
  { id: '189', seuil: 30, surface: 3362.68904, foret: 2618.45610, perte: 1094.20098, gain: 3.80937 },
  { id: '189', seuil: 50, surface: 3362.68904, foret: 361.91461, perte: 309.73551, gain: 3.80937 },
  { id: '187', seuil: 10, surface: 27053.73779, foret: 27008.17573, perte: 5543.82993, gain: 9.71656 },
  { id: '187', seuil: 30, surface: 27053.73779, foret: 24458.18787, perte: 5482.79522, gain: 9.71656 },
  { id: '187', seuil: 50, surface: 27053.73779, foret: 8035.96819, perte: 2735.34899, gain: 9.71656 },
  { id: '338', seuil: 10, surface: 1445.77503, foret: 1445.77503, perte: 148.21802, gain: 1.32593 },
  { id: '338', seuil: 30, surface: 1445.77503, foret: 1445.62479, perte: 148.21802, gain: 1.32593 },
  { id: '338', seuil: 50, surface: 1445.77503, foret: 1445.60609, perte: 148.19931, gain: 1.32593 },
  { id: '100', seuil: 10, surface: 49649.15793, foret: 49648.61957, perte: 3992.16042, gain: 61.71805 },
  { id: '100', seuil: 30, surface: 49649.15793, foret: 49631.54584, perte: 3991.00679, gain: 61.71805 },
  { id: '100', seuil: 50, surface: 49649.15793, foret: 49602.70516, perte: 3986.31538, gain: 61.71805 },
  { id: '295', seuil: 10, surface: 24819.51078, foret: 24815.64800, perte: 2355.84409, gain: 55.29330 },
  { id: '295', seuil: 30, surface: 24819.51078, foret: 24671.64745, perte: 2354.99852, gain: 55.29330 },
  { id: '295', seuil: 50, surface: 24819.51078, foret: 23370.96565, perte: 2342.86512, gain: 55.29330 }
];
SEUILS.forEach(function (seuil) {
  var ref = REF.filter(function (r) { return r.seuil === seuil; });
  var ids = ref.map(function (r) { return Number(r.id); });
  calcul(cfcl.filter(ee.Filter.inList('id', ids)), seuil).map(function (f) { return f.setGeometry(null); })
    .evaluate(function (fc, err) {
      if (err) { print('Contrôle, seuil ' + seuil + ' % : ERREUR', err); return; }
      ref.forEach(function (r) {
        var f = fc.features.filter(function (x) { return String(x.properties.id) === r.id; })[0];
        if (!f) { print('Contrôle, seuil ' + seuil + ' %, CFCL ' + r.id + ' : absente de la table'); return; }
        var p = f.properties, t = 0;
        for (var y = ANNEE_BASE + 1; y <= DERNIERE_ANNEE; y++) { t += p['perte_ha_' + y]; }
        var ec = function (a, b) { return b ? (100 * (a - b) / b).toFixed(2) + ' %' : 'sans objet'; };
        print('Contrôle, seuil ' + seuil + ' %, CFCL ' + r.id + ' : écart surface ' + ec(p.surface_pixels_ha, r.surface) +
              ', forêt ' + ec(p.foret_2000_ha, r.foret) + ', pertes ' + ec(t, r.perte) + ', gain ' + ec(p.gain_2000_2012_ha, r.gain));
      });
    });
});

// ===================== 8. EXPORT =====================
var selecteurs = ['id', 'nom', 'province', 'territoire', 'annee_attribution', 'categorie', 'psg_approuve',
                  'type_geometrie', 'seuil_couvert', 'superficie_ha', 'superficie_geom_ha', 'surface_pixels_ha', 'foret_2000_ha'];
for (var a = ANNEE_BASE + 1; a <= DERNIERE_ANNEE; a++) { selecteurs.push('perte_ha_' + a); }
selecteurs.push('gain_2000_2012_ha', 'date_calcul');

SEUILS.forEach(function (seuil) {
  Export.table.toDrive({
    collection: calcul(cfcl, seuil),
    description: NOMS[seuil],
    fileNamePrefix: NOMS[seuil],
    fileFormat: 'CSV',
    selectors: selecteurs
  });
});
// Lancer ensuite les trois exports depuis l'onglet « Tasks » (bouton RUN), seulement si le test des 13 CFCL est OK
// et si les écarts de la section 7 sont proches de 0 %.
