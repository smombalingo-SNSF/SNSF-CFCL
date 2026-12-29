# SNSF-CFCL

Système national de surveillance forestière des Concessions forestières des communautés locales (CFCL) de la République démocratique du Congo. Initiative de Nexus Geo Engineering, sans caractère officiel.

Site : https://smombalingo-snsf.github.io/SNSF-CFCL/

Le site présente, pour chaque CFCL dotée d'un polygone dans GeoCFCL, la forêt estimée en 2000, les pertes annuelles de couvert arboré de 2001 à 2025 et le gain 2000–2012, avec une lecture selon le statut du plan simple de gestion (PSG). Les résultats sont descriptifs et n'établissent aucun effet causal.

## Contenu du dépôt

| Élément | Rôle |
| --- | --- |
| `index.html` | Tout le site (HTML, CSS, JavaScript) |
| `data/cfcl_api.json` | Dernier instantané valide de GeoCFCL (catalogue et polygones simplifiés) |
| `data/historique_catalogue.csv` | Journal des changements du catalogue |
| `data/cfcl_hansen.csv`, `_seuil10`, `_seuil50` | Résultats forestiers Hansen GFC v1.13 (seuils de couvert 30, 10 et 50 %) |
| `data/config.json` | Lien Earth Engine et informations institutionnelles |
| `scripts/update_cfcl.py` | Mise à jour du catalogue depuis l'API GeoCFCL |
| `scripts/update_feux.py` | Feux actifs NASA FIRMS dans les CFCL et à moins de 5 km (`data/feux.json`, produit à chaque publication, non enregistré dans le dépôt) |
| `scripts/update_alertes.py` | Nombre d'alertes GLAD et RADD par CFCL (`data/alertes.json`, produit à chaque publication, non enregistré dans le dépôt) |
| `gee/cfcl_couverture_forestiere.js` | Calcul Earth Engine des trois fichiers de résultats |
| `gee/application_carte.js` | Carte Earth Engine liée au site |
| `.github/workflows/deploy.yml` | Mise à jour chaque nuit et publication |
| `PROCEDURES.md` | Mise en ligne, sauvegarde, retour à une version précédente |

## Sources

- GeoCFCL : https://rdc.geocfcl.org/
- Hansen Global Forest Change v1.13 (UMD/GLAD, Google, USGS, NASA). Hansen et al. (2013), https://doi.org/10.1126/science.1244693
- Global Forest Watch : pertes (affichage seulement) et alertes intégrées (affichage et nombre par CFCL) (CC BY 4.0)
- NASA FIRMS : feux actifs VIIRS 375 m, temps quasi réel (https://firms.modaps.eosdis.nasa.gov/)
- Fonds de carte : OpenStreetMap, Esri World Imagery

Les définitions, formules et limites figurent dans la rubrique « Documentation » du site.

## Limites à connaître

- Le site est statique : il n'y a ni base de données ni comptes utilisateurs. Les imports de la page Administration restent dans le navigateur.
- Avant tout nouvel export Earth Engine, exécutez le contrôle du script (section 7) et vérifiez les écarts avec les valeurs publiées.
- Le nombre d'alertes par CFCL compte des pixels d'environ 10 m signalés comme perturbés. Ce n'est ni un nombre d'événements, ni une surface déboisée. Les contours qui se chevauchent comptent la même alerte plusieurs fois.
